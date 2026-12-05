"""D-2 point forecasts: LEAR (v3, with EXAA + gas + dwind) vs the point MLP with dwind (live config), descriptive.

Days: common days of LEAR D-2 v3 (07.10.-03.12., only computed for the SQRA calibration) and the MLP runs
(01.09.-30.11.) -> 07.10.-30.11.2026 (n = 55). The MLP was tuned on 01.09.-31.10. (round 2), so its October
numbers are in-sample; LEAR is not tuned. The live point models (SQRA median, ensemble NN + SQRA median) cannot be
evaluated here (the D-2 SQRA needs 60 LEAR calibration days before each day); "NN + LEAR 364" is a proxy.
Figures (reports/nn_tuning/d2_lear_vs_nn/):
- weekly.png   weekly mean of the daily RMSE and of the daily bias (true - forecast) per model
- scatter.png  daily RMSE NN vs LEAR 364 and NN + LEAR 364 vs LEAR 364 (diagonal = equal)
Numbers: summary.json (RMSE per day, bias, GW two-sided p on daily MSE, share of days won).

Usage (repository root): python scripts/analysis/plot_d2_lear_vs_nn.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from plot_d2_variants import INK, INK2, plt  # noqa: E402
from nn_d2_variants import _gw, _read  # noqa: E402

OUT = REPO / "reports" / "nn_tuning" / "d2_lear_vs_nn"
CB = REPO / "results" / "cutoff_backtest" / "D-2" / "v3"
COL = {"NN (Δ Wind, live)": "#00b894", "LEAR 364": "#257de0", "LEAR 112": "#9ec5f0",
       "NN + LEAR 364 (Mittel)": "#f47230"}


def main() -> None:
    lear = {w: _read(CB / f"lear_d{w}.csv") for w in (112, 364)}
    y = lear[364]["y_true"]
    p = {"NN (Δ Wind, live)": _read(REPO / "results/nn_backtest/D-2/point/round2/P4/mlp_point.csv")["y_pred"],
         "LEAR 364": lear[364]["y_pred"], "LEAR 112": lear[112]["y_pred"]}
    p["NN + LEAR 364 (Mittel)"] = (p["NN (Δ Wind, live)"] + p["LEAR 364"]) / 2
    days = sorted(set.intersection(*(set(s.dropna().index.get_level_values(0)) for s in p.values())))
    days = [d for d in days if d <= pd.Timestamp("2026-11-30")]
    idx = y.index[y.index.get_level_values(0).isin(days)]
    err = {k: (y[idx] - s.reindex(idx)) for k, s in p.items()}
    rmse = {k: (e ** 2).groupby(level=0).mean() ** 0.5 for k, e in err.items()}
    bias = {k: e.groupby(level=0).mean() for k, e in err.items()}

    nn, l3, en = "NN (Δ Wind, live)", "LEAR 364", "NN + LEAR 364 (Mittel)"
    summary = {"days": [str(days[0].date()), str(days[-1].date())], "n_days": len(days),
               "models": {k: {"RMSE_daily_mean": round(float(rmse[k].mean()), 2),
                              "bias_true_minus_pred": round(float(err[k].mean()), 2)} for k in p},
               "tests": {}}
    for a, b in ((nn, l3), (en, l3), (en, nn)):
        summary["tests"][f"{a} vs {b}"] = {"gw_two_sided_p": round(_gw(rmse[a], rmse[b], "point"), 3),
                                          "share_days_a_better": round(float((rmse[a] < rmse[b]).mean()), 3)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    print(json.dumps(summary, indent=1, ensure_ascii=False))

    # weekly RMSE and bias
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True)
    for k, c in COL.items():
        for ax, s in ((axes[0], rmse[k]), (axes[1], bias[k])):
            wk = s.groupby(pd.DatetimeIndex(s.index).to_period("W-SUN"))
            m, n = wk.mean(), wk.size()
            m = m[n >= 4]
            ax.plot([q.start_time for q in m.index], m.to_numpy(), color=c, marker="o", ms=3.5,
                    lw=2.2 if k == en else 1.6, ls="--" if k == "LEAR 112" else "-",
                    label=f"{k}: RMSE {rmse[k].mean():.2f}, Bias {err[k].mean():+.1f}")
    axes[0].set_title(f"RMSE pro Tag, Wochenmittel (Wochen mit ≥ 4 Tagen), {days[0]:%d.%m.}–{days[-1]:%d.%m.%Y}, "
                      f"n = {len(days)} Tage", loc="left")
    axes[1].set_title("Bias pro Tag (Ist − Prognose), Wochenmittel: > 0 heißt Prognose zu tief", loc="left")
    axes[1].axhline(0, color=INK2, lw=0.8)
    for ax in axes:
        ax.set_ylabel("€/MWh")
    axes[0].legend(loc="upper left", fontsize=8)
    axes[1].xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%d.%m."))
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"weekly.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # daily scatter
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    for ax, (xk, xs, ys, yl, title) in zip(axes, (
            (l3, rmse[l3], rmse[nn], f"RMSE {nn}",
             f"NN besser an {summary['tests'][f'{nn} vs {l3}']['share_days_a_better']:.0%} der Tage "
             f"(GW p = {summary['tests'][f'{nn} vs {l3}']['gw_two_sided_p']:.2f})"),
            (l3, rmse[l3], rmse[en], f"RMSE {en}",
             f"Mittel besser an {summary['tests'][f'{en} vs {l3}']['share_days_a_better']:.0%} der Tage "
             f"(GW p = {summary['tests'][f'{en} vs {l3}']['gw_two_sided_p']:.2f})"))):
        lim = float(max(xs.max(), ys.max())) * 1.05
        ax.plot([0, lim], [0, lim], color=INK2, lw=0.8)
        ax.scatter(xs, ys, s=16, color=COL[en] if "Mittel" in yl else COL[nn], alpha=0.8, lw=0)
        ax.set_xlim(0, lim)
        ax.set_ylim(0, lim)
        ax.set_xlabel(f"RMSE {xk}, €/MWh")
        ax.set_ylabel(f"{yl}, €/MWh")
        ax.set_title(title, loc="left")
    for ax, who in zip(axes, ("NN", "Mittel")):
        ax.text(0.97, 0.03, f"unter der Diagonale: {who} besser", transform=ax.transAxes, ha="right",
                color=INK2, fontsize=8)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"scatter.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
