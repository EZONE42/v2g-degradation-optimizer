"""배터리 열화: NREL BLAST-Lite NMC_Gr_50Ah_B1 식 재구현 + LG HG2 실측 사이클 온도 보정.

q_loss = q_cal + q_cyc,  SOH = 1 − q_loss
  달력  k_cal = 36.2·exp[−4.4·(T/308.15)^−3·(U_a/0.123)^(1/3)],   q_cal ← q_cal + s·Φ(q_cal, Δdays/10⁴; k_cal, 0.708)
  사이클 k_cyc = 0.844·[DoD²·(T/308.15)³·C^0.5]^0.458 · f_cyc(T), q_cyc ← q_cyc + s·Φ(q_cyc, ΔEFC/10⁵; k_cyc, 0.467)
  Φ(q, Δx; k, p) = k·p·(q/k)^((p−1)/p)·Δx   (멱법칙 q = k·x^p 를 상태 q에서 이어 가는 증분)
s = 1.3 (BLAST-Lite 권장 scalar), f_cyc(T) = HG2 실측 순사이클 손실 / B1×1.3 사이클 손실.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .params import Params

T_REF = 308.15


def anode_potential(soc):
    """흑연 음극 평형전위 U_a(SOC) [V] — BLAST-Lite B1."""
    xa = 8.5e-3 + soc * (0.78 - 8.5e-3)
    return (0.6379 + 0.5416 * np.exp(-305.5309 * xa) + 0.044 * np.tanh(-(xa - 0.1958) / 0.1088)
            - 0.1978 * np.tanh((xa - 1.0571) / 0.0854) - 0.6875 * np.tanh((xa + 0.0117) / 0.0529)
            - 0.0175 * np.tanh((xa - 0.5692) / 0.0875))


def k_cal(temp_k, soc):
    return 36.2 * np.exp(-4.4 * (temp_k / T_REF) ** -3 * (anode_potential(soc) / 0.123) ** (1 / 3))


def k_cyc(temp_k, dod, crate):
    return np.abs(0.844 * ((dod ** 2) * (temp_k / T_REF) ** 3 * crate ** 0.5) ** 0.458)


def power_step(q0: float, dx: float, k: float, p: float) -> float:
    """멱법칙 상태 증분 Φ. q0 = 0이면 첫 구간을 k·dx^p 로 시작."""
    if dx == 0:
        return 0.0
    if q0 == 0:
        return k * dx ** p
    return k * p * (q0 / k) ** ((p - 1) / p) * dx


def cycle_correction(p: Params, temp_c):
    """HG2 실측 사이클 온도 보정 배수. degradation='b1'이면 1."""
    if p.opts.degradation != "hg2":
        return np.ones_like(np.asarray(temp_c, dtype=float))
    c = p.raw["battery"]["hg2_correction"]
    return np.interp(temp_c, c["temp_c"], c["factor"])


@dataclass
class B1State:
    q_cal: float = 0.0
    q_cyc: float = 0.0
    scalar: float = 1.3

    @property
    def soh(self) -> float:
        return 1.0 - self.q_cal - self.q_cyc

    def step_day(self, p: Params, soc: np.ndarray, temp_c: np.ndarray) -> float:
        """하루(49점) SOC·팩 온도로 상태를 갱신하고 ΔEFC를 돌려준다."""
        t = np.arange(len(soc)) * p.dt * 3600
        tk = temp_c + 273.15
        q = self.soh
        k1 = np.trapezoid(k_cal(tk, soc), t) / t[-1]
        defc = np.sum(np.abs(np.diff(soc))) / 2 * q
        dod = soc.max() - soc.min()
        cr = np.abs(np.diff(soc)) / p.dt
        cr[cr < 1e-2] = 0
        crate = (np.mean(cr) if cr.any() else 0.0) * q          # BLAST: 시간 가중 평균 C-rate
        k2 = np.trapezoid(k_cyc(tk, dod, crate) * cycle_correction(p, temp_c), t) / t[-1]
        self.q_cal += self.scalar * power_step(self.q_cal, (t[-1] / 86400) / 1e4, k1, 0.708)
        self.q_cyc += self.scalar * power_step(self.q_cyc, defc / 1e5, k2, 0.467)
        return defc


def run_life(p: Params, year_soc: np.ndarray, year_temp: np.ndarray, years: int | None = None) -> dict:
    """1년 운전 시계열을 반복해 수명 경로를 계산한다. year80 = SOH 80% 도달 연차(선형 보간)."""
    years = years or int(p.raw["battery"]["life_years"])
    st = B1State(scalar=float(p.raw["battery"]["degradation_scalar"]))
    hist = []
    for y in range(years):
        for d in range(len(year_soc)):
            st.step_day(p, year_soc[d], year_temp[d])
        hist.append((y + 1, st.q_cal, st.q_cyc))
    tot = [h[1] + h[2] for h in hist]
    eol = float(p.raw["battery"]["eol_loss"])
    year80 = None
    for i, h in enumerate(hist):
        if tot[i] >= eol:
            prev = tot[i - 1] if i else 0.0
            year80 = h[0] - 1 + (eol - prev) / (tot[i] - prev)
            break
    y10 = hist[min(9, years - 1)]
    return {"loss10": float(y10[1] + y10[2]), "cal10": float(y10[1]), "cyc10": float(y10[2]),
            "loss1": float(tot[0]), "loss5": float(tot[min(4, years - 1)]),
            "year80": None if year80 is None else float(year80),
            "soh_path": [float(1 - x) for x in tot]}


def hold_cost_per_kwh_h(p: Params, temp_c: float = 15.0, years: int = 10) -> float:
    """높은 SOC로 1 kWh를 1시간 더 보유할 때의 달력 열화 비용(원) — LP의 SOC 대기 비용 계수.
    SOC 0.5 부근 달력 손실 기울기를 팩 가치로 환산."""
    s = float(p.raw["battery"]["degradation_scalar"])
    tk = np.array(temp_c + 273.15)
    days = 365 * years
    f = lambda soc: s * k_cal(tk, np.array(soc)) * (days / 1e4) ** 0.708
    ds = 0.05
    slope = (f(0.5 + ds) - f(0.5 - ds)) / (2 * ds)
    per_soc = slope / float(p.raw["battery"]["eol_loss"]) * p.pack_value
    return float(per_soc / p.q / (years * 8760))


def annual_degradation_cost(p: Params, loss10: float) -> float:
    """10년 손실을 팩 가치로 환산해 연평균(원/년, 전 차량)."""
    b = p.raw["battery"]
    return loss10 / float(b["eol_loss"]) * p.pack_value * p.n_bus / 10
