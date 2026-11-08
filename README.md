# V2G-Degradation-Optimizer

> **Economic Feasibility & Battery Degradation-Aware V2G Scheduling Simulator**
> *Case Study: SK Hynix Commuter Fleet (20 Hyundai Elec City Double-Decker Buses)*

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/)
[![Optimization](https://img.shields.io/badge/Optimization-Degradation--Penalty-green.svg)]()
[![Domain](<https://img.shields.io/badge/Domain-Battery%20%7C%20V2G%20%7C%20SmartGrid-orange.svg>)]()

---

## 📌 Executive Summary

본 프로젝트는 대형 전기통근버스 20대의 유휴 시간(일일 약 12시간 차고지 대기)을 활용한 전력망 연계(V2G) 운영 모델입니다. 단순 SMP 전력 판매 차익 거래에 치중한 기존 연구와 달리, **전기화학적 수명 열화(Aging Penalty)와 충·방전 왕복 손실(Efficiency)**을 정량 모델링하여 실제 손익 구조를 규명했습니다.

![Scenario Comparison](assets/v2g_cost_comparison.png)

---

## 🔬 Mathematical Formulation

본 모델은 LG HG2 실측 셀 데이터를 기반으로 팩 단위 보정 계수를 적용한 열화 방정식을 채택했습니다.

### 1. Cycle Degradation Model ($k_{cyc}$)

$$
k_{cyc} = 0.844 \left[ DoD^2 \left(\frac{T}{308.15}\right)^3 C^{0.5} \right]^{0.458}
$$

$$
\Delta EFC = \frac{1}{2} \sum |\Delta SOC| \times SOH
$$

* $DoD$: Depth of Discharge ($\max(SOC) - \min(SOC)$)
* $T$: Operating temperature ($298.15\,\text{K}$)
* $C$: C-rate during charge/discharge

### 2. Economic Optimization Objective

$$
\min \text{Total Cost} = \sum_{t} \left( C_{\text{KEPCO}}(t) \cdot P_{\text{chg}}(t) - P_{\text{SMP}}(t) \cdot P_{\text{dis}}(t) \cdot \eta + C_{\text{deg}}(t) \right) + C_{\text{infra}}
$$

---

## 📊 Results & Key Findings

| 시나리오                 | 충전 방식 및 V2G 운영                 | 연간 순운영비(원) | 경제성 평가                              |
| :----------------------- | :------------------------------------ | :---------------: | :--------------------------------------- |
| **A (Day Chg)**    | 주간/일반 중간부하 완속 충전          |      1.83억      | 기준 운영안                              |
| **B (Night V1G)**  | **심야 경부하 집중 충전 (V1G)** | **1.41억** | **연간 약 4,240만 원 절감 (최적)** |
| **C (Active V2G)** | B안 + 주간 고빈도 전력 방전           |      1.62억      | 열화 및 효율 손실로 순손실 발생          |
| **D (Peak V2G)**   | B안 + 피크 시간 선별 방전             |      1.50억      | C안 대비 손실 완화                       |

### 💡 Core Takeaways

1. **현행 전력 단가 체계의 한계**: 현행 KEPCO 심야 요금과 SMP 차익만으로는 방전 시 발생하는 효율 손실(Round-trip loss) 및 배터리 감가상각비를 보전하지 못해, **V2G 실행 시 1kWh당 약 25원 ~ 38.8원의 순손실**이 발생합니다.
2. **정책 보상 단가(BEP) 제언**:
   * 순운영 손실 상쇄 최소 인센티브: **43원 ~ 51원/kWh**
   * 양방향 충전기 인프라(10기, 3.5억 원 / 10년 상각) 회수 포함 단가: **약 125원/kWh**

---

## 🚀 How to Run

```bash
# 가상환경 활성화 및 패키지 설치
source venv/Scripts/activate
pip install -r requirements.txt

# 시뮬레이션 및 차트 생성 실행
python main.py --config config/parameters.yaml
```

---

### 5. 실행 및 GitHub 원격 Push

터미널에서 모델을 실행하여 차트를 생성하고, 모든 파일을 커밋하여 GitHub에 푸시합니다.

```bash
# 1. 시뮬레이션 실행 (콘솔 결과 출력 + assets/v2g_cost_comparison.png 자동 생성)
python main.py --config config/parameters.yaml

# 2. requirements.txt 갱신 (matplotlib 포함)
pip freeze > requirements.txt

# 3. 변경 사항 스테이징 및 커밋
git add .
git commit -m "feat: Add cost comparison visualization and full README documentation"

# 4. GitHub Push
git push -u origin main
```
