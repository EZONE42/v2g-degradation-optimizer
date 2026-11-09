"""Tests for 1D lumped-capacitance pack thermal model."""
import numpy as np
import pytest

from v2g_optimizer.thermal import heat_capacity, pack_temperature


def test_heat_capacity_scaling(params):
    c_th = heat_capacity(params)
    t = params.raw["thermal"]
    expected = float(t["ref_heat_capacity_kwh_per_k"]) * params.q / float(t["ref_pack_kwh"])
    assert c_th == pytest.approx(expected, rel=1e-5)
    assert 0.5 < c_th < 1.0


def test_pack_temperature_idle_ambient_tracking(params):
    """When vehicle is idle, pack temperature passively decays toward ambient."""
    active = [False] * 48
    ambient = np.full(48, -10.0)  # Cold ambient
    t_pack, heat = pack_temperature(params, active, ambient, t0=20.0)
    assert t_pack[0] == 20.0
    assert t_pack[-1] < t_pack[0]  # Decayed toward ambient
    assert np.all(heat == 0.0)      # No active heating consumed when idle


def test_pack_temperature_active_heating(params):
    """When active in cold weather, pack heats toward heat_target_c (10 deg C)."""
    active = [True] * 48
    ambient = np.full(48, -5.0)
    t_pack, heat = pack_temperature(params, active, ambient, t0=-5.0)
    assert t_pack[-1] > t_pack[0]
    assert np.all(heat >= 0.0)
    assert np.sum(heat) > 0.0
