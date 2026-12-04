"""Figures for the D-2 round-2 choice dwind (scripts/analysis/nn_d2_round2.py), autumn 01.09.-30.11.2026 (seen).

- dwind_weekly.png   weekly mean of the daily loss, base vs dwind: point RMSE/day (P4), quantile pinball/day (Q3);
                     tuning part (Sep-Oct) and check part (November) marked
- dwind_scatter.png  daily level error of the point MLP (mean(true) - mean(forecast)) against the daily wind change
                     land c5 vs the previous day, base vs P4, with OLS line and correlation
- dwind_days.png     point MLP, the 2 days where dwind helped most and the 2 where it hurt most
                     (RMSE_base - RMSE_P4), with the Q3 95 % band
Output: reports/nn_tuning/d2_dwind/<name>.png (+ .svg) and selection.json

Usage (repository root): python scripts/analysis/plot_d2_dwind.py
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
from plot_d2_variants import GRID, INK, INK2, SHADE, day_label, plt, top_legend  # noqa: E402
from nn_d2_round2 import run_dir  # noqa: E402
from nn_d2_variants import _daily, _file, _read  # noqa: E402
from pipeline.nn.features import compact_frame  # noqa: E402
from pipeline.features import build as fb  # noqa: E402

OUT = REPO / "reports" / "nn_tuning" / "d2_dwind"
START, END, CHECK = "2026-09-01", "2026-11-30", pd.Timestamp("2026-11-01")
CB, CD = "#257de0", "#00b894"
LAB = {"base": "ohne Δ Wind (bisher)", "dw": "mit Δ Wind (neu, live)"}


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


def autumn(d: pd.DataFrame) -> pd.DataFrame:
    days = d.index.get_level_values(0)
    return d[(days >= START) & (days <= END)]


def main() -> None:
    p = {"base": autumn(_read(_file("point", run_dir("point", "base")))),
         "dw": autumn(_read(_file("point", run_dir("point", "P4"))))}
    q = {"base": autumn(_read(_file("quantile", run_dir("quantile", "base")))),
         "dw": autumn(_read(_file("quantile", run_dir("quantile", "Q3"))))}
    lp = {k: _daily("point", v) for k, v in p.items()}
    lq = {k: _daily("quantile", v) for k, v in q.items()}
    sel = {}

    # 1. weekly losses
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True)
    for ax, loss, title in ((axes[0], lp, "Punkt-NN: RMSE pro Tag, Wochenmittel"),
                            (axes[1], lq, "Quantil-NN: Pinball pro Tag, Wochenmittel")):
        for k, c in (("base", CB), ("dw", CD)):
            s = loss[k]
            wk = s.groupby(pd.DatetimeIndex(s.index).to_period("W-SUN")).mean()
            x = [pp.start_time for pp in wk.index]
            ax.plot(x, wk.to_numpy(), color=c, marker="o", ms=3.5,
                    label=f"{LAB[k]}: Sep–Okt {s[s.index < CHECK].mean():.2f}, Nov {s[s.index >= CHECK].mean():.2f}")
        ax.axvspan(CHECK - pd.Timedelta(days=3), pd.Timestamp(END), color=SHADE, zorder=0)
        ax.set_title(title, loc="left")
        ax.set_ylabel("€/MWh")
        ax.legend(loc="upper left", fontsize=8)
    axes[1].text(CHECK, axes[1].get_ylim()[1], " Kontrolle November", va="top", color=INK2, fontsize=8)
    axes[1].xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%d.%m."))
    fig.tight_layout()
    save(fig, "dwind_weekly")

    # 2. level error vs wind change
    f = compact_frame("D-2", frame=fb.load_cache("D-2", check_inputs=False))
    dwind = f["dwind_land"].groupby(level=0).first()
    dwind.index = pd.DatetimeIndex(dwind.index)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    for ax, (k, c) in zip(axes, (("base", CB), ("dw", CD))):
        err = (p[k]["y_true"] - p[k]["y_pred"]).groupby(level=0).mean()
        x = dwind.reindex(err.index).to_numpy()
        ok = np.isfinite(x)
        r = float(np.corrcoef(x[ok], err.to_numpy()[ok])[0, 1])
        b = np.polyfit(x[ok], err.to_numpy()[ok], 1)
        ax.scatter(x, err, s=14, color=c, alpha=0.75, lw=0)
        xs = np.linspace(np.nanmin(x), np.nanmax(x), 2)
        ax.plot(xs, np.polyval(b, xs), color=INK, lw=1.2)
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_title(f"{LAB[k]}\nr = {r:.2f}, Steigung {b[0]:.1f} €/MWh je m/s (n = {int(ok.sum())})", loc="left")
        ax.set_xlabel("Δ Wind Land (Tagesmittel D minus D-1), m/s")
        sel[f"scatter_{k}"] = {"r": round(r, 3), "slope": round(float(b[0]), 2), "n": int(ok.sum())}
    axes[0].set_ylabel("Niveaufehler Ist − Prognose (Tagesmittel), €/MWh")
    fig.tight_layout()
    save(fig, "dwind_scatter")

    # 3. days with the largest gain / loss
    diff = (lp["base"] - lp["dw"]).sort_values()
    picks = [(d, "Δ Wind besser") for d in diff.index[::-1][:2]] + [(d, "Δ Wind schlechter") for d in diff.index[:2]]
    sel["days"] = [{"day": str(d.date()), "rmse_base": round(float(lp["base"][d]), 1),
                    "rmse_dwind": round(float(lp["dw"][d]), 1), "dwind_land": round(float(dwind.get(d, np.nan)), 2),
                    "kind": k} for d, k in picks]
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.6), sharex=True)
    for ax, (d, k) in zip(axes.flat, picks):
        a, b, qq = p["base"].loc[d], p["dw"].loc[d], q["dw"].loc[d]
        h = (a.index.to_numpy() - 1) / 4
        ax.fill_between(h, qq["q0.025"], qq["q0.975"], color=CD, alpha=0.15, lw=0, label="Quantil-NN mit Δ Wind: 95-%-Band")
        ax.plot(h, a["y_pred"], color=CB, lw=1.6, label=f"Punkt-NN {LAB['base']}")
        ax.plot(h, b["y_pred"], color=CD, lw=2.0, label=f"Punkt-NN {LAB['dw']}")
        ax.plot(h, a["y_true"], color=INK, lw=1.2, label="Ist-Preis SDAC")
        ax.set_title(f"{k}: {day_label(d)}, Δ Wind {dwind.get(d, np.nan):+.1f} m/s\n"
                     f"RMSE {lp['base'][d]:.1f} → {lp['dw'][d]:.1f} €/MWh", loc="left")
        ax.set_xticks(range(0, 25, 6))
    for ax in axes[1]:
        ax.set_xlabel("Stunde (Berlin)")
    for ax in axes[:, 0]:
        ax.set_ylabel("€/MWh")
    top_legend(fig, axes[0, 0], 2)
    save(fig, "dwind_days")
    (OUT / "selection.json").write_text(json.dumps(sel, indent=1))
    print(json.dumps(sel, indent=1))


if __name__ == "__main__":
    main()
