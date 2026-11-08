"""팩 온도 1차 모델: 주차 중 외기로 지수 수렴, 연결·운행 중에는 보온 목표까지 가열(전력 소모)."""
from __future__ import annotations

import math

import numpy as np

from .params import Params


def heat_capacity(p: Params) -> float:
    t = p.raw["thermal"]
    return float(t["ref_heat_capacity_kwh_per_k"]) * p.q / float(t["ref_pack_kwh"])


def pack_temperature(p: Params, active: list[bool], ambient: np.ndarray, t0: float | None = None):
    """active[k] = True 이면 열관리 가능(운행·충전기 연결). 반환: (n+1 팩 온도 °C, 칸별 가열 kWh)."""
    t = p.raw["thermal"]
    n = p.n_step
    c_th = heat_capacity(p)
    decay = 1 - math.exp(-p.dt / float(t["tau_h"]))
    max_rise = float(t["max_heat_rate_c_per_h"]) * p.dt
    temp = np.zeros(n + 1)
    heat = np.zeros(n)
    temp[0] = t0 if t0 is not None else ambient[0]
    for k in range(n):
        nxt = temp[k] + (ambient[k] - temp[k]) * decay
        h = 0.0
        if active[k]:
            if nxt < t["heat_target_c"]:
                rise = min(t["heat_target_c"] - nxt, max_rise)
                h = rise * c_th
                nxt += rise
            nxt = min(nxt, t["cool_target_c"])
        heat[k] = h
        temp[k + 1] = nxt
    return temp, heat
