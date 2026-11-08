"""손익분기: B안(야간 V1G) 대비 V2G 운영안이 본전이 되는 판매 추가 보상 b(원/kWh).

운영 본전   : net_oper(V2G, b) = net_oper(B)
설비 포함   : net_oper(V2G, b) + 양방향 증분 상각 = net_oper(B)
gain(b) = net_oper(B) − net_oper(V2G, b). 낮은 b 구간에서는 LP가 판매 시간을 바꾸며 소폭 출렁일 수 있으나
0을 한 번만 가로지르는 것을 곡선으로 확인하고(curve), 그 교차점을 이분법으로 찾는다 (허용 오차 0.5원).
"""
from __future__ import annotations

from dataclasses import dataclass

from .scenarios import B, with_
from .scheduler import Strategy
from .simulate import Context, evaluate


@dataclass
class BreakevenResult:
    scenario: str
    operating_bonus: float | None        # 원/kWh
    with_capex_bonus: float | None       # 원/kWh
    bidirectional_annual: float          # 원/년
    curve: list[dict]


def _gain(ctx: Context, s: Strategy, base_oper: float, bonus: float) -> tuple[float, dict]:
    r = evaluate(ctx, with_(s, bonus=bonus))
    if not r["feasible"]:
        raise RuntimeError(f"{s.name} b={bonus} 해 없음 ({r['infeasible_day']})")
    return base_oper - r["net_oper"], r


def _bisect(f, target: float, lo: float, hi: float, tol: float) -> float | None:
    flo, fhi = f(lo) - target, f(hi) - target
    if flo >= 0:
        return lo
    if fhi < 0:
        return None
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if f(mid) - target >= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def solve(ctx: Context, s: Strategy, curve_points=(0, 20, 40, 60, 80, 100, 150), hi: float = 300.0,
          tol: float = 0.5) -> BreakevenResult:
    base = evaluate(ctx, B)
    cx = ctx.p.raw["capex"]
    capex_annual = (s.n_bidirectional_site + s.n_bidirectional_depot) * cx["bidirectional_increment"] / cx["life_years"]
    cache: dict[float, float] = {}

    def gain(b: float) -> float:
        if b not in cache:
            cache[b], _ = _gain(ctx, s, base["net_oper"], b)
        return cache[b]

    op = _bisect(gain, 0.0, 0.0, hi, tol)
    full = _bisect(gain, capex_annual, 0.0, hi, tol)
    curve = []
    for b in curve_points:
        g, r = _gain(ctx, s, base["net_oper"], float(b))
        curve.append({"bonus": b, "gain": g, "kwh_sell": r["kwh_sell"], "avg_sell_price": r["avg_sell_price"],
                      "loss10": r["life"]["loss10"]})
    return BreakevenResult(s.name, op, full, capex_annual, curve)
