"""Figures for the D-2 NN variants V0-V3 (scripts/analysis/nn_d2_variants.py), 05.06.-30.11.2026.

Selection of "important" weeks and days (fixed in this script, from the daily losses of the runs):
- weekly.png         weekly mean of the daily loss per variant and D-3 (same configuration); point RMSE/day,
                     quantile pinball/day; weeks (Mon-Sun) with >= 4 forecast days; autumn (seen) shaded
- weeks_exaa.png     point MLP, 15-min prices: the 2 weeks where EXAA helped most (largest mean of
                     RMSE_V1 - RMSE_V0) and the 1 week where it hurt most (smallest mean)
- days_exaa.png      point MLP: the 2 days where EXAA helped most and the 2 where it hurt most (RMSE_V1 - RMSE_V0),
                     with the EXAA input of D-1 (exaa_lag1) dashed
- days_quantile.png  quantile MLP: the 2 days where V2 (live) gained most and the 2 where it lost most vs V0
                     (pinball_V0 - pinball_V2), 95 % band and median of both
Days in the tuning set (05.06.-31.08.) and in autumn (01.09.-30.11., seen) are both eligible.
Sensitivity printed at the end: autumn gain of V2 (quantile) and of V0 vs V1 (point) without the single day with the
largest absolute difference (found 04.12.2026: 25.10.2026, DST change, carries about 64 % of the V2 autumn gain).
Output: reports/nn_tuning/d2_variants/<name>.png (+ .svg) and selection.json

Usage (repository root): python scripts/analysis/plot_d2_variants.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from pipeline.features import build as fb  # noqa: E402
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from nn_d2_variants import _daily, _file, _read, run_dir  # noqa: E402

OUT = REPO / "reports" / "nn_tuning" / "d2_variants"
BT = REPO / "results" / "nn_backtest"
AUTUMN = pd.Timestamp("2026-09-01")
# Reference palette (dataviz skill, validated light mode, slots 1-4 in fixed order); D-3 and inputs in neutral grays.
COL = {"V0": "#257de0", "V1": "#f47230", "V2": "#00b894", "V3": "#f2a600", "D-3": "#8c8c8c"}
INK, INK2, GRID, SHADE = "#191919", "#666666", "#e6e6e6", "#f3f3f3"
LABEL = {"V0": "V0 Basis (mit EXAA)", "V1": "V1 ohne EXAA", "V2": "V2 Niveau = EXAA", "V3": "V3 EXAA nur je MTU",
         "D-3": "D-3 (gleiche Konfiguration)"}
D3 = {"point": ["point/gas_tune/start", "point/gas_test/start"], "quantile": ["gas_tune/G1_gas", "gas_test/G1_gas"]}

plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.titlesize": 10, "axes.titlecolor": INK, "axes.grid": True,
                     "grid.color": GRID, "grid.linewidth": 0.8, "axes.spines.top": False,
                     "axes.spines.right": False, "lines.linewidth": 1.6, "lines.solid_capstyle": "round",
                     "legend.frameon": False, "svg.fonttype": "none"})


def load(kind: str) -> dict[str, pd.DataFrame]:
    d = {v: _read(_file(kind, run_dir(kind, v))) for v in ("V0", "V1", "V2", "V3")}
    d["D-3"] = pd.concat([_read(_file(kind, BT / "D-3" / t)) for t in D3[kind]]).sort_index()
    d["D-3"] = d["D-3"][~d["D-3"].index.duplicated(keep="last")]
    return d


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def day_label(d: pd.Timestamp) -> str:
    return f"{WD[d.weekday()]} {d:%d.%m.%Y}"


def top_legend(fig, ax, ncol: int) -> None:
    """One legend above all panels (figure level, so tight_layout does not distort the grid)."""
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    h, lab = ax.get_legend_handles_labels()
    fig.legend(h, lab, ncol=ncol, loc="upper left", bbox_to_anchor=(0.01, 1.0))


def hours(idx) -> np.ndarray:
    return (np.asarray(idx.get_level_values("mtu")) - 1) / 4


def weekly(data: dict, losses: dict) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True)
    for ax, kind, ylab in zip(axes, ("point", "quantile"), ("RMSE pro Tag (€/MWh)", "Pinball pro Tag (€/MWh)")):
        L = pd.DataFrame(losses[kind])
        L = L.loc[L.index.isin(losses[kind]["V0"].index)]
        wk = L.groupby(pd.DatetimeIndex(L.index).to_period("W-SUN"))
        w = wk.mean()[wk.size() >= 4]
        x = w.index.start_time
        ax.axvspan(AUTUMN, x.max() + pd.Timedelta(days=7), color=SHADE, lw=0, zorder=0)
        for v in ("D-3", "V3", "V2", "V1", "V0"):
            ax.plot(x, w[v], color=COL[v], lw=2 if v in ("V0", "V1") else 1.4,
                    ls="--" if v == "D-3" else "-", label=LABEL[v], zorder=3 if v == "V0" else 2)
        ax.set_ylabel(ylab)
        ax.set_title(f"{'Punkt-NN' if kind == 'point' else 'Quantil-NN'}: Wochenmittel des Tagesverlusts "
                     f"(n = {len(w)} Wochen mit >= 4 Tagen)", loc="left")
        ax.text(AUTUMN + pd.Timedelta(days=2), ax.get_ylim()[1] * 0.97, "Herbst (gesehen)", color=INK2, va="top")
    axes[0].legend(ncol=5, loc="lower left", bbox_to_anchor=(0, 1.12))
    axes[1].set_xlabel("Woche (Montag)")
    axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))
    save(fig, "weekly")


def weeks_exaa(data: dict, losses: dict, sel: dict) -> None:
    diff = losses["point"]["V1"] - losses["point"]["V0"]
    wk = diff.groupby(pd.DatetimeIndex(diff.index).to_period("W-SUN"))
    w = wk.mean()[wk.size() >= 4].sort_values()
    picks = [(p, "EXAA hilft") for p in w.index[::-1][:2]] + [(w.index[0], "EXAA schadet")]
    sel["weeks_exaa"] = [{"week_start": str(p.start_time.date()), "mean_rmse_V1_minus_V0": round(float(w[p]), 2),
                          "kind": k} for p, k in picks]
    fig, axes = plt.subplots(3, 1, figsize=(10, 8.4))
    for ax, (p, k) in zip(axes, picks):
        d0, d1 = data["point"]["V0"], data["point"]["V1"]
        days = pd.DatetimeIndex(d0.index.get_level_values(0))
        m = (days >= p.start_time) & (days <= p.end_time)
        t = days[m] + pd.to_timedelta(hours(d0.index[m]), unit="h")
        ax.plot(t, d0.loc[m, "y_true"], color=INK, lw=1.2, label="Ist-Preis SDAC")
        ax.plot(t, d1.loc[d0.index[m], "y_pred"], color=COL["V1"], label=LABEL["V1"])
        ax.plot(t, d0.loc[m, "y_pred"], color=COL["V0"], lw=2, label=LABEL["V0"])
        r0 = losses["point"]["V0"].loc[p.start_time:p.end_time].mean()
        r1 = losses["point"]["V1"].loc[p.start_time:p.end_time].mean()
        ax.set_title(f"{k}: Woche ab {p.start_time:%d.%m.%Y}, RMSE/Tag mit EXAA {r0:.1f}, ohne {r1:.1f} €/MWh",
                     loc="left")
        ax.set_ylabel("€/MWh")
        ax.xaxis.set_major_locator(mdates.DayLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))
    top_legend(fig, axes[0], 3)
    save(fig, "weeks_exaa")


def days_exaa(data: dict, losses: dict, sel: dict) -> None:
    diff = (losses["point"]["V1"] - losses["point"]["V0"]).sort_values()
    picks = [(d, "EXAA hilft") for d in diff.index[::-1][:2]] + [(d, "EXAA schadet") for d in diff.index[:2]]
    sel["days_exaa"] = [{"day": str(d.date()), "rmse_V1_minus_V0": round(float(diff[d]), 2), "kind": k}
                        for d, k in picks]
    feats = fb.load_cache("D-2", check_inputs=False)["exaa_lag1"]
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.6), sharex=True)
    for ax, (d, k) in zip(axes.flat, picks):
        d0 = data["point"]["V0"].loc[d]
        h = (d0.index.to_numpy() - 1) / 4
        ax.plot(h, feats.loc[d].to_numpy(), color=INK2, lw=1.2, ls="--", label="EXAA D-1 (Input)")
        ax.plot(h, d0["y_true"], color=INK, lw=1.2, label="Ist-Preis SDAC")
        ax.plot(h, data["point"]["V1"].loc[d, "y_pred"], color=COL["V1"], label=LABEL["V1"])
        ax.plot(h, d0["y_pred"], color=COL["V0"], lw=2, label=LABEL["V0"])
        ax.set_title(f"{k}: {day_label(d)}\nRMSE mit EXAA {losses['point']['V0'][d]:.1f}, "
                     f"ohne {losses['point']['V1'][d]:.1f} €/MWh", loc="left")
        ax.set_xticks(range(0, 25, 6))
    for ax in axes[1]:
        ax.set_xlabel("Stunde (Berlin)")
    for ax in axes[:, 0]:
        ax.set_ylabel("€/MWh")
    top_legend(fig, axes[0, 0], 4)
    save(fig, "days_exaa")


def days_quantile(data: dict, losses: dict, sel: dict) -> None:
    diff = (losses["quantile"]["V0"] - losses["quantile"]["V2"]).sort_values()
    picks = [(d, "V2 besser") for d in diff.index[::-1][:2]] + [(d, "V2 schlechter") for d in diff.index[:2]]
    sel["days_quantile"] = [{"day": str(d.date()), "pinball_V0_minus_V2": round(float(diff[d]), 2), "kind": k}
                            for d, k in picks]
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.6), sharex=True)
    for ax, (d, k) in zip(axes.flat, picks):
        for v in ("V0", "V2"):
            q = data["quantile"][v].loc[d]
            h = (q.index.to_numpy() - 1) / 4
            ax.fill_between(h, q["q0.025"], q["q0.975"], color=COL[v], alpha=0.12, lw=0)
            ax.plot(h, q["q0.025"], color=COL[v], lw=0.8)
            ax.plot(h, q["q0.975"], color=COL[v], lw=0.8)
            ax.plot(h, q["q0.500"], color=COL[v], lw=2, label=f"{LABEL[v]}: Median, 95-%-Band")
        ax.plot(h, q["y_true"], color=INK, lw=1.2, label="Ist-Preis SDAC")
        ax.set_title(f"{k}: {day_label(d)}\nPinball V0 {losses['quantile']['V0'][d]:.2f}, "
                     f"V2 {losses['quantile']['V2'][d]:.2f} €/MWh", loc="left")
        ax.set_xticks(range(0, 25, 6))
    for ax in axes[1]:
        ax.set_xlabel("Stunde (Berlin)")
    for ax in axes[:, 0]:
        ax.set_ylabel("€/MWh")
    top_legend(fig, axes[0, 0], 3)
    save(fig, "days_quantile")


def main() -> None:
    data = {k: load(k) for k in ("point", "quantile")}
    losses = {k: {v: _daily(k, d) for v, d in data[k].items()} for k in data}
    sel: dict = {}
    weekly(data, losses)
    weeks_exaa(data, losses, sel)
    days_exaa(data, losses, sel)
    days_quantile(data, losses, sel)
    for kind, a, b in (("quantile", "V0", "V2"), ("point", "V0", "V1")):
        la, lb = (losses[kind][v][losses[kind][v].index >= AUTUMN] for v in (a, b))
        top = (la - lb).abs().idxmax()
        m = la.index != top
        sel[f"sensitivity_{kind}_{b}"] = {"autumn_gain_of_" + b + "_vs_" + a: round(1 - lb.mean() / la.mean(), 4),
                                          "largest_abs_diff_day": str(top.date()),
                                          "gain_without_that_day": round(1 - lb[m].mean() / la[m].mean(), 4),
                                          "n_days": int(len(la))}
    (OUT / "selection.json").write_text(json.dumps(sel, indent=1))
    print(json.dumps(sel, indent=1))


if __name__ == "__main__":
    main()
