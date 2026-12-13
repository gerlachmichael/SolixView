"""Konstanten von Solix View."""

from __future__ import annotations

DOMAIN = "solix_view"
NAME = "Solix View"
MANUFACTURER = "Solix View"
VERSION = "0.1.0"

PANEL_URL_PATH = "solix-view"
PANEL_COMPONENT = "solix-view-panel"
PANEL_TITLE = "Solix View"
PANEL_ICON = "mdi:solar-power-variant"
STATIC_URL = "/solix_view_static"

# Konfigurationsschlüssel
CONF_SOC = "soc"
CONF_PV = ["pv1", "pv2", "pv3", "pv4"]
CONF_PV_NAMES = ["pv1_name", "pv2_name", "pv3_name", "pv4_name"]
CONF_PV_TOTAL = "pv_total"
CONF_SB_OUT = "sb_out"
CONF_BAT_POWER = "bat_power"
CONF_BAT_INVERT = "bat_invert"
CONF_CAPACITY = "capacity_kwh"
CONF_MIN_SOC = "min_soc"
CONF_PHASES = ["l1", "l2", "l3"]
CONF_PHASE_MODE = "phase_mode"
CONF_FEED_PHASE = "feed_phase"
CONF_GRID = "grid"
CONF_GRID_INVERT = "grid_invert"
CONF_WEATHER = "weather"
CONF_FORECAST = "forecast"
CONF_PEAK = "peak_wp"
CONF_MODULE_WP = "module_wp"
CONF_PRICE = "price"
CONF_FEED_IN = "feed_in"

PHASE_MODES = ["grid", "house"]

DEFAULTS = {
    CONF_CAPACITY: 1.6,
    CONF_MIN_SOC: 10,
    CONF_PHASE_MODE: "grid",
    CONF_FEED_PHASE: 1,
    CONF_GRID_INVERT: False,
    CONF_BAT_INVERT: False,
    CONF_PEAK: 1800,
    CONF_MODULE_WP: 450,
    CONF_PRICE: 0.35,
    CONF_FEED_IN: 0.08,
}

TICK_SECONDS = 10
SERIES_MINUTES = 5
DAYS_KEEP = 400
STORE_VERSION = 1
