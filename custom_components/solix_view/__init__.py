"""Solix View – Visualisierung der Anker-Solix-Integration im Stil von Cherry Tools.

Liest die Entitäten der Anker-Solix-Integration, rechnet Hausverbrauch je Phase, Autarkie,
Eigenverbrauch, Ersparnis und eine Akku-Prognose für den Sonnenuntergang und zeigt alles
im Panel „Solix View“ in der Seitenleiste.
"""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from . import websocket
from .const import DOMAIN, PANEL_COMPONENT, PANEL_ICON, PANEL_TITLE, PANEL_URL_PATH, STATIC_URL, VERSION
from .engine import Engine

PLATFORMS = [Platform.SENSOR]
_STATIC_REGISTERED = f"{DOMAIN}_static_registered"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    engine = Engine(hass, entry)
    entry.runtime_data = engine
    hass.data[DOMAIN] = engine
    await engine.async_start()

    if not hass.data.get(_STATIC_REGISTERED):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
        )
        websocket.async_register(hass)
        hass.data[_STATIC_REGISTERED] = True

    panel_file = Path(__file__).parent / "frontend" / "solix-view-panel.js"
    mtime = await hass.async_add_executor_job(lambda: int(panel_file.stat().st_mtime))
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        # Elementname je Dateistand, damit nach einem Update nicht die alte Klasse aktiv bleibt
        webcomponent_name=f"{PANEL_COMPONENT}-{VERSION.replace('.', '-')}-{mtime}",
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        module_url=f"{STATIC_URL}/solix-view-panel.js?v={VERSION}-{mtime}",
        require_admin=False,
        config={},
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    engine: Engine = entry.runtime_data
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await engine.async_stop()
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
        hass.data.pop(DOMAIN, None)
    return unloaded
