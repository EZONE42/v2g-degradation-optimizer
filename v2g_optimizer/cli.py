"""명령줄 진입점: python -m v2g_optimizer <command> [options]

  run          A-E 운영안 실행 -> results/<tag>/scenarios.csv, results.json
  breakeven    C/D/E 손익분기 추가 보상 단가 (이분법)
  sensitivity  SMP 기간/효율/열화 보정/SMP 예측 오차별 결과 비교
  soc-floor    B안 SOC 하한 20-40 % 비교
  calibrate    HG2 실측 자료로 사이클 온도 보정 배수 재현
  all          위 전부 + README용 그림(assets/)
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import scenarios as S
from .breakeven import solve as solve_breakeven
from .calibration import derive_factors
from .params import ROOT, RunOptions, load_params
from .reporting import (margin_decomposition, plot_breakeven, plot_costs, plot_margin_waterfall,
                        plot_profiles, plot_sensitivity, scenario_rows, write_csv, write_json)
from .simulate import Context, evaluate, typical_profile
from .timegrid import clock

RESULTS = ROOT / "results"
ASSETS = ROOT / "assets"


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _opts(a) -> RunOptions:
    return RunOptions(smp_period=a.smp, degradation=a.deg, eta=a.eta, forecast=a.forecast)


def cmd_run(a, figures: bool = False) -> list[dict]:
    p = load_params(a.config, _opts(a))
    ctx = Context.build(p)
    _log(f"[{p.opts.tag()}] 운행일 {len(ctx.days)}일, SOC 보유비용 {ctx.hold:.4f} 원/kWh/h")
    res = []
    for s in S.STANDARD:
        t = time.time()
        r = evaluate(ctx, s, keep_profiles=figures)
        if not r["feasible"]:
            raise SystemExit(f"{s.name}: {r['infeasible_day']} 해 없음")
        res.append(r)
        _log(f"  {s.label:28s} 운영비 {r['net_oper'] / 1e8:6.3f}억 | 판매 {r['kwh_sell'] / 1e3:6.1f} MWh | "
             f"10년 손실 {r['life']['loss10'] * 100:5.2f}% ({time.time() - t:.1f}s)")
    out = RESULTS / p.opts.tag()
    rows = scenario_rows(res)
    write_csv(rows, out / "scenarios.csv")
    base = next(r for r in res if r["name"] == "B")
    decomp = {r["name"]: margin_decomposition(base, r) for r in res if r["name"] in ("C", "D", "E")}
    write_json({"options": p.opts.__dict__, "days": len(ctx.days), "hold_cost": ctx.hold,
                "margin_decomposition": decomp,
                "scenarios": [{k: v for k, v in r.items() if not k.startswith("_")} for r in res]},
               out / "results.json")
    if figures:
        ASSETS.mkdir(exist_ok=True)
        plot_costs(res, ASSETS / "scenario_costs.png")
        plot_margin_waterfall(decomp["C"], ASSETS / "v2g_margin_waterfall.png")
        prof = {r["name"]: {"winter": typical_profile(r, [12, 1, 2], p.q), "summer": typical_profile(r, [7, 8], p.q)}
                for r in res if r["name"] in ("B", "C")}
        plot_profiles(prof, [clock(p, k) for k in range(p.n_step)], ASSETS / "soc_profiles.png")
    _log(f"-> {out.relative_to(ROOT)}/scenarios.csv")
    return rows


def cmd_breakeven(a, figures: bool = False) -> dict:
    p = load_params(a.config, _opts(a))
    ctx = Context.build(p)
    out = {}
    for name, s in S.V2G.items():
        be = solve_breakeven(ctx, s)
        out[name] = be.__dict__
        _log(f"  {s.label:28s} 운영 본전 b = {be.operating_bonus}, 설비 포함 b = {be.with_capex_bonus} 원/kWh")
    write_json(out, RESULTS / p.opts.tag() / "breakeven.json")
    if figures:
        plot_breakeven(out, ASSETS / "breakeven.png")
    return out


# (라벨, 실행 옵션, config 덮어쓰기)
CONDITIONS = [
    ("Base: 2025 SMP, HG2, eta 0.90", dict(), {}),
    ("Recent 12-mo SMP (2025-10~2026-09)", dict(smp_period="recent"), {}),
    ("Efficiency 0.95 (optimistic)", dict(eta=0.95), {}),
    ("Uncorrected B1x1.3 degradation", dict(degradation="b1"), {}),
    ("SMP forecast = previous day", dict(forecast="d1"), {}),
    ("SMP forecast = same day last week", dict(forecast="d7"), {}),
    ("Cold-snap winter consumption (x1.354)", dict(), {"fleet.season_multiplier.winter": 1.354}),
    ("Battery pack value +50%", dict(), {"battery.pack_value_usd_per_kwh": 192.0}),
]


def cmd_sensitivity(a, figures: bool = False) -> list[dict]:
    rows = []
    for label, kw, over in CONDITIONS:
        p = load_params(a.config, RunOptions(**kw), **over)
        ctx = Context.build(p)
        res = {s.name: evaluate(ctx, s) for s in (S.A, S.B, S.C, S.D)}
        dc = margin_decomposition(res["B"], res["C"])
        dd = margin_decomposition(res["B"], res["D"])
        rows.append({"condition": label, "A_eok": round(res["A"]["net_oper"] / 1e8, 3),
                     "B_eok": round(res["B"]["net_oper"] / 1e8, 3),
                     "C_eok": round(res["C"]["net_oper"] / 1e8, 3), "D_eok": round(res["D"]["net_oper"] / 1e8, 3),
                     "B_saving_vs_A_eok": round((res["A"]["net_oper"] - res["B"]["net_oper"]) / 1e8, 3),
                     "C_sell_mwh": round(res["C"]["kwh_sell"] / 1e3, 1),
                     "C_margin_per_kwh": round(dc["net"], 1), "D_margin_per_kwh": round(dd["net"], 1) if dd else "",
                     "D_minus_B_eok": round((res["D"]["net_oper"] - res["B"]["net_oper"]) / 1e8, 4),
                     # 10만 원/년 이내 차이는 동률로 본다 (D는 판매량이 작아 B와 사실상 같음)
                     "best": "+".join(k for k in res if res[k]["net_oper"] - min(r["net_oper"] for r in res.values()) < 1e5)})
        _log(f"  {label:38s} best={rows[-1]['best']}  C {dc['net']:+.1f} 원/kWh")
    write_csv(rows, RESULTS / "sensitivity.csv")
    if figures:
        plot_sensitivity(rows, ASSETS / "sensitivity.png")
    return rows


def cmd_soc_floor(a) -> list[dict]:
    p = load_params(a.config, _opts(a))
    ctx = Context.build(p)
    rows = scenario_rows([evaluate(ctx, s) for s in S.soc_floor_sweep()] + [evaluate(ctx, S.B)])
    rows = [r for r in rows if r["scenario"] != "B"]
    write_csv(rows, RESULTS / p.opts.tag() / "soc_floor.csv")
    for r in rows:
        _log(f"  {r['scenario']:6s} 운영비 {r['net_oper_eok']}억  10년 손실 {r['loss10_pct']}%")
    return rows


def cmd_calibrate(a) -> dict:
    f = derive_factors()
    p = load_params(a.config)
    cfg = dict(zip(p.raw["battery"]["hg2_correction"]["temp_c"], p.raw["battery"]["hg2_correction"]["factor"]))
    for t, v in f.items():
        _log(f"  {t:>3d}°C  재현 {v['factor']:.3f} (점검 {v['n_checkups']}회)  config {cfg.get(float(t))}")
    write_json(f, RESULTS / "hg2_calibration.json")
    return f


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="v2g_optimizer", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["run", "breakeven", "sensitivity", "soc-floor", "calibrate", "all"])
    ap.add_argument("--config", type=Path, default=None, help="설정 YAML (기본 config/default.yaml)")
    ap.add_argument("--smp", default="2025", choices=["2025", "recent"])
    ap.add_argument("--deg", default="hg2", choices=["hg2", "b1"])
    ap.add_argument("--eta", type=float, default=None, help="충/방전 효율 (각각)")
    ap.add_argument("--forecast", default="perfect", choices=["perfect", "d1", "d7"])
    a = ap.parse_args(argv)
    if a.command == "run":
        cmd_run(a)
    elif a.command == "breakeven":
        cmd_breakeven(a)
    elif a.command == "sensitivity":
        cmd_sensitivity(a)
    elif a.command == "soc-floor":
        cmd_soc_floor(a)
    elif a.command == "calibrate":
        cmd_calibrate(a)
    else:
        cmd_calibrate(a)
        cmd_run(a, figures=True)
        cmd_soc_floor(a)
        cmd_breakeven(a, figures=True)
        cmd_sensitivity(a, figures=True)


if __name__ == "__main__":
    main()
