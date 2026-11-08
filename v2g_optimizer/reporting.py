"""결과 표·그림. 그림은 CI(폰트 없는 리눅스)에서도 깨지지 않도록 영문 라벨을 쓴다."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

EOK = 1e8   # 억 원

GREY, ACCENT, GOOD, BAD = "#9aa0a6", "#1f6feb", "#2da44e", "#cf222e"


def margin_decomposition(base: dict, v2g: dict) -> dict:
    """B안 대비 V2G 판매 1 kWh당 손익 분해 (원/kWh)."""
    kwh = v2g["kwh_sell"]
    if kwh <= 1:
        return {}
    d = lambda k: (v2g[k] - base[k]) / kwh
    extra_energy = d("energy_buy") + d("basic") + d("night_heat")
    return {"sell_price": v2g["sell"] / kwh, "bonus": v2g["sell_bonus"] / kwh,
            "extra_charging": extra_energy, "extra_degradation": d("deg_cost"),      # 비용(양수)
            "net": -(v2g["net_oper"] - base["net_oper"]) / kwh}


def scenario_rows(results: list[dict]) -> list[dict]:
    base = next(r for r in results if r["name"] == "B")
    rows = []
    for r in results:
        m = margin_decomposition(base, r) if r["name"] != "B" else {}
        rows.append({
            "scenario": r["name"], "label": r["label"],
            "net_oper_eok": round(r["net_oper"] / EOK, 3),
            "vs_B_eok": round((r["net_oper"] - base["net_oper"]) / EOK, 3),
            "energy_buy_eok": round(r["energy_buy"] / EOK, 3), "basic_eok": round(r["basic"] / EOK, 3),
            "night_heat_eok": round(r["night_heat"] / EOK, 3), "degradation_eok": round(r["deg_cost"] / EOK, 3),
            "sell_eok": round(r["sell"] / EOK, 3),
            "capex_annual_eok": round((r["amort"] + r["om"]) / EOK, 3),
            "sell_mwh": round(r["kwh_sell"] / 1e3, 1),
            "avg_sell_price": round(r["avg_sell_price"], 1) if r["avg_sell_price"] else "",
            "margin_per_kwh": round(m["net"], 1) if m else "",
            "loss10_pct": round(r["life"]["loss10"] * 100, 2),
            "year_to_soh80": round(r["life"]["year80"], 1) if r["life"]["year80"] else ">20",
        })
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def write_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


def plot_costs(results: list[dict], path: Path) -> None:
    """운영안별 연간 운영비 구성(설비비 제외) — 판매수입은 음수 막대."""
    names = [r["name"] for r in results]
    comp = [("energy_buy", "Charging energy", "#6e7781"), ("basic", "Demand charge", "#8c959f"),
            ("night_heat", "Pack heating", "#afb8c1"), ("deg_cost", "Battery degradation", "#bf8700")]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = np.arange(len(names))
    bottom = np.zeros(len(names))
    for key, lab, col in comp:
        v = np.array([r[key] / EOK for r in results])
        ax.bar(x, v, 0.55, bottom=bottom, color=col, label=lab)
        bottom += v
    sell = np.array([-(r["sell"] + r["sell_bonus"]) / EOK for r in results])
    ax.bar(x, sell, 0.55, color=GOOD, alpha=0.6, label="Grid sales (revenue)")
    net = [r["net_oper"] / EOK for r in results]
    best = int(np.argmin(net))
    for i, v in enumerate(net):
        ax.plot([i - 0.32, i + 0.32], [v, v], color=ACCENT if i == best else "black", lw=2.5)
        ax.text(i, max(bottom[i], v) + 0.05, f"net {v:.2f}", ha="center", fontsize=9,
                color=ACCENT if i == best else "black", fontweight="bold" if i == best else None)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(x, [r["label"].split(" ", 1)[0] + "\n" + _short(r["name"]) for r in results])
    ax.set_ylabel("Annual operating cost (100M KRW, 20 buses)")
    ax.set_title(f"Night V1G (B) is cheapest at {net[best]:.2f}×100M KRW/yr; selling power (C–E) never beats it\n"
                 "(operating cost only — charger CAPEX reported separately)",
                 fontsize=11, loc="left")
    ax.legend(fontsize=8, ncol=3, loc="upper left", bbox_to_anchor=(0, -0.18), frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def _short(name: str) -> str:
    return {"A": "Site day-charge", "B": "Night V1G", "C": "Active V2G", "D": "Peak-only V2G",
            "E": "Depot evening V2G"}.get(name, name)


def plot_margin_waterfall(dec: dict, path: Path, title_tag: str = "C") -> None:
    """V2G 1 kWh 판매의 손익 분해: 판매가 − 추가 충전비 − 추가 열화비 = 순손익."""
    steps = [("SMP sale", dec["sell_price"]), ("Extra charging\n(to refill SOC)", -dec["extra_charging"]),
             ("Extra battery\ndegradation", -dec["extra_degradation"])]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    run = 0.0
    for i, (lab, v) in enumerate(steps):
        ax.bar(i, v, bottom=run if v >= 0 else run + v, color=GOOD if v >= 0 else BAD, alpha=0.75, width=0.6)
        ax.text(i, run + v + (4 if v >= 0 else -4), f"{v:+.1f}", ha="center", va="bottom" if v >= 0 else "top")
        run += v
    ax.bar(len(steps), dec["net"], color=GREY, width=0.6)
    ax.text(len(steps), dec["net"] - 4, f"{dec['net']:+.1f}", ha="center", va="top", fontweight="bold")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(range(len(steps) + 1), [s[0] for s in steps] + ["Net per kWh"])
    ax.set_ylabel("KRW per kWh sold")
    ax.set_title(f"Scenario {title_tag}: each kWh sold loses {abs(dec['net']):.1f} KRW vs night V1G",
                 fontsize=11, loc="left")
    ax.text(0.99, 0.97, "green = income, red = cost", transform=ax.transAxes, ha="right", va="top",
            fontsize=8, color="#57606a")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def plot_breakeven(curves: dict[str, dict], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.4))
    for i, (name, be) in enumerate(curves.items()):
        b = [c["bonus"] for c in be["curve"]]
        g = [c["gain"] / 1e6 for c in be["curve"]]
        col, ls = [(ACCENT, "-"), ("#57606a", "--"), (GREY, ":")][i % 3]
        op = f"{be['operating_bonus']:.0f}" if be["operating_bonus"] is not None else "n/a"
        full = f"{be['with_capex_bonus']:.0f}" if be["with_capex_bonus"] is not None else "n/a"
        ax.plot(b, g, marker="o", color=col, ls=ls, lw=2 if i == 0 else 1.4,
                label=f"{name}: {_short(name)}  (break-even {op} / incl. chargers {full} KRW/kWh)")
        ax.axhline(be["bidirectional_annual"] / 1e6, color="#bf8700", lw=0.8, ls="--")
    ax.axhline(0, color="black", lw=0.8)
    ax.text(1.0, 0.02, "dashed = bidirectional charger increment (10 units, 10-yr amortised)",
            transform=ax.transAxes, ha="right", fontsize=8, color="#bf8700")
    ax.set_xlabel("Extra payment on top of SMP, b (KRW/kWh)")
    ax.set_ylabel("Gain vs night V1G (M KRW/yr)")
    first = next(iter(curves.values()))
    ax.set_title(f"V2G needs ≥{first['operating_bonus']:.0f} KRW/kWh extra to break even "
                 f"(≥{first['with_capex_bonus']:.0f} incl. chargers)", fontsize=11, loc="left")
    ax.legend(fontsize=8, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def plot_profiles(profiles: dict, clock: list[float], path: Path) -> None:
    """대표일 SOC 궤적 (겨울/여름) — B vs C."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    x = np.arange(len(clock) + 1)
    ticks = list(range(0, len(clock) + 1, 6))
    for ax, season in zip(axes, ("winter", "summer")):
        for name, col in (("B", GREY), ("C", ACCENT)):
            ax.plot(x, profiles[name][season]["soc_pct"], color=col, lw=2, label=f"{name}: {_short(name)}")
        ax.axvspan(24, 27, color="#eaeef2"); ax.axvspan(45, 48, color="#eaeef2")
        ax.axvspan(27, 45, color="#ddf4ff", alpha=0.5)
        ax.set_xticks(ticks, [f"{int((19 + t * 0.5) % 24):02d}:00" for t in ticks], fontsize=8)
        ax.set_title(f"{season.capitalize()} average day", fontsize=10, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("SOC (%)")
    axes[0].text(25.5, 8, "drive", ha="center", fontsize=7, color="#57606a")
    axes[0].text(36, 8, "factory (V2G window)", ha="center", fontsize=7, color="#0969da")
    axes[1].legend(fontsize=8, frameon=False)
    fig.suptitle("V2G cycles the pack harder in the day window; V1G keeps SOC flat until the evening",
                 fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def plot_sensitivity(rows: list[dict], path: Path) -> None:
    """조건별 C안 판매 1 kWh당 손익 — 모든 조건에서 0 아래인지."""
    labels = [r["condition"] for r in rows]
    v = [r["C_margin_per_kwh"] for r in rows]
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(rows) + 1.4))
    y = np.arange(len(rows))[::-1]
    ax.barh(y, v, color=[ACCENT if i == 0 else GREY for i in range(len(rows))], height=0.55)
    for yi, vi in zip(y, v):
        ax.text(vi / 2, yi, f"{vi:.1f}", va="center", ha="center", fontsize=8, color="white", fontweight="bold")
    ax.axvline(0, color="black", lw=0.8)
    ax.set_yticks(y, labels, fontsize=8)
    ax.set_xlabel("Scenario C margin per kWh sold vs night V1G (KRW/kWh)")
    ax.set_title("V2G stays loss-making under every tested assumption", fontsize=11, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
