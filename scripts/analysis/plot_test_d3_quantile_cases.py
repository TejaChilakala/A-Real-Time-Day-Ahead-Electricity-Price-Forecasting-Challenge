"""Figures: quantile MLP start vs. V3 (trend lags) on selected test days and weeks (reporting only).

Data: results/nn_backtest/D-3/explore_test/{start,V3_trend}/mlp.csv (Mac run 04.12.2026), test 01.09.-30.11.2026.
Selection by pinball per day / per complete Mon-Sun week:
  best and worst day/week for V3, largest improvement and largest deterioration of V3 vs. start.
Shown: realised price, median and 50 % / 95 % intervals of both models.
Output: reports/test_d3_plot/quantile_days.png/.svg, quantile_weeks.png/.svg, quantile_cases.csv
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
MODELS = {"Quantil-NN Start": ("explore_test/start", "#257de0"), "Quantil-NN V3 (Trend)": ("explore_test/V3_trend", "#f47230")}
Q = ["q0.025", "q0.250", "q0.500", "q0.750", "q0.975"]
TAU = [0.025, 0.25, 0.5, 0.75, 0.975]
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _read(tag: str) -> pd.DataFrame:
    return pd.read_csv(REPO / "results" / "nn_backtest" / "D-3" / tag / "mlp.csv",
                       parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def _pinball(d: pd.DataFrame) -> pd.Series:
    y = d["y_true"].to_numpy()
    p = np.mean([np.maximum(t * (y - d[c]), (t - 1) * (y - d[c])) for c, t in zip(Q, TAU)], axis=0)
    return pd.Series(p, index=d.index).groupby(level=0).mean()


def _style(ax):
    ax.grid(color=GRID, lw=0.8)
    ax.axhline(0, color=INK2, lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_axisbelow(True)
    ax.set_ylabel("€/MWh")


def _draw(ax, x_of, data: dict, y: pd.Series, ms: float, lw: float):
    for name, (d, c) in data.items():
        x = x_of(d)
        ax.fill_between(x, d["q0.025"], d["q0.975"], color=c, alpha=0.10, lw=0, step=None)
        ax.fill_between(x, d["q0.250"], d["q0.750"], color=c, alpha=0.22, lw=0)
        ax.plot(x, d["q0.500"], color=c, lw=lw, marker="o", ms=ms, mew=0, label=f"{name}: Median, 50 %/95 %")
    ax.plot(x_of(y), y, color=INK, lw=lw, marker="o", ms=ms, mew=0, label="Tatsächlicher Preis")


def main() -> None:
    runs = {k: _read(t) for k, (t, _) in MODELS.items()}
    k0, k1 = list(MODELS)
    pin = pd.DataFrame({k: _pinball(v) for k, v in runs.items()})
    pin["diff"] = pin[k1] - pin[k0]
    y = runs[k0]["y_true"]
    days = {"Bester Tag (V3)": pin[k1].idxmin(), "Schlechtester Tag (V3)": pin[k1].idxmax(),
            "V3 am stärksten besser": pin["diff"].idxmin(), "V3 am stärksten schlechter": pin["diff"].idxmax()}
    wk = pin.index.to_period("W-SUN")
    full = pin.groupby(wk).size() == 7
    wp = pin.groupby(wk).mean()[full]
    weeks = {"Beste Woche (V3)": wp[k1].idxmin(), "Schlechteste Woche (V3)": wp[k1].idxmax(),
             "V3 am stärksten besser": wp["diff"].idxmin(), "V3 am stärksten schlechter": wp["diff"].idxmax()}
    rows = [{"type": "day", "case": c, "start": d.date(), "pinball_start": pin.loc[d, k0], "pinball_v3": pin.loc[d, k1]}
            for c, d in days.items()]
    rows += [{"type": "week", "case": c, "start": w.start_time.date(), "pinball_start": wp.loc[w, k0],
              "pinball_v3": wp.loc[w, k1]} for c, w in weeks.items()]
    cases = pd.DataFrame(rows).round(2)
    cases.to_csv(OUT / "quantile_cases.csv", index=False)
    print(cases.to_string(index=False))
    print(f"pinball per day over the test: start {pin[k0].mean():.3f}, V3 {pin[k1].mean():.3f}; complete weeks {full.sum()}")

    plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.labelcolor": INK2})
    hour = lambda d: (d.index.get_level_values(-1) - 1) / 4  # noqa: E731
    fig, axes = plt.subplots(2, 2, figsize=(18, 11))
    fig.suptitle("D-3 Testzeitraum (explorativ): Quantil-NN Start vs. V3 Trend-Lags, ausgewählte Tage", x=0.01,
                 ha="left", fontsize=13, color=INK)
    for ax, (name, d) in zip(axes.flat, days.items()):
        data = {k: (runs[k].loc[d], MODELS[k][1]) for k in MODELS}
        _draw(ax, hour, data, y.loc[d], ms=3.0, lw=1.2)
        ax.set_title(f"{name}: {WD[d.weekday()]} {d:%d.%m.%Y}\nPinball Start {pin.loc[d, k0]:.1f} · V3 {pin.loc[d, k1]:.1f}",
                     loc="left", color=INK, fontsize=10.5)
        ax.set_xticks(range(0, 25, 3))
        ax.set_xlim(0, 24)
        ax.set_xlabel("Stunde", color=INK2)
        _style(ax)
    axes.flat[0].legend(frameon=False, fontsize=9, markerscale=2, loc="best")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"quantile_days.{ext}", dpi=200)

    t_of = lambda d: d.index.get_level_values(0) + pd.to_timedelta((d.index.get_level_values(1) - 1) * 15, unit="min")  # noqa: E731
    fig, axes = plt.subplots(4, 1, figsize=(26, 18))
    fig.suptitle("D-3 Testzeitraum (explorativ): Quantil-NN Start vs. V3 Trend-Lags, ausgewählte Wochen (Mo–So)",
                 x=0.01, ha="left", fontsize=13, color=INK)
    for ax, (name, w) in zip(axes, weeks.items()):
        sl = slice(str(w.start_time.date()), str(w.end_time.date()))
        data = {k: (runs[k].loc[sl], MODELS[k][1]) for k in MODELS}
        _draw(ax, t_of, data, y.loc[sl], ms=1.8, lw=0.7)
        ax.set_title(f"{name}: {w.start_time:%d.%m.}–{w.end_time:%d.%m.%Y}   Pinball pro Tag Start {wp.loc[w, k0]:.1f} · "
                     f"V3 {wp.loc[w, k1]:.1f}", loc="left", color=INK, fontsize=10.5)
        ax.xaxis.set_major_locator(mdates.DayLocator())
        ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=range(0, 24, 3)))
        ax.grid(which="minor", color=GRID, lw=0.4)
        ax.xaxis.set_major_formatter(plt.FuncFormatter(
            lambda v, _: f"{WD[mdates.num2date(v).weekday()]} {mdates.num2date(v):%d.%m.}"))
        _style(ax)
    axes[0].legend(loc="upper left", frameon=False, ncol=3, markerscale=3)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"quantile_weeks.{ext}", dpi=200)


if __name__ == "__main__":
    main()
