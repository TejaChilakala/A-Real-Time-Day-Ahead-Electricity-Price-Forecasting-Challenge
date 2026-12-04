"""Figure: realised SDAC price vs. D-3 point forecasts (LEAR = SQRA median, point MLP) on the test days.

Test period 01.09.-30.11.2026 (n = 91), same inputs as scripts/analysis/test_d3.py:
  results/cutoff_backtest/D-3/sqra.csv (q0.500 = LEAR point forecast, as Eiser), y_true
  results/nn_backtest/D-3/point/final/mlp_point.csv (y_pred)
Panel 1: daily means; panels 2-4: 15-minute values per month.
Output: reports/test_d3_plot/point_forecasts.png/.svg and daily_means.csv
Option --v2 (04.12.2026): LEAR v2 + gas (results/cutoff_backtest/D-3/v2/sqra.csv) and the submitted point
ensemble (mean of point MLP and SQRA median) -> point_forecasts_v2.png/.svg, daily_means_v2.csv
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
SERIES = {"Tatsächlicher Preis": INK, "LEAR (SQRA-Median)": "#257de0", "Punkt-NN": "#f47230"}


def _read(f: str) -> pd.DataFrame:
    d = pd.read_csv(REPO / f, parse_dates=["delivery_date"])
    return d[(d.delivery_date >= START) & (d.delivery_date <= END)].set_index(["delivery_date", "mtu"]).sort_index()


def _rmse(a, b) -> float:
    return float(np.sqrt(((a - b) ** 2).groupby(level=0).mean()).mean())


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    v2 = "--v2" in __import__("sys").argv
    sfx = "_v2" if v2 else ""
    sqra = _read(f"results/cutoff_backtest/D-3/{'v2/' if v2 else ''}sqra.csv")
    nn = _read("results/nn_backtest/D-3/point/final/mlp_point.csv")
    idx = sqra.index.intersection(nn.index)
    df = pd.DataFrame({"Tatsächlicher Preis": sqra.loc[idx, "y_true"],
                       "LEAR (SQRA-Median)": sqra.loc[idx, "q0.500"],
                       "Punkt-NN": nn.loc[idx, "y_pred"]})
    if v2:
        df["Ensemble (Einreichung)"] = (df["LEAR (SQRA-Median)"] + df["Punkt-NN"]) / 2
        SERIES["Ensemble (Einreichung)"] = "#00b894"
    # time axis: delivery day + (mtu-1) quarter hours (canonical local MTU, DST days approximated)
    t = df.index.get_level_values(0) + pd.to_timedelta((df.index.get_level_values(1) - 1) * 15, unit="min")
    daily = df.groupby(level=0).mean()
    daily.round(2).to_csv(OUT / f"daily_means{sfx}.csv")
    y = df["Tatsächlicher Preis"]
    rm = {k: _rmse(y, df[k]) for k in list(SERIES)[1:]}

    plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK2,
                         "xtick.color": INK2, "ytick.color": INK2})
    fig, axes = plt.subplots(4, 1, figsize=(15, 15), gridspec_kw={"height_ratios": [1.3, 1, 1, 1]})
    fig.suptitle(f"D-3: Tatsächlicher Preis vs. Punktprognosen, Testzeitraum 01.09.–30.11.2026 "
                 f"(n = {len(daily)} Tage)", x=0.01, ha="left", fontsize=13, color=INK)
    fig.text(0.01, 0.955, "RMSE pro Tag: " + ", ".join(f"{k} {v:.2f}" for k, v in rm.items()) + " €/MWh"
             + (" (LEAR v2 + Gas)" if v2 else ""), ha="left", color=INK2)

    ax = axes[0]
    for k, c in SERIES.items():
        ax.plot(daily.index, daily[k], color=c, lw=2.4 if k == "Tatsächlicher Preis" else 2, label=k)
    ax.set_title("Tagesmittel", loc="left", color=INK)
    ax.legend(loc="upper left", frameon=False, ncol=4)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))

    tt = pd.Series(t, index=df.index)
    for ax, (m, name) in zip(axes[1:], [(9, "September"), (10, "Oktober"), (11, "November")]):
        sel = df.index.get_level_values(0).month == m
        for k, c in SERIES.items():
            ax.plot(tt[sel], df.loc[sel, k], color=c, lw=1.1 if k == "Tatsächlicher Preis" else 0.9,
                    alpha=1 if k == "Tatsächlicher Preis" else 0.9)
        ax.set_title(f"{name}, Viertelstunden", loc="left", color=INK)
        ax.xaxis.set_major_locator(mdates.DayLocator(interval=2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))

    for ax in axes:
        ax.set_ylabel("€/MWh")
        ax.grid(color=GRID, lw=0.8)
        ax.axhline(0, color=INK2, lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_axisbelow(True)
    fig.tight_layout(rect=(0, 0, 0.97, 0.95))
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"point_forecasts{sfx}.{ext}", dpi=150)
    print(rm, len(daily))


if __name__ == "__main__":
    main()
