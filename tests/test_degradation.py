"""열화 모델: 보정 배수 재현, 멱법칙 상태 갱신의 일관성, 단조성."""
import numpy as np
import pytest

from v2g_optimizer.calibration import derive_factors
from v2g_optimizer.degradation import B1State, k_cal, k_cyc, power_step


def test_hg2_correction_reproducible(params):
    """config의 f_cyc(T)가 HG2 실측 자료에서 그대로 재현되는지."""
    derived = derive_factors()
    cfg = dict(zip(params.raw["battery"]["hg2_correction"]["temp_c"],
                   params.raw["battery"]["hg2_correction"]["factor"]))
    for t, v in derived.items():
        assert v["factor"] == pytest.approx(cfg[float(t)], abs=0.01)
        assert v["n_checkups"] >= 15


def test_power_step_matches_closed_form():
    """Φ로 잘게 쪼개 누적한 값이 q = k·x^p 닫힌 식에 수렴."""
    k, p, x = 0.05, 0.467, 0.02
    q, n = 0.0, 4000
    for _ in range(n):
        q += power_step(q, x / n, k, p)
    assert q == pytest.approx(k * x ** p, rel=0.01)


def test_rates_monotonic():
    assert k_cal(318.15, 0.9) > k_cal(298.15, 0.9) > k_cal(298.15, 0.1)
    assert k_cyc(298.15, 0.8, 0.5) > k_cyc(298.15, 0.4, 0.5)


def test_more_cycling_more_loss(params):
    flat = np.full(49, 0.5)
    cyc = 0.5 + 0.3 * np.sin(np.linspace(0, 4 * np.pi, 49))
    temp = np.full(49, 20.0)
    a, b = B1State(), B1State()
    for _ in range(365):
        a.step_day(params, flat, temp)
        b.step_day(params, cyc, temp)
    assert b.q_cyc > a.q_cyc and b.soh < a.soh
    assert a.q_cyc == 0.0


def test_hold_cost_per_kwh_h_verification(params):
    """Verifies calendar aging hold cost penalty derivation around SOC 0.5 at 15C over 10 years."""
    from v2g_optimizer.degradation import hold_cost_per_kwh_h
    cost = hold_cost_per_kwh_h(params, temp_c=15.0, years=10)
    # Ground truth: 0.6743 KRW / kWh-h
    assert cost == pytest.approx(0.6743, abs=0.001)
    # Temperature sensitivity: hotter pack accelerates calendar aging penalty
    cost_hot = hold_cost_per_kwh_h(params, temp_c=35.0, years=10)
    cost_cold = hold_cost_per_kwh_h(params, temp_c=5.0, years=10)
    assert cost_hot > cost > cost_cold
