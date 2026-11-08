"""하루 사이클의 시간 구조, 계절, 한전 시간대 요금."""
from __future__ import annotations

from .params import Params


def clock(p: Params, k: int) -> float:
    """칸 k(0 = 사이클 시작) → 시각(소수 h, 0–24)."""
    return (p.raw["schedule"]["start_hour"] + k * p.dt) % 24


def locations(p: Params) -> list[str]:
    """칸별 장소: 'depot' | 'drive' | 'site'."""
    s = p.raw["schedule"]
    out = [""] * p.n_step
    for name, loc in (("depot", "depot"), ("drive_am", "drive"), ("site", "site"), ("drive_pm", "drive")):
        a, b = s[name]
        for k in range(a, b):
            out[k] = loc
    if "" in out:
        raise ValueError("schedule 구간이 48칸을 모두 덮지 않습니다")
    return out


def season(month: int) -> str:
    if month in (6, 7, 8):
        return "summer"
    if month in (11, 12, 1, 2):
        return "winter"
    return "spring_fall"


def tou_band(season_: str, hour: float) -> int:
    """0 = 경부하, 1 = 중간부하, 2 = 최대부하 (한전 2026 시간대 구분)."""
    h = int(hour)
    if h >= 22 or h < 8:
        return 0
    if season_ == "winter":
        return 2 if (9 <= h < 12 or 16 <= h < 19) else 1
    return 2 if 15 <= h < 21 else 1


def buy_price(p: Params, season_: str, hour: float) -> float:
    """충전 1 kWh 구매 단가(원) = (전력량요금 + 부가요금) × 기금 계수."""
    t = p.raw["tariff"]
    return (t["energy"][season_][tou_band(season_, hour)] + t["adder"]) * t["fund_factor"]
