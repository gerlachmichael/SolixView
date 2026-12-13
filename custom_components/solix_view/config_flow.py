"""Einrichtung: Entitäten der Anker-Solix-Integration zuordnen (werden automatisch vorgeschlagen)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector as sel

from .const import (
    CONF_BAT_INVERT, CONF_BAT_POWER, CONF_CAPACITY, CONF_FEED_IN, CONF_FEED_PHASE, CONF_FORECAST, CONF_GRID,
    CONF_GRID_INVERT, CONF_MIN_SOC, CONF_MODULE_WP, CONF_PEAK, CONF_PHASE_MODE, CONF_PHASES, CONF_PRICE, CONF_PV,
    CONF_PV_NAMES, CONF_PV_TOTAL, CONF_SB_OUT, CONF_SOC, CONF_WEATHER, DEFAULTS, DOMAIN, NAME, PHASE_MODES,
)

ANKER = "anker_solix"

# Vorschläge: translation_key der Anker-Solix-Sensoren (erste Fundstelle gewinnt)
SUGGEST = {
    CONF_SOC: ["state_of_charge", "state_of_charge_total", "solarbank_state_of_charge"],
    "pv1": ["solar_power_1"], "pv2": ["solar_power_2"], "pv3": ["solar_power_3"], "pv4": ["solar_power_4"],
    CONF_PV_TOTAL: ["solar_power_total", "input_power", "solarbank_input_power"],
    CONF_SB_OUT: ["ac_output_power", "output_power_total", "ac_to_home_load", "solarbank_output_power", "dc_output_power"],
    CONF_BAT_POWER: ["battery_power_signed", "battery_power_signed_total", "solarbank_battery_power_signed"],
    "l1": ["grid_power_signed_l1"], "l2": ["grid_power_signed_l2"], "l3": ["grid_power_signed_l3"],
    CONF_GRID: ["grid_power_signed"],
    CONF_FORECAST: ["solar_forecast_today"],
}

POWER = sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="power"))
SENSOR = sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor"))
WEATHER = sel.EntitySelector(sel.EntitySelectorConfig(domain="weather"))
BOOL = sel.BooleanSelector()


def _num(lo, hi, step, unit):
    return sel.NumberSelector(sel.NumberSelectorConfig(min=lo, max=hi, step=step, unit_of_measurement=unit,
                                                       mode=sel.NumberSelectorMode.BOX))


def suggestions(hass: HomeAssistant) -> dict[str, Any]:
    reg = er.async_get(hass)
    by_key: dict[str, str] = {}
    for ent in reg.entities.values():
        if ent.platform == ANKER and ent.domain == "sensor" and ent.translation_key and not ent.disabled:
            by_key.setdefault(ent.translation_key, ent.entity_id)
    out: dict[str, Any] = {}
    for conf, keys in SUGGEST.items():
        for k in keys:
            if k in by_key:
                out[conf] = by_key[k]
                break
    # Modulnamen aus dem Attribut „name“ der PV-Sensoren
    for i, conf in enumerate(CONF_PV):
        if conf in out and (st := hass.states.get(out[conf])) and st.attributes.get("name"):
            out[CONF_PV_NAMES[i]] = st.attributes["name"]
    # Wetter: erste weather-Entität
    weathers = hass.states.async_entity_ids("weather")
    if weathers:
        out[CONF_WEATHER] = sorted(weathers)[0]
    # Akkukapazität aus „battery_energy“ (Attribut capacity in Wh)
    for ent in reg.entities.values():
        if ent.platform == ANKER and ent.translation_key == "battery_energy":
            st = hass.states.get(ent.entity_id)
            try:
                cap = float(st.attributes.get("capacity")) if st else None
            except (TypeError, ValueError):
                cap = None
            if cap:
                out[CONF_CAPACITY] = round(cap / 1000 if cap > 100 else cap, 2)
            break
    return out


def _opt(key, current, sugg, validator):
    """Optionales Feld mit Vorbelegung (aktueller Wert, sonst Vorschlag)."""
    val = current.get(key, sugg.get(key))
    return {vol.Optional(key, description={"suggested_value": val} if val is not None else None): validator}


def _req(key, current, sugg, validator):
    val = current.get(key, sugg.get(key, DEFAULTS.get(key)))
    return {vol.Required(key, default=val) if val is not None else vol.Required(key): validator}


def schema_battery(cur, sug):
    s = {}
    s |= _req(CONF_SOC, cur, sug, SENSOR)
    s |= _req(CONF_CAPACITY, cur, sug, _num(0.1, 100, 0.01, "kWh"))
    s |= _req(CONF_MIN_SOC, cur, sug, _num(0, 50, 1, "%"))
    s |= _opt(CONF_BAT_POWER, cur, sug, POWER)
    s |= _req(CONF_BAT_INVERT, cur, sug, BOOL)
    s |= _req(CONF_SB_OUT, cur, sug, POWER)
    return vol.Schema(s)


def schema_solar(cur, sug):
    s = {}
    for i, conf in enumerate(CONF_PV):
        s |= _opt(conf, cur, sug, POWER)
        s |= _opt(CONF_PV_NAMES[i], cur, sug, sel.TextSelector())
    s |= _opt(CONF_PV_TOTAL, cur, sug, POWER)
    s |= _req(CONF_MODULE_WP, cur, sug, _num(50, 1000, 5, "Wp"))
    s |= _req(CONF_PEAK, cur, sug, _num(100, 20000, 10, "Wp"))
    return vol.Schema(s)


def schema_house(cur, sug):
    s = {}
    s |= _req(CONF_PHASE_MODE, cur, sug, sel.SelectSelector(sel.SelectSelectorConfig(
        options=PHASE_MODES, translation_key="phase_mode", mode=sel.SelectSelectorMode.LIST)))
    for conf in CONF_PHASES:
        s |= _opt(conf, cur, sug, POWER)
    s |= _req(CONF_FEED_PHASE, cur, sug, sel.SelectSelector(sel.SelectSelectorConfig(
        options=["1", "2", "3"], mode=sel.SelectSelectorMode.LIST)))
    s |= _opt(CONF_GRID, cur, sug, POWER)
    s |= _req(CONF_GRID_INVERT, cur, sug, BOOL)
    return vol.Schema(s)


def schema_extras(cur, sug):
    s = {}
    s |= _opt(CONF_WEATHER, cur, sug, WEATHER)
    s |= _opt(CONF_FORECAST, cur, sug, SENSOR)
    s |= _req(CONF_PRICE, cur, sug, _num(0, 2, 0.001, "€/kWh"))
    s |= _req(CONF_FEED_IN, cur, sug, _num(0, 1, 0.001, "€/kWh"))
    return vol.Schema(s)


STEPS = [("battery", schema_battery), ("solar", schema_solar), ("house", schema_house), ("extras", schema_extras)]


def _clean(data: dict) -> dict:
    out = dict(data)
    if CONF_FEED_PHASE in out:
        out[CONF_FEED_PHASE] = int(out[CONF_FEED_PHASE])
    return out


class _Steps:
    """Gemeinsamer Ablauf für Einrichtung und Optionen."""

    _data: dict
    _current: dict
    _sugg: dict

    async def _run(self, step: str, user_input):
        names = [n for n, _ in STEPS]
        idx = names.index(step)
        fields = STEPS[idx][1](self._current, self._sugg)
        if user_input is not None:
            # Felder dieses Schritts übernehmen; geleerte optionale Felder entfernen
            for key in fields.schema:
                k = str(key)
                if k in user_input:
                    self._data[k] = user_input[k]
                else:
                    self._data.pop(k, None)
                    self._current.pop(k, None)
            if idx + 1 < len(STEPS):
                return await getattr(self, f"async_step_{names[idx + 1]}")()
            return self._finish(_clean(self._data))
        if step == "house":
            fields = schema_house({**self._current, CONF_FEED_PHASE: str(self._current.get(CONF_FEED_PHASE, 1))}, self._sugg)
        return self.async_show_form(step_id=step, data_schema=fields, last_step=idx + 1 == len(STEPS))


class SolixViewConfigFlow(_Steps, ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data = {}
        self._current = {}
        self._sugg = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SolixViewOptionsFlow()

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        self._sugg = suggestions(self.hass)
        return await self.async_step_battery()

    async def async_step_battery(self, user_input=None):
        return await self._run("battery", user_input)

    async def async_step_solar(self, user_input=None):
        return await self._run("solar", user_input)

    async def async_step_house(self, user_input=None):
        return await self._run("house", user_input)

    async def async_step_extras(self, user_input=None):
        return await self._run("extras", user_input)

    def _finish(self, data):
        return self.async_create_entry(title=NAME, data=data)


class SolixViewOptionsFlow(_Steps, OptionsFlow):
    def __init__(self) -> None:
        self._data = {}
        self._current = {}
        self._sugg = {}

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        self._current = {**self.config_entry.data, **self.config_entry.options}
        self._data = dict(self._current)
        self._sugg = suggestions(self.hass)
        return await self.async_step_battery()

    async def async_step_battery(self, user_input=None):
        return await self._run("battery", user_input)

    async def async_step_solar(self, user_input=None):
        return await self._run("solar", user_input)

    async def async_step_house(self, user_input=None):
        return await self._run("house", user_input)

    async def async_step_extras(self, user_input=None):
        return await self._run("extras", user_input)

    def _finish(self, data):
        return self.async_create_entry(title="", data=data)
