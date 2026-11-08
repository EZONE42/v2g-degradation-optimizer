class EconomicEvaluator:
    def __init__(self, config: dict):
        infra = config["infra"]
        self.annual_capex = (infra["bi_directional_chargers"] * infra["charger_unit_cost"]) / infra["depreciation_years"]

    def evaluate_scenario(self, net_charging_cost: float, v2g_revenue: float, deg_cost: float) -> dict:
        total_opex = net_charging_cost - v2g_revenue + deg_cost
        return {
            "charging_cost": net_charging_cost,
            "v2g_revenue": v2g_revenue,
            "degradation_cost": deg_cost,
            "total_opex": total_opex
        }

    def calculate_bep(self, scenario_net_loss: float, v2g_kwh: float) -> tuple[float, float]:
        if v2g_kwh <= 0:
            return 0.0, 0.0
        opex_bep = scenario_net_loss / v2g_kwh
        total_bep = (scenario_net_loss + self.annual_capex) / v2g_kwh
        return opex_bep, total_bep