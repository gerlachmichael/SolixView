"""Tests der reinen Rechenlogik: python -m pytest tests/test_logic.py"""

import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "custom_components", "solix_view"))
import logic as L  # noqa: E402


def test_house_phases_grid_mode_adds_feed():
    assert L.house_phases([100, -200, 50], "grid", 2, 400) == [100, 200, 50]
    assert L.house_phases([100, 0, 50], "house", 2, 400) == [100, 0, 50]


def test_ratios():
    assert L.autarky(1000, 250) == 75
    assert L.self_consumption(2000, 500) == 75
    assert L.autarky(0, 0) is None
    assert round(L.savings(4000, 1000, 2000, 0.3, 0.08), 2) == 1.06


def test_time_to():
    full, empty = L.time_to(50, 2.0, 500)
    assert round(full, 2) == 2.0 and empty is None
    full, empty = L.time_to(60, 2.0, -250, min_soc=10)
    assert full is None and round(empty, 2) == 4.0
    assert L.time_to(50, 2.0, 5) == (None, None)


def test_forecast_sim():
    rise = datetime(2026, 6, 1, 5, 0)
    sset = datetime(2026, 6, 1, 21, 0)
    now = datetime(2026, 6, 1, 12, 0)
    sunny = [{"_dt": rise + timedelta(hours=i), "condition": "sunny"} for i in range(17)]
    cloudy = [{"_dt": rise + timedelta(hours=i), "cloud_coverage": 100} for i in range(17)]
    p_sun = L.pv_profile(now, sset, rise, sset, 1800, sunny)
    p_cloud = L.pv_profile(now, sset, rise, sset, 1800, cloudy)
    assert L.energy_kwh(p_sun, 10) > 3 * L.energy_kwh(p_cloud, 10)
    # sonnig: voll; bewölkt mit 300 W Ausgabe: sinkt
    # voll geladen, abends etwas Entladung
    assert 85 < L.simulate_soc(40, 1.6, p_sun, 10, 200) < 100
    assert L.simulate_soc(40, 1.6, p_sun, 10, 0) == 100
    assert L.simulate_soc(40, 1.6, p_cloud, 10, 300, min_soc=10) < 40
    # Reserve wird nicht unterschritten
    assert L.simulate_soc(40, 1.6, [(now, 0.0)] * 60, 10, 800, min_soc=10) == 10
    scaled = L.scale_profile(p_cloud, 2.5)
    assert abs(L.energy_kwh(scaled, 10) - 2.5) < 1e-6


def test_min_max():
    assert L.min_max([(1, 40), (2, 80), (3, 20)], 2) == (20, 80)
    assert L.min_max([], 0) == (None, None)
