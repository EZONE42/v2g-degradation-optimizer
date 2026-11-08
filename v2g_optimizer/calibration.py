"""HG2 실측 사이클 온도 보정 배수 f_cyc(T) 재현.

자료: Luh & Blank (2024), LG INR18650HG2 228셀 노화 시험, DOI 10.35097/1969 (점검 용량 추출본)
순사이클 손실(T, n) = SOH(보관 셀, SOC 50 %, T, 점검 n) − SOH(사이클 셀, SOC 10–90 %, 1/3C, T, 점검 n)
f_cyc(T) = median_{300 ≤ EFC ≤ 1600} [ 순사이클 손실 / (1.3 · k_cyc(T, DoD 0.8, C 1/3) · (EFC/10⁵)^0.467) ]
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

import numpy as np

from .degradation import k_cyc
from .params import ROOT

DEFAULT_FILE = ROOT / "data" / "hg2_checkups_luh_blank_2024.csv"
V_MAX_90, V_MIN_10 = 4.092, 3.249       # HG2 SOC 90 % / 10 % 전압


def derive_factors(path: Path | str = DEFAULT_FILE, scalar: float = 1.3,
                   efc_window=(300.0, 1600.0)) -> dict[int, dict]:
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    cal = defaultdict(list)                         # (T, cu) → SOH
    cyc = defaultdict(lambda: ([], []))             # (T, cu) → (SOH, EFC)
    for r in rows:
        t, cu = int(r["T"]), int(r["cu"])
        if r["age_type"] == "1" and r["soc_cal"] == "50":
            cal[(t, cu)].append(float(r["soh"]))
        elif (r["age_type"] == "2" and abs(float(r["v_max"]) - V_MAX_90) < 1e-6
              and abs(float(r["v_min"]) - V_MIN_10) < 1e-6
              and float(r["c_chg"]) == 0.33 and float(r["c_dis"]) == 0.33):
            cyc[(t, cu)][0].append(float(r["soh"]))
            cyc[(t, cu)][1].append(float(r["efc"]))
    out = {}
    for t in sorted({k[0] for k in cyc}):
        ratios = []
        for (tt, cu), (soh, efc) in cyc.items():
            if tt != t or (t, cu) not in cal:
                continue
            e = float(np.mean(efc))
            if not (efc_window[0] <= e <= efc_window[1]):
                continue
            net = float(np.mean(cal[(t, cu)])) - float(np.mean(soh))
            b1 = scalar * k_cyc(t + 273.15, 0.8, 1 / 3) * (e / 1e5) ** 0.467
            ratios.append(net / b1)
        out[t] = {"factor": float(np.median(ratios)), "n_checkups": len(ratios)}
    return out
