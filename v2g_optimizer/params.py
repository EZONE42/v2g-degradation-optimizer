"""입력값 로딩. YAML 하나가 모든 상수의 단일 출처이며, 실행 옵션은 사본에만 반영된다."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "default.yaml"

SEASONS = ("spring_fall", "summer", "winter")


@dataclass(frozen=True)
class RunOptions:
    """실행 옵션 (민감도 축). 기본값 = 결과보고서 기준 조건."""
    smp_period: str = "2025"          # "2025" | "recent"
    degradation: str = "hg2"          # "hg2" (B1 + HG2 사이클 온도 보정) | "b1" (B1×1.3 그대로)
    eta: float | None = None          # 충·방전 효율 덮어쓰기 (None = config 값)
    forecast: str = "perfect"         # "perfect" | "d1" | "d7" — 스케줄링에 쓰는 SMP

    def tag(self) -> str:
        eta = f"{self.eta:.2f}" if self.eta is not None else "cfg"
        return f"smp{self.smp_period}_deg{self.degradation}_eta{eta}_fc{self.forecast}"


@dataclass
class Params:
    raw: dict
    opts: RunOptions = field(default_factory=RunOptions)

    # ---- 자주 쓰는 값
    @property
    def q(self) -> float:
        return float(self.raw["fleet"]["pack_kwh"])

    @property
    def n_bus(self) -> int:
        return int(self.raw["fleet"]["n_bus"])

    @property
    def dt(self) -> float:
        return float(self.raw["schedule"]["dt_h"])

    @property
    def n_step(self) -> int:
        return int(self.raw["schedule"]["n_step"])

    @property
    def eta_c(self) -> float:
        return float(self.opts.eta if self.opts.eta is not None else self.raw["efficiency"]["charge"])

    @property
    def eta_d(self) -> float:
        return float(self.opts.eta if self.opts.eta is not None else self.raw["efficiency"]["discharge"])

    @property
    def pack_value(self) -> float:
        b = self.raw["battery"]
        return float(b["pack_value_usd_per_kwh"]) * float(b["krw_per_usd"]) * self.q

    def trip_kwh(self, season: str) -> float:
        """편도 운행 에너지(kWh). 인증 전비 → 만석 하중 보정 → 계절 배수 → 거리."""
        f = self.raw["fleet"]
        if f.get("trip_kwh_override"):
            return float(f["trip_kwh_override"][season])
        empty = f["gross_weight_kg"] - f["seats"] * f["passenger_kg"]
        kwh_per_km = self.q / f["certified_range_km"] * f["gross_weight_kg"] / empty
        return kwh_per_km * f["season_multiplier"][season] * f["one_way_km"]

    def path(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else ROOT / p


def load_params(config: str | Path | None = None, opts: RunOptions | None = None, **overrides) -> Params:
    """config YAML을 읽어 Params를 만든다. overrides는 'section.key' 형식의 점 경로로 값을 바꾼다."""
    path = Path(config) if config else DEFAULT_CONFIG
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    raw = copy.deepcopy(raw)
    for dotted, value in overrides.items():
        node = raw
        keys = dotted.split(".")
        for k in keys[:-1]:
            node = node[k]
        if keys[-1] not in node:
            raise KeyError(f"알 수 없는 설정 키: {dotted}")
        node[keys[-1]] = value
    opts = opts or RunOptions()
    if opts.smp_period not in raw["market"]["periods"]:
        raise ValueError(f"smp_period는 {list(raw['market']['periods'])} 중 하나여야 합니다")
    if opts.degradation not in ("hg2", "b1"):
        raise ValueError("degradation은 'hg2' 또는 'b1'")
    if opts.forecast not in ("perfect", "d1", "d7"):
        raise ValueError("forecast는 'perfect', 'd1', 'd7' 중 하나")
    if opts.eta is not None and not (0.5 < opts.eta <= 1.0):
        raise ValueError("eta는 0.5 초과 1.0 이하")
    return Params(raw=raw, opts=opts)
