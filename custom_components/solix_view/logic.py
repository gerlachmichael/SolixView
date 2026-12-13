"""Reine Rechenlogik von Solix View (ohne Home-Assistant-Abhängigkeit, direkt testbar)."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

# Bewölkung (%), wenn die Wetter-Vorhersage keine cloud_coverage liefert
CONDITION_CLOUDS = {
    "sunny": 5, "clear-night": 5, "partlycloudy": 45, "cloudy": 90, "fog": 95,
    "rainy": 95, "pouring": 100, "snowy": 100, "snowy-rainy": 100, "hail": 100,
    "lightning": 95, "lightning-rainy": 100, "windy": 40, "windy-variant": 60, "exceptional": 80,
}

SYSTEM_LOSS = 0.82          # Wechselrichter, Temperatur, Ausrichtung – Anteil der Modulleistung bei klarem Himmel
CHARGE_EFFICIENCY = 0.95    # Ladewirkungsgrad PV → Akku


def to_float(value) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def house_phases(phases: list[float | None], mode: str, feed_phase: int, sb_out: float) -> list[float | None]:
    """Hausverbrauch je Phase.

    mode "grid": Die Phasen-Sensoren messen am Netzanschluss (z. B. Anker Smart Meter, positiv = Bezug).
                 Die Solarbank speist auf `feed_phase` (1–3) ein, ihr Anteil wird dort aufaddiert.
    mode "house": Die Sensoren messen bereits den Verbrauch.
    """
    out = list(phases)
    if mode == "grid" and 1 <= feed_phase <= len(out) and out[feed_phase - 1] is not None:
        out[feed_phase - 1] = out[feed_phase - 1] + max(sb_out, 0.0)
    return out


def ratio(part: float, whole: float) -> float | None:
    """Anteil in % (0–100), None wenn keine Basis."""
    if whole <= 0.001:
        return None
    return max(0.0, min(100.0, 100.0 * part / whole))


def autarky(house_wh: float, import_wh: float) -> float | None:
    """Autarkiegrad: Anteil des Verbrauchs, der nicht aus dem Netz kam."""
    return ratio(house_wh - import_wh, house_wh)


def self_consumption(pv_wh: float, export_wh: float) -> float | None:
    """Eigenverbrauchsquote: Anteil der PV-Energie, der nicht eingespeist wurde."""
    return ratio(pv_wh - export_wh, pv_wh)


def savings(house_wh: float, import_wh: float, export_wh: float, price: float, feed_in: float) -> float:
    """Ersparnis in €: vermiedener Netzbezug × Strompreis + Einspeisung × Vergütung."""
    return max(house_wh - import_wh, 0.0) / 1000 * price + export_wh / 1000 * feed_in


def time_to(soc: float, cap_kwh: float, bat_w: float, min_soc: float = 0.0, threshold: float = 15.0):
    """(Stunden bis voll, Stunden bis leer); jeweils None wenn nicht zutreffend."""
    if cap_kwh <= 0 or soc is None:
        return None, None
    if bat_w > threshold and soc < 99.5:
        return (100 - soc) / 100 * cap_kwh * 1000 / bat_w, None
    if bat_w < -threshold and soc > min_soc + 0.5:
        return None, (soc - min_soc) / 100 * cap_kwh * 1000 / -bat_w
    return None, None


def clouds_of(fc: dict) -> float:
    cc = to_float(fc.get("cloud_coverage"))
    if cc is None:
        cc = CONDITION_CLOUDS.get(fc.get("condition") or "", 50)
    return max(0.0, min(100.0, cc))


def cloud_factor(cc: float) -> float:
    """Kasten-Czeplak: Anteil der Einstrahlung bei Bewölkung cc (%)."""
    return 1 - 0.75 * (cc / 100) ** 3.4


def clear_sky_w(t: datetime, sunrise: datetime, sunset: datetime, peak_w: float) -> float:
    """Einfaches Tagesprofil: Sinusbogen zwischen Sonnenauf- und -untergang."""
    if t <= sunrise or t >= sunset:
        return 0.0
    x = (t - sunrise).total_seconds() / (sunset - sunrise).total_seconds()
    return peak_w * SYSTEM_LOSS * math.sin(math.pi * x) ** 1.3


def cloud_at(t: datetime, hourly: list[dict]) -> float:
    """Bewölkung zur Zeit t aus der stündlichen Vorhersage (nächster Eintrag, der t abdeckt)."""
    best = None
    for fc in hourly:
        ft = fc.get("_dt")
        if ft is None:
            continue
        if ft <= t < ft + timedelta(hours=1):
            return clouds_of(fc)
        if best is None or abs((ft - t).total_seconds()) < abs((best[0] - t).total_seconds()):
            best = (ft, fc)
    return clouds_of(best[1]) if best else 50.0


def pv_profile(now: datetime, end: datetime, sunrise: datetime, sunset: datetime, peak_w: float,
               hourly: list[dict], step_min: int = 10, scale: float = 1.0) -> list[tuple[datetime, float]]:
    """PV-Leistung (W) in Schritten von now bis end nach Wettermodell."""
    out = []
    t = now
    step = timedelta(minutes=step_min)
    while t < end:
        mid = t + step / 2
        out.append((t, scale * clear_sky_w(mid, sunrise, sunset, peak_w) * cloud_factor(cloud_at(mid, hourly))))
        t += step
    return out


def simulate_soc(soc: float, cap_kwh: float, pv: list[tuple[datetime, float]], step_min: int,
                 out_w: float, min_soc: float = 0.0) -> float:
    """Akkustand am Ende des Profils. Jeder Schritt: PV lädt, Ausgabe ans Haus entlädt, begrenzt auf [min_soc, 100]."""
    if cap_kwh <= 0:
        return soc
    e = soc / 100 * cap_kwh * 1000
    full = cap_kwh * 1000
    low = min(min_soc / 100 * full, e)   # unter der Reserve entlädt die Solarbank nicht weiter
    h = step_min / 60
    for _, p in pv:
        net = p - out_w
        e += (net * CHARGE_EFFICIENCY if net > 0 else net) * h
        e = min(full, max(low, e))
    return round(100 * e / full, 1)


def scale_profile(pv: list[tuple[datetime, float]], total_kwh: float) -> list[tuple[datetime, float]]:
    """Profil so skalieren, dass seine Energie einer externen Prognose (kWh) entspricht."""
    if not pv:
        return pv
    step_h = ((pv[1][0] - pv[0][0]).total_seconds() / 3600) if len(pv) > 1 else 1 / 6
    e = sum(p for _, p in pv) * step_h / 1000
    if e <= 0.001:
        # Modell sagt nichts, Prognose schon: gleichmäßig verteilen
        each = total_kwh * 1000 / (len(pv) * step_h)
        return [(t, each) for t, _ in pv]
    k = total_kwh / e
    return [(t, p * k) for t, p in pv]


def energy_kwh(pv: list[tuple[datetime, float]], step_min: int) -> float:
    return sum(p for _, p in pv) * step_min / 60 / 1000


def min_max(samples: list[tuple[float, float]], since: float):
    vals = [v for t, v in samples if t >= since and v is not None]
    if not vals:
        return None, None
    return min(vals), max(vals)
