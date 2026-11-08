"""운영안 1개를 1년(운행일 전체) 돌려 비용·수명을 집계한다."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .data import Weather, load_smp, load_smp_all, operating_days, prev_day
from .degradation import annual_degradation_cost, hold_cost_per_kwh_h, run_life
from .params import Params
from .scheduler import DayResult, Strategy, solve_day
from .thermal import pack_temperature
from .timegrid import buy_price, clock, locations, season


@dataclass
class Context:
    """한 번 읽어 여러 운영안에 재사용하는 입력."""
    p: Params
    smp: dict
    smp_all: dict
    days: list[str]
    weather: Weather
    hold: float

    @classmethod
    def build(cls, p: Params) -> "Context":
        smp = load_smp(p)
        return cls(p=p, smp=smp, smp_all=load_smp_all(p), days=operating_days(p, smp),
                   weather=Weather.load(p), hold=hold_cost_per_kwh_h(p))

    def plan_prices(self, day: str) -> tuple[list[float], list[float]]:
        """스케줄링용 예측 (전날, 당일) SMP. d1 = 하루 전 실적, d7 = 1주 전 같은 요일 실적 (단순 지속 예측)."""
        lag = {"d1": 1, "d7": 7}[self.p.opts.forecast]
        src_day, src_prev = prev_day(day, lag), prev_day(day, lag + 1)
        day_f = self.smp_all.get(src_day, self.smp[day])
        return self.smp_all.get(src_prev, day_f), day_f


def evaluate(ctx: Context, s: Strategy, keep_profiles: bool = False) -> dict:
    p = ctx.p
    loc = locations(p)
    results: list[DayResult] = []
    for day in ctx.days:
        prev = prev_day(day)
        actual_prev = ctx.smp.get(prev, ctx.smp[day])        # 기간 첫날은 전날 자료 대신 당일 값 (원본과 동일)
        plan_prev, plan_day = (None, None) if p.opts.forecast == "perfect" else ctx.plan_prices(day)
        r = solve_day(p, s, ctx.hold, day, actual_prev, ctx.smp[day], plan_prev, plan_day)
        if r is None:
            return {"name": s.name, "feasible": False, "infeasible_day": day}
        results.append(r)

    # 연간 SOC·팩 온도 시계열 (운행일 + 비운행일)
    opmap = dict(zip(ctx.days, results))
    year_soc, year_temp = [], []
    last_soc, t_prev = None, None
    heat_cost = heat_kwh = 0.0
    for d in sorted(ctx.smp):
        m = int(d[4:6])
        amb = ctx.weather.cycle_ambient(p, d)
        if d in opmap:
            r = opmap[d]
            soc = r.e / p.q
            active = []
            for k in range(p.n_step):
                if loc[k] in ("drive", "site"):
                    active.append(True)
                elif loc[k] == "depot" and s.night:
                    h = clock(p, k)
                    active.append(r.kwh_buy_depot > 1 and (h >= 22 or h < 7))   # 야간 충전 연결 중 보온
                else:
                    active.append(False)
            temp, heat = pack_temperature(p, active, amb, t_prev)
            for k in range(p.n_step):
                if heat[k] > 0 and loc[k] == "depot":      # 차고지 보온은 계통 전력, 운행 중 보온은 배터리 [단순화]
                    heat_cost += heat[k] * buy_price(p, season(m), clock(p, k)) * p.n_bus
                    heat_kwh += heat[k] * p.n_bus
            last_soc = soc[-1]
        else:
            soc = np.full(p.n_step + 1, last_soc if last_soc is not None else 0.5)
            temp, _ = pack_temperature(p, [False] * p.n_step, amb, t_prev)
        t_prev = float(temp[-1])
        year_soc.append(soc)
        year_temp.append(temp)
    year_soc = np.array(year_soc)
    year_temp = np.array(year_temp)
    life = run_life(p, year_soc, year_temp)

    nb = p.n_bus
    tf = p.raw["tariff"]
    cx = p.raw["capex"]
    buy = sum(r.buy for r in results) * nb
    sell = sum(r.sell for r in results) * nb
    sell_bonus = sum(r.sell_bonus for r in results) * nb
    kwh_buy = sum(r.kwh_buy for r in results) * nb
    kwh_sell = sum(r.kwh_sell for r in results) * nb
    p_dep = max(r.peak_depot for r in results) * nb
    p_site = max(r.peak_site for r in results) * nb
    step = tf["contract_step_kw"]
    contract_dep = math.ceil(p_dep / step) * step if s.night else 0
    contract_site = max(tf["min_site_contract_kw"], math.ceil(p_site / step) * step)  # 역송은 발전 연계로 별도 [가정]
    basic = (contract_dep + contract_site) * tf["basic_per_kw_month"] * 12 * tf["fund_factor"]
    deg_cost = annual_degradation_cost(p, life["loss10"])

    capex = cx["site_charger_total"]
    om = 0.0
    if s.night:
        capex += s.depot_units * cx["depot_charger_unit"]
        om += s.depot_units * cx["depot_charger_om_per_year"]
    capex += (s.n_bidirectional_site + s.n_bidirectional_depot) * cx["bidirectional_increment"]
    amort = capex / cx["life_years"]

    net_oper = buy + heat_cost + basic + deg_cost - sell - sell_bonus
    by_season: dict = {}
    for r in results:
        b = by_season.setdefault(r.season, {"days": 0, "buy": 0.0, "sell": 0.0, "kwh_buy": 0.0, "kwh_sell": 0.0})
        b["days"] += 1
        b["buy"] += r.buy * nb
        b["sell"] += r.sell * nb
        b["kwh_buy"] += r.kwh_buy * nb
        b["kwh_sell"] += r.kwh_sell * nb
    sell_by_hour = np.zeros(24)
    for r in results:
        for k in range(p.n_step):
            sell_by_hour[int(clock(p, k))] += r.d[k] * p.dt * nb
    out = {
        "name": s.name, "label": s.label, "feasible": True, "strategy": s.__dict__,
        "energy_buy": buy, "night_heat": heat_cost, "basic": basic, "deg_cost": deg_cost,
        "sell": sell, "sell_bonus": sell_bonus,
        "net_oper": net_oper,                      # 운영비 = 확인된 자료만 (설비비 제외)
        "amort": amort, "om": om, "capex": capex,  # 견적 전 설비비 — 분리 보고
        "net_cost": net_oper + amort + om,
        "kwh_buy": kwh_buy, "kwh_sell": kwh_sell, "heat_kwh": heat_kwh,
        "avg_sell_price": sell / kwh_sell if kwh_sell > 1 else None,
        "contract_depot_kw": contract_dep, "contract_site_kw": contract_site,
        "life": life, "by_season": by_season, "sell_by_hour_kwh": sell_by_hour.round(1).tolist(),
        "sell_days": sum(1 for r in results if r.kwh_sell > 1),
        "min_soc": float(year_soc.min()), "days": len(ctx.days),
    }
    if keep_profiles:
        out["_profiles"] = results
        out["_year_soc"] = year_soc
        out["_year_temp"] = year_temp
    return out


def typical_profile(res: dict, months: list[int], q: float) -> dict:
    sel = [r for r in res["_profiles"] if r.month in months]
    return {"soc_pct": (np.mean([r.e for r in sel], axis=0) / q * 100).tolist(),
            "charge_kw": np.mean([r.c for r in sel], axis=0).tolist(),
            "discharge_kw": np.mean([r.d for r in sel], axis=0).tolist()}
