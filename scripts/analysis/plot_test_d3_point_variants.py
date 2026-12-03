"""Figures: point MLP start vs. level variants V1-V3 on selected test days and weeks (exploratory, reporting only).

Data: results/nn_backtest/D-3/point/explore_test/<variant>/mlp_point.csv (Mac run 04.12.2026), test 01.09.-30.11.2026.
Selection by RMSE per day / per complete Mon-Sun week: best and worst for the start model, largest improvement
and largest deterioration of any variant vs. start.
Output: reports/test_d3_plot/point_variants_days.png/.svg, point_variants_weeks.png/.svg, point_variants_cases.csv
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "reports" / "test_d3_plot"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
RUNS = {"Start": ("start", "#257de0"), "V1 7-Tage-Niveau": ("V1_level-week", "#f47230"),
        "V2 Verhältnis": ("V2_ratio-week", "#00b894"), "V3 Trend-Lags": ("V3_trend", "#f2a600")}
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(REPO / "results" / "nn_backtest" / "D-3" / "point" / "explore_test" / name / "mlp_point.csv",
                       parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def _style(ax):
    ax.grid(color=GRID, lw=0.8)
    ax.axhline(0, color=INK2, lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_axisbelow(True)
    ax.set_ylabel("€/MWh")


def main() -> None:
    runs = {k: _read(v[0]) for k, v in RUNS.items()}
    y = runs["Start"]["y_true"]
    rm = pd.DataFrame({k: np.sqrt(((d["y_true"] - d["y_pred"]) ** 2).groupby(level=0).mean()) for k, d in runs.items()})
    var = [k for k in RUNS if k != "Start"]
    diff = rm[var].sub(rm["Start"], axis=0)
    days = {"Bester Tag (Start)": rm["Start"].idxmin(), "Schlechtester Tag (Start)": rm["Start"].idxmax(),
            "Größte Verbesserung einer Variante": diff.min(axis=1).idxmin(),
            "Größte Verschlechterung einer Variante": diff.max(axis=1).idxmax()}
    wk = rm.index.to_period("W-SUN")
    full = rm.groupby(wk).size() == 7
    wr = rm.groupby(wk).mean()[full]
    wd = wr[var].sub(wr["Start"], axis=0)
    weeks = {"Beste Woche (Start)": wr["Start"].idxmin(), "Schlechteste Woche (Start)": wr["Start"].idxmax(),
             "Größte Verbesserung einer Variante": wd.min(axis=1).idxmin(),
             "Größte Verschlechterung einer Variante": wd.max(axis=1).idxmax()}
    rows = [{"type": "day", "case": c, "start": d.date(), **rm.loc[d].round(2).to_dict()} for c, d in days.items()]
    rows += [{"type": "week", "case": c, "start": w.start_time.date(), **wr.loc[w].round(2).to_dict()}
             for c, w in weeks.items()]
    cases = pd.DataFrame(rows)
    cases.to_csv(OUT / "point_variants_cases.csv", index=False)
    print(cases.to_string(index=False))

    def label(vals):
        return " · ".join(f"{k.split()[0]} {vals[k]:.1f}" for k in RUNS)

    plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.labelcolor": INK2})
    fig, axes = plt.subplots(2, 2, figsize=(18, 11))
    fig.suptitle("D-3 Testzeitraum (explorativ): Punkt-NN Start vs. Niveau-Varianten, ausgewählte Tage", x=0.01,
                 ha="left", fontsize=13, color=INK)
    for ax, (name, d) in zip(axes.flat, days.items()):
        h = (runs["Start"].loc[d].index - 1) / 4
        for k, (_, c) in RUNS.items():
            ax.plot(h, runs[k].loc[d, "y_pred"], color=c, lw=1.1, marker="o", ms=2.8, mew=0, label=k)
        ax.plot(h, y.loc[d], color=INK, lw=1.3, marker="o", ms=3.0, mew=0, label="Tatsächlicher Preis")
        ax.set_title(f"{name}: {WD[d.weekday()]} {d:%d.%m.%Y}\nRMSE {label(rm.loc[d])}", loc="left", color=INK,
                     fontsize=10.5)
        ax.set_xticks(range(0, 25, 3))
        ax.set_xlim(0, 24)
        ax.set_xlabel("Stunde", color=INK2)
        _style(ax)
    axes.flat[0].legend(frameon=False, fontsize=9, markerscale=2, loc="best")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"point_variants_days.{ext}", dpi=200)

    t_of = lambda d: d.index.get_level_values(0) + pd.to_timedelta((d.index.get_level_values(1) - 1) * 15, unit="min")  # noqa: E731
    fig, axes = plt.subplots(4, 1, figsize=(26, 18))
    fig.suptitle("D-3 Testzeitraum (explorativ): Punkt-NN Start vs. Niveau-Varianten, ausgewählte Wochen (Mo–So)",
                 x=0.01, ha="left", fontsize=13, color=INK)
    for ax, (name, w) in zip(axes, weeks.items()):
        sl = slice(str(w.start_time.date()), str(w.end_time.date()))
        for k, (_, c) in RUNS.items():
            d = runs[k].loc[sl]
            ax.plot(t_of(d), d["y_pred"], color=c, lw=0.7, marker="o", ms=1.6, mew=0, label=k)
        yy = y.loc[sl]
        ax.plot(t_of(yy), yy, color=INK, lw=0.8, marker="o", ms=1.8, mew=0, label="Tatsächlicher Preis")
        ax.set_title(f"{name}: {w.start_time:%d.%m.}–{w.end_time:%d.%m.%Y}   RMSE pro Tag {label(wr.loc[w])}",
                     loc="left", color=INK, fontsize=10.5)
        ax.xaxis.set_major_locator(mdates.DayLocator())
        ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=range(0, 24, 3)))
        ax.grid(which="minor", color=GRID, lw=0.4)
        ax.xaxis.set_major_formatter(plt.FuncFormatter(
            lambda v, _: f"{WD[mdates.num2date(v).weekday()]} {mdates.num2date(v):%d.%m.}"))
        _style(ax)
    axes[0].legend(loc="upper left", frameon=False, ncol=5, markerscale=3)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"point_variants_weeks.{ext}", dpi=200)


if __name__ == "__main__":
    main()
