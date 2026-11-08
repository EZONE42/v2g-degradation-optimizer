"""하루 LP의 물리 제약: 에너지 수지, SOC 범위, 주기 조건, 충전기 1기 동시 사용 금지."""
import numpy as np
import pytest

from v2g_optimizer import scenarios as S
from v2g_optimizer.scheduler import solve_day
from v2g_optimizer.timegrid import locations

DAYS = ["20250115", "20250715", "20251015"]     # 겨울·여름·가을


@pytest.mark.parametrize("day", DAYS)
@pytest.mark.parametrize("strategy", [S.A, S.B, S.C, S.E])
def test_lp_constraints(params, ctx, day, strategy):
    from v2g_optimizer.data import prev_day
    r = solve_day(params, strategy, ctx.hold, day, ctx.smp[prev_day(day)], ctx.smp[day])
    assert r is not None
    q, dt = params.q, params.dt
    loc = locations(params)
    trip = params.trip_kwh(r.season)
    drive = np.array([trip / 3 if x == "drive" else 0.0 for x in loc])
    resid = r.e[1:] - (r.e[:-1] + params.eta_c * r.c * dt - r.d * dt / params.eta_d - drive)
    assert np.abs(resid).max() < 1e-6                              # 에너지 수지
    assert r.e.min() >= strategy.soc_min * q - 1e-6                # SOC 하한
    assert r.e.max() <= 0.9 * q + 1e-6                             # SOC 상한
    assert r.e[-1] == pytest.approx(r.e[0], abs=1e-6)              # 하루 주기
    cap = np.array([max(strategy.depot_charge_kw, strategy.depot_discharge_kw) if x == "depot" else
                    max(strategy.site_charge_kw, strategy.site_discharge_kw) if x == "site" else 0.0 for x in loc])
    assert np.all(r.c + r.d <= cap + 1e-6)                         # 충전기 1기
    assert np.all(r.c[np.array(loc) == "drive"] == 0) and np.all(r.d[np.array(loc) == "drive"] == 0)


def test_round_trip_energy_accounting(ctx):
    """V2G로 판 만큼 더 사야 한다: 추가 구매 ≈ 판매 ÷ 왕복효율 (가이드 정리본 검증 항목)."""
    from v2g_optimizer.simulate import evaluate
    b, c = evaluate(ctx, S.B), evaluate(ctx, S.C)
    extra_buy = c["kwh_buy"] - b["kwh_buy"]
    rt = ctx.p.eta_c * ctx.p.eta_d
    assert extra_buy == pytest.approx(c["kwh_sell"] / rt, rel=0.01)
