import yaml
import numpy as np
import matplotlib.pyplot as plt
from src.degradation import BatteryDegradationModel
from src.financial_model import EconomicEvaluator

def run_sensitivity_analysis(config_path: str = "config/parameters.yaml", output_path: str = "assets/v2g_sensitivity_analysis.png"):
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    buses = cfg["fleet"]["bus_count"]
    days = cfg["fleet"]["annual_operating_days"]
    daily_kwh = cfg["fleet"]["daily_mileage_km"] * cfg["fleet"]["consumption_kwh_per_km"]
    
    # 1. 충방전 왕복 효율(Round-trip Efficiency) 민감도 (0.90 vs 0.92 vs 0.95)
    efficiencies = [0.90, 0.92, 0.95]
    c_opex_by_eff = []
    d_opex_by_eff = []

    for eff in efficiencies:
        temp_cfg = cfg.copy()
        temp_cfg["tariffs"]["efficiency"] = eff
        econ = EconomicEvaluator(temp_cfg)
        deg = BatteryDegradationModel(temp_cfg)
        
        # C안 계산
        c_chg = ((daily_kwh + 100.0) / eff) * temp_cfg["tariffs"]["kepco_night_tou"] * buses * days
        c_rev = (100.0 * buses * days) * eff * temp_cfg["tariffs"]["smp_average"]
        _, c_deg = deg.calculate_cycle_loss(dod=0.73, c_rate=0.8, efc=210)
        c_opex = c_chg - c_rev + (c_deg * buses)
        c_opex_by_eff.append(c_opex / 1e7)

        # D안 계산
        d_chg = ((daily_kwh + 50.0) / eff) * temp_cfg["tariffs"]["kepco_night_tou"] * buses * days
        d_rev = (50.0 * buses * days) * eff * temp_cfg["tariffs"]["smp_peak"]
        _, d_deg = deg.calculate_cycle_loss(dod=0.60, c_rate=0.5, efc=165)
        d_opex = d_chg - d_rev + (d_deg * buses)
        d_opex_by_eff.append(d_opex / 1e7)

    # 2. 작동 온도별 열화 비용 민감도 (15℃ / 288.15K, 25℃ / 298.15K, 35℃ / 308.15K)
    temperatures_c = [15, 25, 35]
    temperatures_k = [288.15, 298.15, 308.15]
    deg_costs_temp = []

    for t_k in temperatures_k:
        temp_cfg = cfg.copy()
        temp_cfg["degradation"]["operating_temp_k"] = t_k
        deg = BatteryDegradationModel(temp_cfg)
        _, loss_cost = deg.calculate_cycle_loss(dod=0.73, c_rate=0.8, efc=210)
        deg_costs_temp.append((loss_cost * buses) / 1e7)

    # 3. 2분할 서브플롯 시각화 차트 생성
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5), dpi=300)

    # Subplot 1: 효율에 따른 순운영비 변화
    x = np.arange(len(efficiencies))
    w = 0.35
    ax1.bar(x - w/2, c_opex_by_eff, w, label="Scenario C (Active V2G)", color="#DD8452")
    ax1.bar(x + w/2, d_opex_by_eff, w, label="Scenario D (Peak V2G)", color="#4C72B0")
    ax1.set_xlabel("Round-Trip Efficiency", fontsize=11, fontweight="bold")
    ax1.set_ylabel("Annual Net OPEX (10M KRW)", fontsize=11, fontweight="bold")
    ax1.set_title("Sensitivity: Charging Efficiency Impact", fontsize=12, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{int(e*100)}%" for e in efficiencies])
    ax1.legend(frameon=True)
    ax1.grid(axis="y", linestyle="--", alpha=0.5)

    # Subplot 2: 온도 상승에 따른 열화 비용 가속
    ax2.plot(temperatures_c, deg_costs_temp, marker="o", linewidth=2.5, color="#C44E52", markersize=8)
    ax2.set_xlabel("Operating Temperature (°C)", fontsize=11, fontweight="bold")
    ax2.set_ylabel("Annual Degradation Cost (10M KRW)", fontsize=11, fontweight="bold")
    ax2.set_title("Sensitivity: Temperature vs. Cell Degradation", fontsize=12, fontweight="bold")
    ax2.set_xticks(temperatures_c)
    ax2.grid(True, linestyle="--", alpha=0.5)

    for i, txt in enumerate(deg_costs_temp):
        ax2.annotate(f"{txt:.2f}", (temperatures_c[i], deg_costs_temp[i]),
                     textcoords="offset points", xytext=(0, 8), ha="center", fontweight="bold")

    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    print(f"[Sensitivity] 민감도 분석 차트 생성 완료: {output_path}")

if __name__ == "__main__":
    run_sensitivity_analysis()