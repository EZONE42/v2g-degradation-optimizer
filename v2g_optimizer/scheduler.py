"""하루 충·방전 스케줄 LP (버스 1대 대표, HiGHS).

변수: c_k(충전 kW), d_k(계통 판매 kW), E_k(저장 에너지 kWh), k = 0..47
min Σ_k [ π_buy,k·c_k − (SMP_k + b)·d_k + (λ_deg/η_d)·d_k + h·E_k ]·Δt
s.t. E_{k+1} = E_k + η_c·c_k·Δt − d_k·Δt/η_d − e_drive,k     (에너지 수지)
     L·Q ≤ E_k ≤ SOC_max·Q,   E_48 = E_0                      (SOC 범위, 하루 주기)
     0 ≤ c_k ≤ P_c(장소),  0 ≤ d_k ≤ P_d(장소),  c_k + d_k ≤ max(P_c, P_d)  (충전기 1기)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import lil_matrix

from .data import smp_step
from .params import Params
from .timegrid import buy_price, clock, locations, season


@dataclass(frozen=True)
class Strategy:
    """운영안. 출력은 대당 kW."""
    name: str
    soc_min: float = 0.20
    depot_charge_kw: float = 0.0       # 야간 차고지 충전 (0 = 차고지 충전기 없음)
    depot_discharge_kw: float = 0.0    # 차고지 저녁·야간 판매 (양방향 차고지 충전기)
    site_charge_kw: float = 30.0       # 이천 공장 충전
    site_discharge_kw: float = 0.0     # 이천 공장 판매 (V2G)
    deg_weight: float = 1.0            # LP 열화 벌점 배수 (클수록 판매를 아낌)
    bonus: float = 0.0                 # SMP 외 판매 추가 보상 (원/kWh, 현행 0)
    depot_units: int = 10              # 차고지 충전기 대수 (설비비)
    n_bidirectional_site: int = 0
    n_bidirectional_depot: int = 0
    label: str = ""

    @property
    def night(self) -> bool:
        return self.depot_charge_kw > 0

    @property
    def sells(self) -> bool:
        return self.site_discharge_kw > 0 or self.depot_discharge_kw > 0


@dataclass
class DayResult:
    c: np.ndarray
    d: np.ndarray
    e: np.ndarray
    buy: float
    sell: float
    sell_bonus: float
    season: str
    month: int
    kwh_buy: float
    kwh_sell: float
    kwh_buy_depot: float
    peak_depot: float
    peak_site: float
    extra: dict = field(default_factory=dict)


def solve_day(p: Params, s: Strategy, hold: float, day: str,
              smp_prev: list[float], smp_day: list[float],
              plan_prev: list[float] | None = None, plan_day: list[float] | None = None) -> DayResult | None:
    """근무일 day의 사이클을 최적화한다. plan_*가 주어지면 그 가격(예측)으로 계획하고 실제 SMP로 정산한다."""
    n, dt, q = p.n_step, p.dt, p.q
    eta_c, eta_d = p.eta_c, p.eta_d
    month = int(day[4:6])
    se = season(month)
    loc = locations(p)
    trip = p.trip_kwh(se)
    n_drive = sum(1 for x in loc if x == "drive") // 2          # 편도당 칸 수
    lam = float(p.raw["battery"]["lp_deg_penalty"][se]) * s.deg_weight
    plan_prev = plan_prev if plan_prev is not None else smp_prev
    plan_day = plan_day if plan_day is not None else smp_day

    ic, idd, ie = (lambda k: k), (lambda k: n + k), (lambda k: 2 * n + k)
    nv = 3 * n + 1
    cost = np.zeros(nv)
    lb = np.zeros(nv)
    ub = np.zeros(nv)
    for k in range(n):
        if loc[k] == "depot":
            ub[ic(k)] = s.depot_charge_kw
            ub[idd(k)] = s.depot_discharge_kw
        elif loc[k] == "site":
            ub[ic(k)] = s.site_charge_kw
            ub[idd(k)] = s.site_discharge_kw
        cost[ic(k)] = buy_price(p, se, clock(p, k)) * dt
        cost[idd(k)] = (-(smp_step(p, k, plan_prev, plan_day) + s.bonus) + lam / eta_d) * dt
    for k in range(n + 1):
        lb[ie(k)] = s.soc_min * q
        ub[ie(k)] = float(p.raw["fleet"]["soc_max"]) * q
        cost[ie(k)] = hold * dt

    a_eq = lil_matrix((n + 1, nv))
    b_eq = np.zeros(n + 1)
    for k in range(n):
        a_eq[k, ie(k + 1)] = 1
        a_eq[k, ie(k)] = -1
        a_eq[k, ic(k)] = -eta_c * dt
        a_eq[k, idd(k)] = dt / eta_d
        b_eq[k] = -(trip / n_drive if loc[k] == "drive" else 0.0)
    a_eq[n, ie(n)] = 1
    a_eq[n, ie(0)] = -1

    rows = [k for k in range(n) if ub[ic(k)] > 0 and ub[idd(k)] > 0]
    a_ub = b_ub = None
    if rows:
        a_ub = lil_matrix((len(rows), nv))
        b_ub = np.zeros(len(rows))
        for i, k in enumerate(rows):
            a_ub[i, ic(k)] = 1
            a_ub[i, idd(k)] = 1
            b_ub[i] = max(ub[ic(k)], ub[idd(k)])
        a_ub = a_ub.tocsr()

    res = linprog(cost, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq.tocsr(), b_eq=b_eq,
                  bounds=list(zip(lb, ub)), method="highs")
    if res.status != 0:
        return None
    x = res.x
    c, d, e = x[:n], x[n:2 * n], x[2 * n:]
    buy = sum(c[k] * dt * buy_price(p, se, clock(p, k)) for k in range(n))
    sell = sum(d[k] * dt * smp_step(p, k, smp_prev, smp_day) for k in range(n))   # 정산은 항상 실제 SMP
    depot = [k for k in range(n) if loc[k] == "depot"]
    site = [k for k in range(n) if loc[k] == "site"]
    return DayResult(c=c, d=d, e=e, buy=buy, sell=sell, sell_bonus=d.sum() * dt * s.bonus,
                     season=se, month=month, kwh_buy=c.sum() * dt, kwh_sell=d.sum() * dt,
                     kwh_buy_depot=c[depot].sum() * dt,
                     peak_depot=max([c[k] for k in depot] + [0.0]),
                     peak_site=max([c[k] for k in site] + [0.0]))
