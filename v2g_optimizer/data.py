"""시장·기상 데이터 로딩과 운행일 산정. 입력 무결성은 여기서 검증한다."""
from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass

import numpy as np

from .params import Params
from .timegrid import clock


def _d(s: str) -> dt.date:
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:]))


def load_smp(p: Params) -> dict[str, list[float]]:
    """YYYYMMDD → 24개 시간별 SMP. h0 = 00:00–01:00 구간 (KPX '01시' = 구간 끝 표기)."""
    lo, hi = p.raw["market"]["periods"][p.opts.smp_period]
    path = p.path(p.raw["market"]["smp_file"])
    smp: dict[str, list[float]] = {}
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            d = r["기간"].replace("/", "")
            if lo <= d <= hi:
                smp[d] = [float(r[f"{i:02d}시"]) for i in range(1, 25)]
    expected = (_d(hi) - _d(lo)).days + 1
    if len(smp) != expected:
        raise ValueError(f"SMP 날짜 수 {len(smp)} ≠ 기대 {expected} ({lo}–{hi})")
    return smp


def load_smp_all(p: Params) -> dict[str, list[float]]:
    """예측 모드에서 기간 이전 날짜를 참조할 수 있도록 파일 전체를 읽는다."""
    path = p.path(p.raw["market"]["smp_file"])
    with open(path, encoding="utf-8-sig") as f:
        return {r["기간"].replace("/", ""): [float(r[f"{i:02d}시"]) for i in range(1, 25)]
                for r in csv.DictReader(f)}


def operating_days(p: Params, smp: dict) -> list[str]:
    hol = set(p.raw["market"]["holidays"])
    return [d for d in sorted(smp) if _d(d).weekday() < 5 and d not in hol]


@dataclass
class Weather:
    temp: dict[dt.datetime, float]

    @classmethod
    def load(cls, p: Params) -> "Weather":
        path = p.path(p.raw["market"]["temp_file"])
        t: dict[dt.datetime, float] = {}
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                t[dt.datetime.strptime(r["일시"], "%Y-%m-%d %H:%M")] = float(r["기온(°C)"])
        return cls(t)

    def at(self, t: dt.datetime) -> float:
        """정시 실측값을 선형 보간. 2026 날짜는 2025 같은 날로 대체 [가정: 기온 자료 2024–2025]."""
        if t.year == 2026:
            t = t.replace(year=2025)
        base = t.replace(minute=0, second=0, microsecond=0)
        w = (t - base).total_seconds() / 3600
        a = self.temp.get(base)
        b = self.temp.get(base + dt.timedelta(hours=1))
        if a is None and b is None:
            return self.temp[min(self.temp, key=lambda x: abs((x - base).total_seconds()))]
        if a is None:
            return b
        if b is None:
            return a
        return a + (b - a) * w

    def cycle_ambient(self, p: Params, day: str) -> np.ndarray:
        """근무일 day의 사이클(전날 19:00 → 당일 19:00) 칸 중앙 외기온도."""
        start = dt.datetime(int(day[:4]), int(day[4:6]), int(day[6:]), int(p.raw["schedule"]["start_hour"])) \
            - dt.timedelta(days=1)
        return np.array([self.at(start + dt.timedelta(hours=k * p.dt + p.dt / 2)) for k in range(p.n_step)])


def smp_step(p: Params, k: int, smp_prev: list[float], smp_day: list[float]) -> float:
    """칸 k의 SMP. 19–24시 칸은 전날, 0–19시 칸은 근무일 값."""
    n_prev = int((24 - p.raw["schedule"]["start_hour"]) / p.dt)
    return (smp_prev if k < n_prev else smp_day)[int(clock(p, k))]


def prev_day(day: str, n: int = 1) -> str:
    return (_d(day) - dt.timedelta(days=n)).strftime("%Y%m%d")
