"""Figure and table for the D-2 point architecture experiment (scripts/analysis/nn_d2_arch.py, autumn runs).

Decomposition of the mean daily MSE (d2_error_anatomy.day_frame): level (squared daily mean error), amplitude
((sd actual - sd forecast)^2) and shape (2 sd_y sd_p (1 - rho)); the three add up to the daily MSE.
Output: reports/nn_tuning/d2_arch/decomposition.{png,svg}, decomposition.csv (also runtime per fit and best epoch).
Usage (repository root): python scripts/analysis/plot_d2_arch.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
import nn_d2_arch as arch  # noqa: E402
from d2_error_anatomy import day_frame  # noqa: E402

OUT = REPO / "reports" / "nn_tuning" / "d2_arch"
MODELS = {"base": "Slot-MLP (live)", "DM": "Tages-MLP", "BL": "BiLSTM"}
SETS = {"tune": "Tuning 01.09.–31.10. (n = 61)", "check": "November (n = 30)"}
COMP = {"c_level": ("Niveau", "#257de0"), "c_amp": ("Amplitude", "#f47230"), "c_shape": ("Form", "#00b894")}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def table() -> pd.DataFrame:
    rows = []
    for v in MODELS:
        d = arch._data(v, ["autumn"])
        fits = pd.read_csv(arch.run_dir(v, "autumn") / "fits.csv")
        for s in SETS:
            f = day_frame(*(lambda x: (x["y_true"], x["y_pred"]))(arch._period(d, s)))
            rows.append({"set": s, "model": v, "n_days": len(f), "rmse_daily_mean": ((f["mse"]) ** 0.5).mean(),
                         "mse": f["mse"].mean(), **{c: f[c].mean() for c in COMP},
                         "amplitude_ratio_median": (f["sp"] / f["sy"]).median(), "shape_corr_median": f["rho"].median(),
                         "fit_s_median": fits["runtime_s"].median(), "best_epoch_median": fits["best_epoch"].median()})
    return pd.DataFrame(rows).round(3)


def plot(t: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.2), sharey=True)
    for ax, (s, title) in zip(axes, SETS.items()):
        sub = t[t["set"] == s].set_index("model").loc[list(MODELS)]
        x = range(len(sub))
        bottom = [0.0] * len(sub)
        for c, (label, col) in COMP.items():
            vals = sub[c].to_list()
            ax.bar(x, vals, 0.55, bottom=bottom, color=col, edgecolor="white", linewidth=2, label=label)
            for i, (b, v) in enumerate(zip(bottom, vals)):
                ax.text(i, b + v / 2, f"{v:.0f}", ha="center", va="center", fontsize=8, color="white")
            bottom = [b + v for b, v in zip(bottom, vals)]
        for i, (tot, r) in enumerate(zip(bottom, sub["rmse_daily_mean"])):
            ax.text(i, tot + 25, f"MSE {tot:.0f}\nRMSE/Tag {r:.1f}", ha="center", va="bottom", fontsize=8, color=INK)
        ax.set_xticks(list(x), [MODELS[m] for m in sub.index], fontsize=9, color=INK)
        ax.set_title(title, fontsize=10, color=INK, loc="left")
        ax.grid(False)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.spines["bottom"].set_color(INK2)
        ax.tick_params(axis="y", colors=INK2, labelsize=8, length=0)
    axes[0].set_ylabel("mittlerer Tages-MSE (€/MWh)²", fontsize=9, color=INK2)
    axes[0].set_ylim(0, max(t["mse"]) * 1.25)
    axes[1].legend(frameon=False, fontsize=8, loc="upper right", ncol=3, bbox_to_anchor=(1.0, 1.0))
    fig.suptitle("D-2 Punkt: Fehlerzerlegung je Architektur (Niveau + Amplitude + Form = MSE)", fontsize=11,
                 color=INK, x=0.01, ha="left")
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"decomposition.{ext}", dpi=200 if ext == "png" else None)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    t = table()
    t.to_csv(OUT / "decomposition.csv", index=False)
    print(t.to_string(index=False))
    plot(t)
    print("wrote", OUT.relative_to(REPO))


if __name__ == "__main__":
    main()
