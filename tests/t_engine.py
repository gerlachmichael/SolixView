"""Engine gegen einen echten Home-Assistant-Kern: python tests/t_engine.py  (pip install homeassistant)"""

import asyncio
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components"))

from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.helpers import entity_registry as er  # noqa: E402

from solix_view import config_flow  # noqa: E402
from solix_view.engine import Engine  # noqa: E402


async def main():
    hass = HomeAssistant(tempfile.mkdtemp())
    await er.async_load(hass)
    hass.config.latitude, hass.config.longitude = 50.1, 8.7
    await hass.async_start()

    # Anker-Solix-Entitäten im Register anlegen (Vorschläge)
    reg = er.async_get(hass)
    keys = {"state_of_charge": "sensor.sb_soc", "solar_power_1": "sensor.sb_pv1", "solar_power_2": "sensor.sb_pv2",
            "solar_power_3": "sensor.sb_pv3", "solar_power_4": "sensor.sb_pv4", "solar_power_total": "sensor.sb_pv",
            "ac_output_power": "sensor.sb_out", "grid_power_signed_l1": "sensor.sm_l1",
            "grid_power_signed_l2": "sensor.sm_l2", "grid_power_signed_l3": "sensor.sm_l3",
            "grid_power_signed": "sensor.sm_grid", "battery_energy": "sensor.sb_energy"}
    for k, eid in keys.items():
        reg.async_get_or_create("sensor", "anker_solix", k, suggested_object_id=eid.split(".")[1], translation_key=k)
    hass.states.async_set("sensor.sb_energy", "800", {"capacity": 1600})
    hass.states.async_set("sensor.sb_pv1", "120", {"name": "Süd links", "unit_of_measurement": "W"})
    hass.states.async_set("weather.home", "sunny", {"temperature": 4.5, "cloud_coverage": 10})
    sug = config_flow.suggestions(hass)
    print("Vorschläge:", sug)
    assert sug["soc"] == "sensor.sb_soc" and sug["l3"] == "sensor.sm_l3" and sug["sb_out"] == "sensor.sb_out"
    assert sug["capacity_kwh"] == 1.6 and sug["pv1_name"] == "Süd links" and sug["weather"] == "weather.home"

    cfg = {**sug, "phase_mode": "grid", "feed_phase": 1, "price": 0.30, "feed_in": 0.08}
    cfg.pop("grid")  # Netz aus Summe der Phasen
    entry = types.SimpleNamespace(data=cfg, options={})
    for eid, v in [("sensor.sb_soc", 55), ("sensor.sb_pv1", 120), ("sensor.sb_pv2", 130), ("sensor.sb_pv3", 90),
                   ("sensor.sb_pv4", 60), ("sensor.sb_pv", 400), ("sensor.sb_out", 300),
                   ("sensor.sm_l1", -50), ("sensor.sm_l2", 200), ("sensor.sm_l3", 80)]:
        hass.states.async_set(eid, str(v), {"unit_of_measurement": "W"})
    eng = Engine(hass, entry)
    await eng.async_start()
    await hass.async_block_till_done()
    n = eng.now
    print("jetzt:", {k: n[k] for k in ("soc", "pv", "house", "phases", "grid", "imp", "exp", "bat", "full_h")})
    assert n["phases"] == [250, 200, 80] and n["house"] == 530 and n["grid"] == 230 and n["imp"] == 230
    assert n["pv"] == 400 and n["bat"] == 100 and n["full_h"] is not None

    # Energie zählen: zwei Takte im Abstand von 1 h simulieren
    eng._tick()
    eng._last_tick -= 3600 * 0.03  # 108 s → wird auf 120 s gedeckelt? nein, 108 s
    eng._tick()
    t = eng.evaluate(eng.today)
    print("heute:", t)
    assert t["house"] > 0 and t["imp"] > 0 and 0 < t["autarky"] < 100

    # Einspeisung
    hass.states.async_set("sensor.sm_l2", "-600", {"unit_of_measurement": "W"})
    await asyncio.sleep(1.2)
    await hass.async_block_till_done()
    assert eng.now["exp"] > 0, eng.now
    # Prognose vorhanden (Sonnenzeiten aus Koordinaten)
    print("Prognose:", {k: v for k, v in eng.forecast.items() if k != "hourly"})
    assert eng.forecast.get("soc") is not None
    snap = eng.snapshot()
    hist = eng.history()
    assert snap["today"]["savings"] >= 0 and hist["days"][-1]["date"] == eng.today_date
    await eng.async_stop()
    await hass.async_stop()
    print("alles ok")


asyncio.run(main())
