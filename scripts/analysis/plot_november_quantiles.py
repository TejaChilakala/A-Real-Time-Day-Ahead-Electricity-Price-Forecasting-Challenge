"""November 2026: D-3 quantile MLP (live config) vs D-2 quantile MLP V2 (live config) - are the intervals narrower?

Sources: D-3 results/nn_backtest/D-3/gas_test/G1_gas/mlp.csv (D-3 live: level target, CQR, trend + gas),
         D-2 results/nn_backtest/D-2/variants/V2/mlp.csv (D-2 live: D-3 live + EXAA, level = EXAA of D-1).
Figures (reports/nn_tuning/d2_variants/):
- november_width.png  per day: mean width of the 95 % and 50 % interval and the pinball loss, both models
- november_bands.png  four panels (01.-08., 09.-15., 16.-22., 23.-30.11.; edge days merged into the next/previous
                      week): 15-min prices, D-2 50/95 % bands filled, D-3 95 % band as
                      dashed lines, actual SDAC price
Printed and written to november_width.json: mean width, coverage and pinball per model, share of days on which D-2
is narrower, and a paired t-test on the daily width difference (descriptive; November is part of the seen autumn).

Usage (repository root): python scripts/analysis/plot_november_quantiles.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from plot_d2_variants import COL, GRID, INK, INK2, OUT, WD, plt, save  # noqa: E402
from nn_d2_variants import _daily, _file, _read, run_dir  # noqa: E402

START, END = "2026-11-01", "2026-11-30"
C2, C3 = COL["V2"], "#666666"
LAB = {"D-3": "D-3 Quantil-NN (live)", "D-2": "D-2 Quantil-NN V2 (live)"}


def nov(d: pd.DataFrame) -> pd.DataFrame:
    days = d.index.get_level_values(0)
    return d[(days >= START) & (days <= END)]


def daily_stats(q: pd.DataFrame) -> pd.DataFrame:
    y = q["y_true"]
    return pd.DataFrame({
        "w95": (q["q0.975"] - q["q0.025"]), "w50": (q["q0.750"] - q["q0.250"]),
        "c95": ((y >= q["q0.025"]) & (y <= q["q0.975"])).astype(float),
        "c50": ((y >= q["q0.250"]) & (y <= q["q0.750"])).astype(float)}).groupby(level=0).mean()


def main() -> None:
    q = {"D-3": nov(_read(_file("quantile", REPO / "results/nn_backtest/D-3/gas_test/G1_gas"))),
         "D-2": nov(_read(_file("quantile", run_dir("quantile", "V2"))))}
    common = sorted(set(q["D-3"].index.get_level_values(0)) & set(q["D-2"].index.get_level_values(0)))
    q = {k: v[v.index.get_level_values(0).isin(common)] for k, v in q.items()}
    ds = {k: daily_stats(v).assign(pinball=_daily("quantile", v)) for k, v in q.items()}

    summary = {"n_days": len(common), "period": [START, END]}
    for k, d in ds.items():
        summary[k] = {c: round(float(d[c].mean()), 3) for c in ("w50", "w95", "c50", "c95", "pinball")}
    for w in ("w50", "w95"):
        diff = ds["D-2"][w] - ds["D-3"][w]
        t = stats.ttest_rel(ds["D-2"][w], ds["D-3"][w])
        summary[f"{w}_D2_minus_D3"] = {"mean": round(float(diff.mean()), 2),
                                       "rel": round(float(diff.mean() / ds["D-3"][w].mean()), 4),
                                       "share_days_D2_narrower": round(float((diff < 0).mean()), 3),
                                       "paired_t_p": float(f"{t.pvalue:.2g}")}
    (OUT / "november_width.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))

    # --- figure 1: daily width and pinball
    fig, axes = plt.subplots(3, 1, figsize=(10, 7.4), sharex=True)
    x = pd.DatetimeIndex(common)
    for ax, col, title in zip(axes, ("w95", "w50", "pinball"),
                              ("Breite 95-%-Intervall (Tagesmittel)", "Breite 50-%-Intervall (Tagesmittel)",
                               "Pinball-Verlust pro Tag (kleiner = besser)")):
        for k, c, ls in (("D-3", C3, "--"), ("D-2", C2, "-")):
            m = summary[k][col]
            ax.plot(x, ds[k][col], color=c, ls=ls, marker="o", ms=3,
                    label=f"{LAB[k]}" if col != "w95" else f"{LAB[k]}  (Mittel 95 %: {m:.1f}, "
                    f"Überdeckung 50/95 %: {summary[k]['c50']:.2f}/{summary[k]['c95']:.2f})")
        ax.set_title(title, loc="left")
        ax.set_ylabel("€/MWh")
    axes[-1].xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%d.%m."))
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, ncol=1, loc="upper left", bbox_to_anchor=(0.01, 1.0))
    save(fig, "november_width")

    # --- figure 2: weekly panels with bands
    blocks = [("2026-11-01", "2026-11-08"), ("2026-11-09", "2026-11-15"), ("2026-11-16", "2026-11-22"),
              ("2026-11-23", "2026-11-30")]
    fig, axes = plt.subplots(len(blocks), 1, figsize=(10, 2.5 * len(blocks) + 0.6), sharey=True)
    for ax, (lo, hi) in zip(axes, blocks):
        days = [d for d in x if pd.Timestamp(lo) <= d <= pd.Timestamp(hi)]
        sl = lambda f: f[f.index.get_level_values(0).isin(days)]  # noqa: E731
        a, b = sl(q["D-2"]), sl(q["D-3"])
        t = pd.DatetimeIndex(a.index.get_level_values(0)) + pd.to_timedelta((a.index.get_level_values(1) - 1) * 15, "min")
        ax.fill_between(t, a["q0.025"], a["q0.975"], color=C2, alpha=0.18, lw=0, label="D-2: 95-%-Band")
        ax.fill_between(t, a["q0.250"], a["q0.750"], color=C2, alpha=0.40, lw=0, label="D-2: 50-%-Band")
        ax.plot(t, b["q0.025"].to_numpy(), color=C3, ls="--", lw=0.9, label="D-3: 95-%-Band (Grenzen)")
        ax.plot(t, b["q0.975"].to_numpy(), color=C3, ls="--", lw=0.9)
        ax.plot(t, a["y_true"], color=INK, lw=1.0, label="Ist-Preis SDAC")
        w2, w3 = ds["D-2"].loc[days, "w95"].mean(), ds["D-3"].loc[days, "w95"].mean()
        ax.set_title(f"{WD[days[0].weekday()]} {days[0]:%d.%m.} – {WD[days[-1].weekday()]} {days[-1]:%d.%m.}: Breite 95 % D-2 {w2:.0f} vs D-3 {w3:.0f} €/MWh",
                     loc="left")
        ax.set_ylabel("€/MWh")
        ax.xaxis.set_major_locator(plt.matplotlib.dates.DayLocator())
        ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%d.%m."))
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.5 / fig.get_figheight()))
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, ncol=4, loc="upper left", bbox_to_anchor=(0.01, 1.0))
    save(fig, "november_bands")
    print("wrote", OUT.relative_to(REPO) / "november_width.png", "and november_bands.png")


if __name__ == "__main__":
    main()
