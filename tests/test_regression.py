"""회귀: 팀 v5 결과(2026-10-21, 가이드 항목별 정리본 표)를 그대로 재현해야 한다."""
import pytest

from v2g_optimizer import scenarios as S
from v2g_optimizer.reporting import margin_decomposition
from v2g_optimizer.simulate import evaluate

V5 = {  # 운영비(억), 판매 MWh, 10년 손실 %
    "A": (2.350, 0.0, 13.43),
    "B": (1.927, 0.0, 11.33),
    "C": (1.978, 131.6, 12.68),
    "D": (1.927, 10.9, 11.43),
}


@pytest.fixture(scope="module")
def results(ctx):
    return {s.name: evaluate(ctx, s) for s in (S.A, S.B, S.C, S.D)}


@pytest.mark.parametrize("name", list(V5))
def test_v5_scenarios(results, name):
    oper, mwh, loss = V5[name]
    r = results[name]
    assert r["net_oper"] / 1e8 == pytest.approx(oper, abs=0.002)
    assert r["kwh_sell"] / 1e3 == pytest.approx(mwh, abs=0.2)
    assert r["life"]["loss10"] * 100 == pytest.approx(loss, abs=0.02)


def test_v5_margin_decomposition(results):
    """판매가 149.2 − 추가 충전비 120.4 − 추가 열화비 67.6 = −38.8원/kWh."""
    m = margin_decomposition(results["B"], results["C"])
    assert m["sell_price"] == pytest.approx(149.2, abs=0.2)
    assert m["extra_charging"] == pytest.approx(120.4, abs=0.3)
    assert m["extra_degradation"] == pytest.approx(67.6, abs=0.3)
    assert m["net"] == pytest.approx(-38.8, abs=0.2)


def test_night_v1g_beats_day_charging(results):
    saving = (results["A"]["net_oper"] - results["B"]["net_oper"]) / 1e8
    assert saving == pytest.approx(0.424, abs=0.002)


def test_site_cap_does_not_change_base_case(ctx, results):
    """B의 이천 충전 상한(5 kW)은 기본 조건 결과를 바꾸지 않는다 (v5의 30 kW와 동일)."""
    r30 = evaluate(ctx, S.with_(S.B, site_charge_kw=30.0))
    assert r30["net_oper"] == pytest.approx(results["B"]["net_oper"], rel=1e-9)
