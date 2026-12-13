"""Einrichtung, Sensoren und Optionen gegen einen echten HA-Kern: python tests/t_setup.py"""
import asyncio, os, sys, tempfile, shutil
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant import loader
async def main():
    d = tempfile.mkdtemp(); shutil.copytree(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components", "solix_view"), os.path.join(d, "custom_components", "solix_view"))
    hass = HomeAssistant(d); await er.async_load(hass)
    from homeassistant.helpers import device_registry as dr; await dr.async_load(hass)
    loader.async_setup(hass) if hasattr(loader, "async_setup") else None
    await hass.async_start()
    hass.config.components.update({"frontend","http","panel_custom","websocket_api"})
    import types
    from homeassistant.components import panel_custom, frontend
    async def _reg(*a, **k): print("panel", k.get("webcomponent_name"), k.get("module_url"))
    async def _sp(paths): print("static", paths[0].url_path)
    panel_custom.async_register_panel = _reg
    frontend.async_remove_panel = lambda *a, **k: None
    hass.http = types.SimpleNamespace(async_register_static_paths=_sp)
    from homeassistant import config_entries
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    await hass.config_entries.async_initialize()
    reg = er.async_get(hass)
    reg.async_get_or_create("sensor","anker_solix","state_of_charge",suggested_object_id="sb_soc",translation_key="state_of_charge")
    reg.async_get_or_create("sensor","anker_solix","ac_output_power",suggested_object_id="sb_out",translation_key="ac_output_power")

    r = await hass.config_entries.flow.async_init("solix_view", context={"source": "user"})
    print(r["type"], r.get("step_id"), r.get("errors"))
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"soc":"sensor.sb_soc","capacity_kwh":1.6,"min_soc":10,"bat_invert":False,"sb_out":"sensor.sb_out"})
    print(r["type"], r.get("step_id"))
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"module_wp":450,"peak_wp":1800})
    print(r["type"], r.get("step_id"))
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"phase_mode":"grid","feed_phase":"2","grid_invert":False})
    print(r["type"], r.get("step_id"))
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"price":0.3,"feed_in":0.08})
    print(r["type"], r.get("data"))
    await hass.async_block_till_done()
    sts = sorted(st.entity_id for st in hass.states.async_all("sensor") if st.entity_id.startswith("sensor.solix_view"))
    print(len(sts), sts[:6])
    hass.states.async_set("sensor.sb_soc","66"); hass.states.async_set("sensor.sb_out","250",{"unit_of_measurement":"W"})
    await asyncio.sleep(1.3); await hass.async_block_till_done()
    for e in ["sensor.solix_view_house_consumption","sensor.solix_view_battery_maximum_24_h","sensor.solix_view_battery_forecast_at_sunset"]:
        print(e, hass.states.get(e))
    entry = hass.config_entries.async_entries("solix_view")[0]
    r = await hass.config_entries.options.async_init(entry.entry_id)
    print("opt", r["type"], r.get("step_id"))
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"soc":"sensor.sb_soc","capacity_kwh":2.7,"min_soc":10,"bat_invert":False,"sb_out":"sensor.sb_out"})
    print(r.get("step_id")); r = await hass.config_entries.options.async_configure(r["flow_id"], {"module_wp":450,"peak_wp":1800})
    print(r.get("step_id")); r = await hass.config_entries.options.async_configure(r["flow_id"], {"phase_mode":"grid","feed_phase":"2","grid_invert":False})
    print(r.get("step_id")); r = await hass.config_entries.options.async_configure(r["flow_id"], {"price":0.3,"feed_in":0.08})
    print("opt done", r["type"]); await hass.async_block_till_done()
    print("cap", hass.data["solix_view"].cfg["capacity_kwh"])
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_stop()
asyncio.run(main())
