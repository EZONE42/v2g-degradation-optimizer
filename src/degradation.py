import numpy as np

class BatteryDegradationModel:
    def __init__(self, config: dict):
        deg = config["degradation"]
        self.k_nom = deg["nominal_temp_k"]
        self.t_op = deg["operating_temp_k"]
        self.coeff = deg["cycle_coeff"]
        self.exp = deg["exponent"]
        self.cost_per_kwh = deg["cell_cost_per_kwh"]
        self.pack_kwh = config["fleet"]["battery_capacity_kwh"]

    def calculate_cycle_loss(self, dod: float, c_rate: float, efc: float) -> tuple[float, float]:
        """
        k_cyc = 0.844 * [DoD^2 * (T/308.15)^3 * C^0.5]^0.458
        용량 감소율 및 열화 비용(원) 반환
        """
        if dod <= 0 or efc <= 0:
            return 0.0, 0.0
        
        temp_ratio = (self.t_op / self.k_nom) ** 3
        inner = (dod ** 2) * temp_ratio * np.sqrt(c_rate)
        k_cyc = self.coeff * (inner ** self.exp)
        
        capacity_loss_ratio = k_cyc * np.sqrt(efc) * 0.01
        degradation_cost = capacity_loss_ratio * self.pack_kwh * self.cost_per_kwh
        return capacity_loss_ratio, degradation_cost