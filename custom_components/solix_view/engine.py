"""Engine: liest die Anker-Solix-Entitäten, rechnet abgeleitete Werte und zählt Energien."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from . import logic
from .const import (
    CONF_BAT_INVERT, CONF_BAT_POWER, CONF_CAPACITY, CONF_FEED_IN, CONF_FEED_PHASE, CONF_FORECAST, CONF_GRID,
    CONF_GRID_INVERT, CONF_MIN_SOC, CONF_MODULE_WP, CONF_PEAK, CONF_PHASE_MODE, CONF_PHASES, CONF_PRICE, CONF_PV,
    CONF_PV_NAMES, CONF_PV_TOTAL, CONF_SB_OUT, CONF_SOC, CONF_WEATHER, DAYS_KEEP, DEFAULTS, DOMAIN, SERIES_MINUTES,
    STORE_VERSION, TICK_SECONDS,
)

_LOGGER = logging.getLogger(__name__)

ENERGY_KEYS = ("pv", "house", "imp", "exp", "chg", "dis", "out")
FORECAST_REFRESH = timedelta(minutes=30)


def _empty() -> dict[str, float]:
    return {k: 0.0 for k in ENERGY_KEYS}


class Engine:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.cfg: dict[str, Any] = {**DEFAULTS, **entry.data, **entry.options}
        self._store: Store = Store(hass, STORE_VERSION, f"{DOMAIN}.data")
        self._unsubs: list[Callable[[], None]] = []
        self._listeners: list[Callable[[], None]] = []
        self._series_listeners: list[Callable[[], None]] = []
        self._pending = None
        self._snap: dict[str, Any] | None = None

        self.now: dict[str, Any] = {}            # aktuelle Werte (W, %)
        self.today_date = dt_util.now().date().isoformat()
        self.today = _empty()                    # Wh heute
        self.days: dict[str, dict[str, float]] = {}   # abgeschlossene Tage (Wh)
        self.soc_samples: list[tuple[float, float]] = []   # (ts, soc) der letzten 24 h
        self.series: list[dict[str, Any]] = []   # 5-min-Mittelwerte der letzten 24 h
        self.series_rev = 0
        self._bucket: dict[str, float] = {}
        self._bucket_n = 0
        self._bucket_start = 0.0
        self._last_tick: float | None = None
        self._bat_avg: float | None = None
        self._out_avg: float | None = None

        self.hourly: list[dict] = []
        self._hourly_at: datetime | None = None
        self.forecast: dict[str, Any] = {}

    # ------------------------------------------------------------------ Start/Stop
    def entities(self) -> list[str]:
        keys = [CONF_SOC, CONF_PV_TOTAL, CONF_SB_OUT, CONF_BAT_POWER, CONF_GRID, CONF_WEATHER, CONF_FORECAST,
                *CONF_PV, *CONF_PHASES]
        return [self.cfg[k] for k in keys if self.cfg.get(k)]

    async def async_start(self) -> None:
        data = await self._store.async_load() or {}
        self._restore(data)
        await self._load_soc_history()
        self._unsubs.append(async_track_state_change_event(self.hass, self.entities(), self._on_state))
        self._unsubs.append(async_track_time_interval(self.hass, self._tick, timedelta(seconds=TICK_SECONDS)))
        self._unsubs.append(async_track_time_interval(self.hass, self._save_cb, timedelta(minutes=5)))
        self._unsubs.append(self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._on_stop))
        self._compute()
        self.hass.async_create_task(self._refresh_forecast(force=True))

    async def async_stop(self) -> None:
        for u in self._unsubs:
            u()
        self._unsubs.clear()
        if self._pending:
            self._pending()
            self._pending = None
        await self._store.async_save(self._dump())

    async def _on_stop(self, _event) -> None:
        await self._store.async_save(self._dump())

    async def _save_cb(self, _now) -> None:
        await self._store.async_save(self._dump())

    def _dump(self) -> dict:
        return {
            "today_date": self.today_date, "today": self.today, "days": self.days,
            "soc_samples": self.soc_samples[-2000:], "series": self.series,
        }

    def _restore(self, data: dict) -> None:
        self.days = data.get("days") or {}
        if data.get("today_date") == self.today_date:
            self.today = {**_empty(), **(data.get("today") or {})}
        elif data.get("today_date") and data.get("today"):
            self.days[data["today_date"]] = {**_empty(), **data["today"]}
        cut = time.time() - 86400
        self.soc_samples = [tuple(s) for s in data.get("soc_samples") or [] if s[0] >= cut]
        self.series = [s for s in data.get("series") or [] if s.get("t", 0) >= cut]

    async def _load_soc_history(self) -> None:
        """Akkustand der letzten 24 h aus dem Recorder holen (für Min/Max direkt nach dem Start)."""
        eid = self.cfg.get(CONF_SOC)
        if not eid or "recorder" not in self.hass.config.components:
            return
        try:
            from homeassistant.components.recorder import get_instance, history

            start = dt_util.utcnow() - timedelta(hours=24)
            states = await get_instance(self.hass).async_add_executor_job(
                lambda: history.state_changes_during_period(self.hass, start, entity_id=eid, no_attributes=True,
                                                            include_start_time_state=True)
            )
        except Exception as err:  # noqa: BLE001 – Recorder optional
            _LOGGER.debug("Keine Recorder-Historie für %s: %s", eid, err)
            return
        known = {round(t) for t, _ in self.soc_samples}
        for st in states.get(eid, []):
            v = logic.to_float(st.state)
            ts = st.last_changed.timestamp()
            if v is not None and round(ts) not in known:
                self.soc_samples.append((ts, v))
        self.soc_samples.sort()

    # ------------------------------------------------------------------ Listener
    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb) if cb in self._listeners else None

    def add_series_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._series_listeners.append(cb)
        return lambda: self._series_listeners.remove(cb) if cb in self._series_listeners else None

    def _notify(self) -> None:
        self._snap = None
        for cb in list(self._listeners):
            cb()

    @callback
    def _on_state(self, event: Event) -> None:
        # Mehrere Sensoren ändern sich meist gleichzeitig: kurz sammeln
        if self._pending:
            return

        @callback
        def _run(_now):
            self._pending = None
            self._compute()
            self._notify()

        self._pending = async_call_later(self.hass, 1, _run)
        if event.data.get("entity_id") == self.cfg.get(CONF_WEATHER):
            self.hass.async_create_task(self._refresh_forecast())

    # ------------------------------------------------------------------ Werte lesen
    def _val(self, key: str) -> float | None:
        eid = self.cfg.get(key)
        if not eid:
            return None
        st = self.hass.states.get(eid)
        if st is None or st.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        v = logic.to_float(st.state)
        if v is None:
            return None
        unit = st.attributes.get("unit_of_measurement")
        if unit == "kW":
            v *= 1000
        return v

    def _compute(self) -> None:
        c = self.cfg
        soc = self._val(CONF_SOC)
        modules = []
        for i, k in enumerate(CONF_PV):
            if c.get(k):
                modules.append({"name": c.get(CONF_PV_NAMES[i]) or f"Modul {i + 1}", "power": self._val(k),
                                "entity": c[k]})
        pv_sum = sum(m["power"] or 0 for m in modules) if modules else None
        pv = self._val(CONF_PV_TOTAL)
        if pv is None:
            pv = pv_sum
        pv = max(pv or 0.0, 0.0)
        sb_out = max(self._val(CONF_SB_OUT) or 0.0, 0.0)

        raw = [self._val(k) for k in CONF_PHASES]
        has_phases = any(v is not None for v in raw)
        mode = c.get(CONF_PHASE_MODE, "grid")
        sign = -1 if c.get(CONF_GRID_INVERT) else 1
        if mode == "grid":
            raw = [None if v is None else v * sign for v in raw]
        phases = logic.house_phases(raw, mode, int(c.get(CONF_FEED_PHASE, 1)), sb_out)

        grid = self._val(CONF_GRID)
        if grid is not None:
            grid *= sign
        elif has_phases and mode == "grid":
            grid = sum(v or 0 for v in raw)
        if has_phases:
            house = sum(v or 0 for v in phases)
            if grid is None:     # Phasen messen den Hausverbrauch, kein Netzsensor
                grid = house - sb_out
        else:
            house = (grid or 0) + sb_out if grid is not None else sb_out
        house = max(house, 0.0)
        grid = grid or 0.0

        bat = self._val(CONF_BAT_POWER)
        if bat is not None:
            bat = -bat if c.get(CONF_BAT_INVERT) else bat
        else:
            bat = pv - sb_out       # Näherung: was nicht ausgegeben wird, geht in den Akku

        a = 0.25
        self._bat_avg = bat if self._bat_avg is None else self._bat_avg + a * (bat - self._bat_avg)
        cap = float(c.get(CONF_CAPACITY) or 0)
        min_soc = float(c.get(CONF_MIN_SOC) or 0)
        full_h, empty_h = logic.time_to(soc, cap, self._bat_avg, min_soc) if soc is not None else (None, None)

        if soc is not None:
            ts = time.time()
            if not self.soc_samples or ts - self.soc_samples[-1][0] >= 60 or self.soc_samples[-1][1] != soc:
                self.soc_samples.append((ts, soc))
            cut = ts - 86400
            while self.soc_samples and self.soc_samples[0][0] < cut:
                self.soc_samples.pop(0)
        smin, smax = logic.min_max(self.soc_samples, time.time() - 86400)
        if soc is not None:
            smin = soc if smin is None else min(smin, soc)
            smax = soc if smax is None else max(smax, soc)

        self.now = {
            "soc": soc, "soc_min": smin, "soc_max": smax, "capacity_kwh": cap, "min_soc": min_soc,
            "stored_kwh": None if soc is None else round(soc / 100 * cap, 3),
            "modules": modules, "module_wp": float(c.get(CONF_MODULE_WP) or 0), "peak_wp": float(c.get(CONF_PEAK) or 0),
            "pv": round(pv, 1), "sb_out": round(sb_out, 1), "bat": round(bat, 1), "bat_avg": round(self._bat_avg, 1),
            "house": round(house, 1), "phases": [None if v is None else round(v, 1) for v in phases],
            "phase_mode": mode, "feed_phase": int(c.get(CONF_FEED_PHASE, 1)),
            "grid": round(grid, 1), "imp": round(max(grid, 0), 1), "exp": round(max(-grid, 0), 1),
            "full_h": full_h, "empty_h": empty_h,
        }

    # ------------------------------------------------------------------ Takt: Energie zählen
    @callback
    def _tick(self, _now=None) -> None:
        self._compute()
        n = self.now
        ts = time.time()
        date = dt_util.now().date().isoformat()
        if date != self.today_date:
            self.days[self.today_date] = self.today
            for d in sorted(self.days)[:-DAYS_KEEP]:
                self.days.pop(d)
            self.today = _empty()
            self.today_date = date
        if self._last_tick is not None:
            dt_h = min(ts - self._last_tick, 120) / 3600
            bat = n["bat"]
            for k, v in (("pv", n["pv"]), ("house", n["house"]), ("imp", n["imp"]), ("exp", n["exp"]),
                         ("chg", max(bat, 0)), ("dis", max(-bat, 0)), ("out", n["sb_out"])):
                self.today[k] += v * dt_h
        self._last_tick = ts
        self._out_avg = n["sb_out"] if self._out_avg is None else self._out_avg + 0.02 * (n["sb_out"] - self._out_avg)

        # 5-Minuten-Mittelwerte für den Verlauf
        if not self._bucket_start:
            self._bucket_start = ts - ts % (SERIES_MINUTES * 60)
        for k in ("pv", "house", "grid", "sb_out"):
            self._bucket[k] = self._bucket.get(k, 0.0) + n[k]
        self._bucket_n += 1
        if ts - self._bucket_start >= SERIES_MINUTES * 60:
            pt = {"t": int(self._bucket_start), **{k: round(v / self._bucket_n, 1) for k, v in self._bucket.items()},
                  "soc": n["soc"]}
            self.series.append(pt)
            cut = ts - 86400
            self.series = [s for s in self.series if s["t"] >= cut]
            self._bucket, self._bucket_n = {}, 0
            self._bucket_start = ts - ts % (SERIES_MINUTES * 60)
            self.series_rev += 1
            for cb in list(self._series_listeners):
                cb()

        if self._hourly_at is None or dt_util.utcnow() - self._hourly_at > FORECAST_REFRESH:
            self.hass.async_create_task(self._refresh_forecast())
        else:
            self._compute_forecast()
        self._notify()

    # ------------------------------------------------------------------ Wetter & Prognose
    async def _refresh_forecast(self, force: bool = False) -> None:
        w = self.cfg.get(CONF_WEATHER)
        self._hourly_at = dt_util.utcnow()
        if w and self.hass.services.has_service("weather", "get_forecasts"):
            try:
                resp = await self.hass.services.async_call(
                    "weather", "get_forecasts", {"entity_id": w, "type": "hourly"}, blocking=True, return_response=True)
                fcs = (resp or {}).get(w, {}).get("forecast") or []
                for fc in fcs:
                    fc["_dt"] = dt_util.parse_datetime(str(fc.get("datetime")))
                    if fc["_dt"] is not None:
                        fc["_dt"] = dt_util.as_local(fc["_dt"])
                self.hourly = [fc for fc in fcs if fc.get("_dt")]
            except Exception as err:  # noqa: BLE001 – Wetterdienst ohne Stundenvorhersage
                _LOGGER.debug("Stündliche Vorhersage von %s nicht verfügbar: %s", w, err)
                self.hourly = []
        self._compute_forecast()
        self._notify()

    def _sun(self, date) -> tuple[datetime | None, datetime | None]:
        rise = get_astral_event_date(self.hass, "sunrise", date)
        sset = get_astral_event_date(self.hass, "sunset", date)
        return (dt_util.as_local(rise) if rise else None, dt_util.as_local(sset) if sset else None)

    def _forecast_remaining_kwh(self) -> float | None:
        """Restliche PV-Energie heute aus einem Prognose-Sensor (Anker „Solar forecast today“, Forecast.Solar …)."""
        eid = self.cfg.get(CONF_FORECAST)
        st = self.hass.states.get(eid) if eid else None
        if st is None:
            return None
        v = logic.to_float(st.attributes.get("remain_today"))
        if v is None:
            v = logic.to_float(st.state)
        if v is None:
            return None
        if st.attributes.get("unit_of_measurement") == "Wh" or v > 200:
            v /= 1000
        return max(v, 0.0)

    def _compute_forecast(self) -> None:
        now = dt_util.now()
        rise, sset = self._sun(now.date())
        soc = self.now.get("soc")
        cap = self.now.get("capacity_kwh") or 0
        peak = float(self.cfg.get(CONF_PEAK) or 0)
        out_w = self._out_avg if self._out_avg is not None else self.now.get("sb_out", 0)
        weather = self.hass.states.get(self.cfg.get(CONF_WEATHER) or "")
        fc: dict[str, Any] = {
            "sunrise": rise.isoformat() if rise else None, "sunset": sset.isoformat() if sset else None,
            "out_w": round(out_w or 0, 0), "weather": None, "hourly": [],
        }
        if weather:
            a = weather.attributes
            fc["weather"] = {"condition": weather.state, "temperature": a.get("temperature"),
                             "unit": a.get("temperature_unit"), "cloud_coverage": a.get("cloud_coverage"),
                             "name": a.get("friendly_name")}
        fc["hourly"] = [
            {"t": h["_dt"].isoformat(), "condition": h.get("condition"), "temperature": h.get("temperature"),
             "clouds": round(logic.clouds_of(h))}
            for h in self.hourly if now - timedelta(hours=1) <= h["_dt"] <= now + timedelta(hours=14)
        ][:14]

        step = 10
        if soc is not None and rise and sset and now < sset:
            start = max(now, rise)
            prof = logic.pv_profile(start, sset, rise, sset, peak, self.hourly, step)
            model_kwh = logic.energy_kwh(prof, step)
            ext = self._forecast_remaining_kwh()
            source = "weather" if self.hourly else "clear_sky"
            if ext is not None:
                prof = logic.scale_profile(prof, ext)
                source = "forecast"
            # vor Sonnenaufgang: bis dahin nur Entladung
            if now < rise:
                pre = [(now, 0.0)] * int((rise - now).total_seconds() / 60 / step)
                prof = pre + prof
            fc |= {
                "target": "sunset", "at": sset.isoformat(),
                "soc": logic.simulate_soc(soc, cap, prof, step, out_w or 0, self.now.get("min_soc", 0)),
                "pv_kwh": round(logic.energy_kwh(prof, step), 2), "model_kwh": round(model_kwh, 2), "source": source,
                "out_kwh": round((out_w or 0) * (sset - now).total_seconds() / 3600 / 1000, 2),
            }
        elif soc is not None:
            # nach Sonnenuntergang: Stand bei Sonnenaufgang morgen
            rise2, _ = self._sun(now.date() + timedelta(days=1))
            if rise2:
                prof = [(now, 0.0)] * max(int((rise2 - now).total_seconds() / 60 / step), 0)
                fc |= {
                    "target": "sunrise", "at": rise2.isoformat(),
                    "soc": logic.simulate_soc(soc, cap, prof, step, out_w or 0, self.now.get("min_soc", 0)),
                    "pv_kwh": 0.0, "source": "night",
                    "out_kwh": round((out_w or 0) * (rise2 - now).total_seconds() / 3600 / 1000, 2),
                }
        self.forecast = fc

    # ------------------------------------------------------------------ Auswertung
    def totals(self, days: list[dict[str, float]]) -> dict[str, float]:
        t = _empty()
        for d in days:
            for k in ENERGY_KEYS:
                t[k] += d.get(k, 0.0)
        return t

    def evaluate(self, e: dict[str, float]) -> dict[str, Any]:
        price, feed = float(self.cfg.get(CONF_PRICE) or 0), float(self.cfg.get(CONF_FEED_IN) or 0)
        return {
            **{k: round(v / 1000, 3) for k, v in e.items()},
            "autarky": _r(logic.autarky(e["house"], e["imp"])),
            "self_consumption": _r(logic.self_consumption(e["pv"], e["exp"])),
            "savings": round(logic.savings(e["house"], e["imp"], e["exp"], price, feed), 2),
        }

    def month(self) -> dict[str, float]:
        prefix = self.today_date[:7]
        return self.totals([d for k, d in self.days.items() if k.startswith(prefix)] + [self.today])

    def year(self) -> dict[str, float]:
        prefix = self.today_date[:4]
        return self.totals([d for k, d in self.days.items() if k.startswith(prefix)] + [self.today])

    def snapshot(self) -> dict[str, Any]:
        return {
            "now": self.now, "forecast": self.forecast,
            "today": self.evaluate(self.today), "month": self.evaluate(self.month()), "year": self.evaluate(self.year()),
            "price": self.cfg.get(CONF_PRICE), "feed_in": self.cfg.get(CONF_FEED_IN),
            "series_rev": self.series_rev, "date": self.today_date,
        }

    def snapshot_cached(self) -> dict[str, Any]:
        if self._snap is None:
            self._snap = self.snapshot()
        return self._snap

    def history(self) -> dict[str, Any]:
        days = sorted(self.days.items())[-30:] + [(self.today_date, self.today)]
        months: dict[str, dict[str, float]] = {}
        for k, d in list(self.days.items()) + [(self.today_date, self.today)]:
            m = months.setdefault(k[:7], _empty())
            for kk in ENERGY_KEYS:
                m[kk] += d.get(kk, 0.0)
        return {
            "series": self.series,
            "soc": [(round(t), v) for t, v in self.soc_samples],
            "days": [{"date": k, **self.evaluate({**_empty(), **d})} for k, d in days],
            "months": [{"month": k, **self.evaluate(v)} for k, v in sorted(months.items())[-12:]],
        }


def _r(v):
    return None if v is None else round(v, 1)
