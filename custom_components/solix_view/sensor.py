"""Sensoren mit den berechneten Werten (für Dashboards, Automationen und das Energie-Dashboard)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MANUFACTURER, NAME, VERSION
from .engine import Engine


@dataclass(frozen=True, kw_only=True)
class SVDesc(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]


def _p(**kw):
    return dict(native_unit_of_measurement=UnitOfPower.WATT, device_class=SensorDeviceClass.POWER,
                state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0, **kw)


def _pct(**kw):
    return dict(native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
                suggested_display_precision=1, **kw)


def _kwh(**kw):
    return dict(native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING, suggested_display_precision=2, **kw)


def _eur(**kw):
    return dict(native_unit_of_measurement="€", device_class=SensorDeviceClass.MONETARY,
                state_class=SensorStateClass.TOTAL, suggested_display_precision=2, **kw)


def _h(**kw):
    return dict(native_unit_of_measurement=UnitOfTime.HOURS, device_class=SensorDeviceClass.DURATION,
                suggested_display_precision=1, **kw)


def _phase(i):
    return lambda s: (s["now"].get("phases") or [None] * 3)[i]


DESCS: list[SVDesc] = [
    SVDesc(key="pv_power", translation_key="pv_power", value=lambda s: s["now"].get("pv"), **_p()),
    SVDesc(key="house_power", translation_key="house_power", value=lambda s: s["now"].get("house"), **_p()),
    *[SVDesc(key=f"house_power_l{i + 1}", translation_key=f"house_power_l{i + 1}", value=_phase(i), **_p())
      for i in range(3)],
    SVDesc(key="grid_import_power", translation_key="grid_import_power", value=lambda s: s["now"].get("imp"), **_p()),
    SVDesc(key="grid_export_power", translation_key="grid_export_power", value=lambda s: s["now"].get("exp"), **_p()),
    SVDesc(key="soc_min_24h", translation_key="soc_min_24h", value=lambda s: s["now"].get("soc_min"),
           device_class=SensorDeviceClass.BATTERY, **_pct()),
    SVDesc(key="soc_max_24h", translation_key="soc_max_24h", value=lambda s: s["now"].get("soc_max"),
           device_class=SensorDeviceClass.BATTERY, **_pct()),
    SVDesc(key="soc_forecast", translation_key="soc_forecast", value=lambda s: s["forecast"].get("soc"),
           device_class=SensorDeviceClass.BATTERY, **_pct()),
    SVDesc(key="time_to_full", translation_key="time_to_full", value=lambda s: _rnd(s["now"].get("full_h")), **_h()),
    SVDesc(key="time_to_empty", translation_key="time_to_empty", value=lambda s: _rnd(s["now"].get("empty_h")), **_h()),
    SVDesc(key="autarky_today", translation_key="autarky_today", value=lambda s: s["today"].get("autarky"), **_pct()),
    SVDesc(key="self_consumption_today", translation_key="self_consumption_today",
           value=lambda s: s["today"].get("self_consumption"), **_pct()),
    SVDesc(key="autarky_month", translation_key="autarky_month", value=lambda s: s["month"].get("autarky"), **_pct()),
    SVDesc(key="self_consumption_month", translation_key="self_consumption_month",
           value=lambda s: s["month"].get("self_consumption"), **_pct()),
    SVDesc(key="pv_energy_today", translation_key="pv_energy_today", value=lambda s: s["today"]["pv"], **_kwh()),
    SVDesc(key="house_energy_today", translation_key="house_energy_today", value=lambda s: s["today"]["house"], **_kwh()),
    SVDesc(key="grid_import_today", translation_key="grid_import_today", value=lambda s: s["today"]["imp"], **_kwh()),
    SVDesc(key="grid_export_today", translation_key="grid_export_today", value=lambda s: s["today"]["exp"], **_kwh()),
    SVDesc(key="savings_today", translation_key="savings_today", value=lambda s: s["today"]["savings"], **_eur()),
    SVDesc(key="savings_month", translation_key="savings_month", value=lambda s: s["month"]["savings"], **_eur()),
    SVDesc(key="savings_year", translation_key="savings_year", value=lambda s: s["year"]["savings"], **_eur()),
]


def _rnd(v):
    return None if v is None else round(v, 2)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    engine: Engine = entry.runtime_data
    async_add_entities(SolixViewSensor(engine, entry, d) for d in DESCS)


class SolixViewSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: SVDesc

    def __init__(self, engine: Engine, entry: ConfigEntry, desc: SVDesc) -> None:
        self._engine = engine
        self.entity_description = desc
        self._attr_unique_id = f"{entry.entry_id}_{desc.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=NAME,
                                            manufacturer=MANUFACTURER, sw_version=VERSION)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._engine.add_listener(self._update))
        self._update()

    @callback
    def _update(self) -> None:
        try:
            val = self.entity_description.value(self._engine.snapshot_cached())
        except (KeyError, TypeError):
            val = None
        if val != self._attr_native_value or self._attr_native_value is None:
            self._attr_native_value = val
            if self.hass is not None:
                self.async_write_ha_state()
