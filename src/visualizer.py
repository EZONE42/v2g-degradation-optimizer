import matplotlib.pyplot as plt
import numpy as np

def plot_scenario_comparison(results: dict, output_path: str = "assets/v2g_cost_comparison.png"):
    """
    A~D 시나리오별 충전비, 열화비, V2G 수익 및 순운영비 비교 차트 생성
    """
    scenarios = list(results.keys())
    charging_costs = [res["charging_cost"] / 1e7 for res in results.values()]
    deg_costs = [res["degradation_cost"] / 1e7 for res in results.values()]
    v2g_revenues = [res["v2g_revenue"] / 1e7 for res in results.values()]
    total_opex = [res["total_opex"] / 1e7 for res in results.values()]

    x = np.arange(len(scenarios))
    width = 0.22

    fig, ax = plt.subplots(figsize=(10, 6), dpi=300)

    # 막대 차트 플롯 (단위: 천만 원)
    ax.bar(x - width * 1.5, charging_costs, width, label="Charging Cost", color="#4C72B0")
    ax.bar(x - width * 0.5, deg_costs, width, label="Degradation Cost", color="#DD8452")
    ax.bar(x + width * 0.5, v2g_revenues, width, label="V2G Revenue", color="#55A868")
    ax.bar(x + width * 1.5, total_opex, width, label="Net OPEX (Total)", color="#C44E52")

    # 그래프 스타일링
    ax.set_ylabel("Annual Cost (10 Million KRW / yr)", fontsize=11, fontweight="bold")
    ax.set_title("V2G Scenario Feasibility & Cost Breakdown (20 Buses)", fontsize=13, fontweight="bold", pad=15)
    ax.set_xticks(x)
    ax.set_xticklabels(scenarios, fontsize=10, fontweight="bold")
    ax.legend(frameon=True, facecolor="white", edgecolor="none")
    ax.grid(axis="y", linestyle="--", alpha=0.5)

    # 값 라벨링
    for i, val in enumerate(total_opex):
        ax.annotate(f"{val:.1f}", (x[i] + width * 1.5, val),
                    textcoords="offset points", xytext=(0, 5), ha="center",
                    fontsize=9, fontweight="bold", color="#C44E52")

    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    print(f"[Visualizer] 비교 그래프가 성공적으로 생성되었습니다: {output_path}")