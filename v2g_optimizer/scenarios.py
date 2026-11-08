"""운영안 정의. 결과보고서의 A–D안 + 차고지 판매(E) + 탐색 격자.

야간 차고지 충전이 있는 B·C·D·E는 이천 계약전력 100 kW(20대 × 대당 5 kW) 설계를 공유한다.
LP는 하루 단위라 연간 최대전력으로 정해지는 기본요금을 직접 볼 수 없으므로, 계약전력을 출력 상한으로
고정해 운영안 간 비교 조건을 같게 만든다 (기본 조건 결과는 상한 30 kW일 때와 동일함을 테스트로 확인).
"""
from __future__ import annotations

from .scheduler import Strategy

A = Strategy("A", label="A 이천 주간 충전만", site_charge_kw=30.0)
SITE_KW_NIGHT = 5.0      # 이천 계약 100 kW ÷ 20대

B = Strategy("B", label="B 야간 차고지 충전 (V1G)", depot_charge_kw=30.0, site_charge_kw=SITE_KW_NIGHT)
C = Strategy("C", label="C 이천 낮 판매 (적극 V2G)", depot_charge_kw=30.0, site_charge_kw=SITE_KW_NIGHT,
             site_discharge_kw=30.0, deg_weight=1.0, n_bidirectional_site=10)
D = Strategy("D", label="D 이천 고가 시간 선별 판매", depot_charge_kw=30.0, site_charge_kw=SITE_KW_NIGHT,
             site_discharge_kw=30.0, deg_weight=4.0, n_bidirectional_site=10)
E = Strategy("E", label="E 차고지 저녁·야간 판매", depot_charge_kw=30.0, depot_discharge_kw=30.0,
             site_charge_kw=SITE_KW_NIGHT, n_bidirectional_depot=10)

STANDARD = [A, B, C, D, E]
V2G = {"C": C, "D": D, "E": E}


def with_(s: Strategy, **kw) -> Strategy:
    d = dict(s.__dict__)
    d.update(kw)
    return Strategy(**d)


def soc_floor_sweep(base: Strategy = B, floors=(0.20, 0.25, 0.30, 0.35, 0.40)) -> list[Strategy]:
    return [with_(base, name=f"{base.name}_L{int(L * 100)}", soc_min=L,
                  label=f"{base.label} · SOC 하한 {int(L * 100)}%") for L in floors]


def v2g_grid(floors=(0.20, 0.25, 0.30), weights=(1.0, 2.5, 4.0, 6.0), site_charge=(5.0, 15.0, 30.0)) -> list[Strategy]:
    """원본 51개 시나리오 중 탐색 격자(36개): SOC 하한 × LP 열화 가중 × 이천 충전 상한."""
    out = []
    for L in floors:
        for m in weights:
            for pc in site_charge:
                out.append(with_(C, name=f"GRID_L{int(L * 100)}_m{m}_pc{int(pc)}", soc_min=L,
                                 deg_weight=m, site_charge_kw=pc, label=""))
    return out
