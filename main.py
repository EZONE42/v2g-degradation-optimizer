import argparse
import yaml
from src.degradation import BatteryDegradationModel
from src.financial_model import EconomicEvaluator
from src.visualizer import plot_scenario_comparison

def run_simulation(config_path: str):
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    deg_model = BatteryDegradationModel(cfg)
    econ_model = EconomicEvaluator(cfg)
    
    buses = cfg["fleet"]["bus_count"]
    days = cfg["fleet"]["annual_operating_days"]
    daily_driving_kwh = cfg["fleet"]["daily_mileage_km"] * cfg["fleet"]["consumption_kwh_per_km"]
    eff = cfg["tariffs"]["efficiency"]

    print("=" * 80)
    print(" V2G 충방전 스케줄링 & 배터리 열화 경제성 평가 시뮬레이션")
    print(f" 대상: 현대 일렉시티 2층버스 {buses}대 | 일일 주행소모량: {daily_driving_kwh:.1f} kWh/대")
    print("=" * 80 + "\n")

    results = {}

    # A안: 주간 충전 (Baseline)
    a_chg = (daily_driving_kwh / eff) * cfg["tariffs"]["kepco_day_tou"] * buses * days
    _, a_deg = deg_model.calculate_cycle_loss(dod=0.47, c_rate=0.5, efc=125)
    results["A (Day Chg)"] = econ_model.evaluate_scenario(a_chg, 0.0, a_deg * buses)

    # B안: 야간 완속 집중 충전 (V1G 최적화)
    b_chg = (daily_driving_kwh / eff) * cfg["tariffs"]["kepco_night_tou"] * buses * days
    _, b_deg = deg_model.calculate_cycle_loss(dod=0.47, c_rate=0.3, efc=125)
    results["B (Night V1G)"] = econ_model.evaluate_scenario(b_chg, 0.0, b_deg * buses)

    # C안: 적극적 V2G (주간 100kWh 방전/대)
    c_v2g_kwh = 100.0 * buses * days
    c_chg = ((daily_driving_kwh + 100.0) / eff) * cfg["tariffs"]["kepco_night_tou"] * buses * days
    c_rev = c_v2g_kwh * eff * cfg["tariffs"]["smp_average"]
    _, c_deg = deg_model.calculate_cycle_loss(dod=0.73, c_rate=0.8, efc=210)
    results["C (Active V2G)"] = econ_model.evaluate_scenario(c_chg, c_rev, c_deg * buses)

    # D안: 선별적 V2G (피크시간대 50kWh 방전/대)
    d_v2g_kwh = 50.0 * buses * days
    d_chg = ((daily_driving_kwh + 50.0) / eff) * cfg["tariffs"]["kepco_night_tou"] * buses * days
    d_rev = d_v2g_kwh * eff * cfg["tariffs"]["smp_peak"]
    _, d_deg = deg_model.calculate_cycle_loss(dod=0.60, c_rate=0.5, efc=165)
    results["D (Peak V2G)"] = econ_model.evaluate_scenario(d_chg, d_rev, d_deg * buses)

    # 결과 테이블 출력
    print(f"{'시나리오':<16} | {'충전비용(원)':<14} | {'V2G판매(원)':<12} | {'열화비용(원)':<12} | {'연간 순운영비(원)':<15}")
    print("-" * 80)
    for name, res in results.items():
        print(f"{name:<16} | {res['charging_cost']:>14,.0f} | {res['v2g_revenue']:>12,.0f} | {res['degradation_cost']:>12,.0f} | {res['total_opex']:>15,.0f}")

    # 손익분기점(BEP) 분석
    b_base = results["B (Night V1G)"]["total_opex"]
    c_loss = results["C (Active V2G)"]["total_opex"] - b_base
    d_loss = results["D (Peak V2G)"]["total_opex"] - b_base

    c_opex_bep, c_tot_bep = econ_model.calculate_bep(c_loss, c_v2g_kwh)
    d_opex_bep, d_tot_bep = econ_model.calculate_bep(d_loss, d_v2g_kwh)

    print("\n[손익분기점(BEP) 분석 결과]")
    print(f"1. B안(야간 V1G) 절감액: A안 대비 연간 약 {(results['A (Day Chg)']['total_opex'] - b_base)/1e7:.2f}천만 원 절감")
    print(f"2. C안(적극 V2G): 1kWh당 {c_loss/c_v2g_kwh:.1f}원 손해 -> 운영상쇄 단가: {c_opex_bep:.1f}원/kWh (설비비 포함 {c_tot_bep:.1f}원/kWh)")
    print(f"3. D안(선별 V2G): 1kWh당 {d_loss/d_v2g_kwh:.1f}원 손해 -> 운영상쇄 단가: {d_opex_bep:.1f}원/kWh (설비비 포함 {d_tot_bep:.1f}원/kWh)")
    print("=" * 80)

    # 시각화 실행
    plot_scenario_comparison(results)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config/parameters.yaml")
    args = parser.parse_args()
    run_simulation(args.config)