"""Interactive Walkthrough: Single-Day LP Dispatch & Battery Degradation Step.

Run with:
    python notebooks/01_quickstart_dispatch_and_degradation.py
"""
import sys
from pathlib import Path

# Add project root to path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from v2g_optimizer.params import load_params
from v2g_optimizer.scheduler import solve_day
from v2g_optimizer import scenarios as S
from v2g_optimizer.simulate import Context
from v2g_optimizer.thermal import pack_temperature
from v2g_optimizer.degradation import B1State
from v2g_optimizer.data import prev_day
from v2g_optimizer.timegrid import locations


def main():
    print("=" * 60)
    print("V2G Degradation Optimizer - Quickstart Walkthrough")
    print("=" * 60)

    # 1. Load Parameters & Context
    params = load_params()
    ctx = Context.build(params)
    target_day = "20250715"  # Summer representative workday
    print(f"[1] Configuration Loaded: {params.n_bus} buses, Pack = {params.q} kWh")
    print(f"    Target Date: {target_day} | Total Workdays in Year: {len(ctx.days)}")

    # 2. Solve Daily Dispatch LP for Strategy B (V1G) and Strategy C (Active V2G)
    p_day = prev_day(target_day)

    res_b = solve_day(params, S.B, ctx.hold, target_day, ctx.smp[p_day], ctx.smp[target_day])
    res_c = solve_day(params, S.C, ctx.hold, target_day, ctx.smp[p_day], ctx.smp[target_day])

    print("\n[2] Daily Dispatch LP Optimization Results (Single Bus):")
    print(f"    - Strategy B (V1G Night Charge):")
    print(f"        Grid Purchase : {res_b.kwh_buy:.1f} kWh ({res_b.buy:,.0f} KRW)")
    print(f"        Grid Sales    : {res_b.kwh_sell:.1f} kWh ({res_b.sell:,.0f} KRW)")
    print(f"    - Strategy C (Active V2G):")
    print(f"        Grid Purchase : {res_c.kwh_buy:.1f} kWh ({res_c.buy:,.0f} KRW)")
    print(f"        Grid Sales    : {res_c.kwh_sell:.1f} kWh ({res_c.sell:,.0f} KRW)")

    # 3. Simulate Single-Day Battery Thermal & Degradation Update (49-point grid)
    loc = locations(params)
    ambient = ctx.weather.cycle_ambient(params, target_day)

    active_b = [loc[k] in ("drive", "site") or (loc[k] == "depot" and res_b.kwh_buy_depot > 1) for k in range(params.n_step)]
    active_c = [loc[k] in ("drive", "site") or (loc[k] == "depot" and res_c.kwh_buy_depot > 1) for k in range(params.n_step)]

    temp_b, _ = pack_temperature(params, active_b, ambient)
    temp_c, _ = pack_temperature(params, active_c, ambient)

    soc_b = res_b.e / params.q
    soc_c = res_c.e / params.q

    state_b, state_c = B1State(), B1State()
    state_b.step_day(params, soc_b, temp_b)
    state_c.step_day(params, soc_c, temp_c)

    print("\n[3] Battery Degradation Delta (1-Day Step):")
    print(f"    - Strategy B SOH: {state_b.soh * 100:.4f}% (Calendar Loss: {state_b.q_cal * 100:.4f}%, Cycle Loss: {state_b.q_cyc * 100:.4f}%)")
    print(f"    - Strategy C SOH: {state_c.soh * 100:.4f}% (Calendar Loss: {state_c.q_cal * 100:.4f}%, Cycle Loss: {state_c.q_cyc * 100:.4f}%)")
    print(f"    => Cycle degradation delta: {(state_c.q_cyc - state_b.q_cyc) * 100:+.4f}%p")
    print("=" * 60)
    print("Quickstart completed successfully.")


if __name__ == "__main__":
    main()
