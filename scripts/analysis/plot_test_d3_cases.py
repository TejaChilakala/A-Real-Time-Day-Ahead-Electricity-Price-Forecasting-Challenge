"""Figures: selected test days and weeks, realised price vs. D-3 point forecasts (reporting only, no model choice).

Same data as plot_test_d3_point.py (test 01.09.-30.11.2026). Selection by RMSE per day / per week
(mean of daily RMSEs), "both" = mean of LEAR (SQRA median) and point MLP:
  days:  best and worst day (both), largest advantage of the MLP and of LEAR (difference of daily RMSE)
  weeks (Mon-Sun, complete in the test period): best and worst week (both), largest MLP-LEAR difference
Output: reports/test_d3_plot/days.png/.svg, weeks.png/.svg, cases.csv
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
START, END = "2026-09-01", "2026-11-30"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
ACT, LEAR, NN = "Tatsächlicher Preis", "LEAR (SQRA-Median)", "Punkt-NN"
COL = {ACT: INK, LEAR: "#257de0", NN: "#f47230"}
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _read(f: str) -> pd.DataFrame:
    d = pd.read_csv(REPO / f, parse_dates=["delivery_date"])
    return d[(d.delivery_date >= START) & (d.delivery_date <= END)].set_index(["delivery_date", "mtu"]).sort_index()


def _style(ax):
    ax.grid(color=GRID, lw=0.8)
    ax.axhline(0, color=INK2, lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_axisbelow(True)
    ax.set_ylabel("€/MWh")


def main() -> None:
    sqra = _read("results/cutoff_backtest/D-3/sqra.csv")
    nn = _read("results/nn_backtest/D-3/point/final/mlp_point.csv")
    idx = sqra.index.intersection(nn.index)
    df = pd.DataFrame({ACT: sqra.loc[idx, "y_true"], LEAR: sqra.loc[idx, "q0.500"], NN: nn.loc[idx, "y_pred"]})
    rm = pd.DataFrame({k: np.sqrt(((df[ACT] - df[k]) ** 2).groupby(level=0).mean()) for k in (LEAR, NN)})
    rm["both"] = rm.mean(axis=1)
    rm["nn_minus_lear"] = rm[NN] - rm[LEAR]
    days = {"Bester Tag (beide Modelle)": rm["both"].idxmin(), "Schlechtester Tag (beide Modelle)": rm["both"].idxmax(),
            "NN am stärksten besser als LEAR": rm["nn_minus_lear"].idxmin(),
            "LEAR am stärksten besser als NN": rm["nn_minus_lear"].idxmax()}
    wk = rm.index.to_period("W-SUN")
    full = rm.groupby(wk).size() == 7
    wr = rm.groupby(wk).mean()[full]
    weeks = {"Beste Woche (beide Modelle)": wr["both"].idxmin(), "Schlechteste Woche (beide Modelle)": wr["both"].idxmax(),
             "NN am stärksten besser als LEAR": wr["nn_minus_lear"].idxmin(),
             "LEAR am stärksten besser als NN": wr["nn_minus_lear"].idxmax()}
    rows = [{"type": "day", "case": k, "start": v.date(), LEAR: rm.loc[v, LEAR], NN: rm.loc[v, NN],
             "mean_price": df.loc[v, ACT].mean()} for k, v in days.items()]
    rows += [{"type": "week", "case": k, "start": v.start_time.date(), LEAR: wr.loc[v, LEAR], NN: wr.loc[v, NN],
              "mean_price": df.loc[str(v.start_time.date()):str(v.end_time.date()), ACT].mean()} for k, v in weeks.items()]
    cases = pd.DataFrame(rows).round(2)
    cases.to_csv(OUT / "cases.csv", index=False)
    print(cases.to_string(index=False))
    print(f"RMSE per day over the test: LEAR {rm[LEAR].mean():.2f}, NN {rm[NN].mean():.2f}; complete weeks {full.sum()}")

    plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.labelcolor": INK2})
    t_of = lambda d: d.index.get_level_values(0) + pd.to_timedelta((d.index.get_level_values(1) - 1) * 15, unit="min")  # noqa: E731

    # days: 2 x 2, x = hour of day
    fig, axes = plt.subplots(2, 2, figsize=(18, 11), sharey=False)
    fig.suptitle("D-3 Testzeitraum: ausgewählte Tage (Viertelstunden, Berliner Zeit)", x=0.01, ha="left",
                 fontsize=13, color=INK)
    for ax, (name, d) in zip(axes.flat, days.items()):
        x = df.loc[d]
        h = (x.index - 1) / 4
        for k, c in COL.items():
            ax.plot(h, x[k], color=c, lw=1.2, marker="o", ms=3.2, mew=0, label=k)  # one marker per 15 min
        ax.set_title(f"{name}: {WD[d.weekday()]} {d:%d.%m.%Y}\nRMSE LEAR {rm.loc[d, LEAR]:.1f} · NN {rm.loc[d, NN]:.1f} €/MWh",
                     loc="left", color=INK, fontsize=10.5)
        ax.set_xticks(range(0, 25, 3))
        ax.set_xlim(0, 24)
        ax.set_xlabel("Stunde", color=INK2)
        _style(ax)
    axes.flat[0].legend(loc="best", frameon=False, markerscale=2)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"days.{ext}", dpi=200)

    # weeks: 4 x 1
    fig, axes = plt.subplots(4, 1, figsize=(26, 18))
    fig.suptitle("D-3 Testzeitraum: ausgewählte Wochen (Mo–So, Viertelstunden)", x=0.01, ha="left", fontsize=13, color=INK)
    for ax, (name, w) in zip(axes, weeks.items()):
        x = df.loc[str(w.start_time.date()):str(w.end_time.date())]
        t = t_of(x)
        for k, c in COL.items():
            ax.plot(t, x[k], color=c, lw=0.7, marker="o", ms=1.8, mew=0, label=k)  # one marker per 15 min
        ax.set_title(f"{name}: {w.start_time:%d.%m.}–{w.end_time:%d.%m.%Y}   RMSE pro Tag LEAR {wr.loc[w, LEAR]:.1f} · "
                     f"NN {wr.loc[w, NN]:.1f} €/MWh", loc="left", color=INK, fontsize=10.5)
        ax.xaxis.set_major_locator(mdates.DayLocator())
        ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=range(0, 24, 3)))
        ax.grid(which="minor", color=GRID, lw=0.4)
        ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{WD[mdates.num2date(v).weekday()]} {mdates.num2date(v):%d.%m.}"))
        _style(ax)
    axes[0].legend(loc="upper left", frameon=False, ncol=3, markerscale=3)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"weeks.{ext}", dpi=200)


if __name__ == "__main__":
    main()
