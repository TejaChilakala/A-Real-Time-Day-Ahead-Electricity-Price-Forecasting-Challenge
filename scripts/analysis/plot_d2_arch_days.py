"""D-2 point architecture experiment (nn_d2_arch.py, autumn 01.09.-30.11.2026, n = 91): descriptive figures.

1. mtu.{png,svg}:   RMSE and bias (actual - forecast) per quarter-hour of the day, over all autumn days.
4. diagnostics.json: paired daily RMSE difference BiLSTM - slot MLP, by difficulty tercile and weekday, profile
   roughness (mean |change per 15 min|), seed spread, error correlation, descriptive mean of slot MLP and BiLSTM.
2. weeks.{png,svg}: actual price and the three forecasts for the best and the worst full week (Mon-Sun).
3. days.{png,svg}:  the same for the best and the worst day.
Best/worst are ranked by the live model (slot MLP, mean of daily RMSE), so the reference is the model in use.
Descriptive only; autumn is in-sample (seen in earlier D-2 decisions).
Output: reports/nn_tuning/d2_arch/. Usage (repository root): python scripts/analysis/plot_d2_arch_days.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
import json  # noqa: E402

import nn_d2_arch as arch  # noqa: E402

OUT = REPO / "reports" / "nn_tuning" / "d2_arch"
MODELS = {"base": ("Slot-MLP (live)", "#257de0"), "DM": ("Tages-MLP", "#f47230"), "BL": ("BiLSTM", "#00b894")}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def load() -> pd.DataFrame:
    """One frame: y_true and one forecast column per model, index (delivery_date, mtu), autumn only."""
    d = {v: arch._data(v, ["autumn"]) for v in MODELS}
    out = d["base"][["y_true"]].copy()
    for v, x in d.items():
        out[v] = x["y_pred"].reindex(out.index)
    out = out.dropna()
    days = pd.DatetimeIndex(out.index.get_level_values(0))
    out["time"] = days + pd.to_timedelta((out.index.get_level_values(1).to_numpy() - 1) * 15, unit="min")
    return out


def daily_rmse(f: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({v: ((f["y_true"] - f[v]) ** 2).groupby(level=0).mean() ** 0.5 for v in MODELS})


def _style(ax):
    ax.grid(False)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8, length=0)


def _legend(fig, extra_actual=True):
    from matplotlib.lines import Line2D
    h = ([Line2D([], [], color=INK, lw=2.4, label="Ist (SDAC)")] if extra_actual else []) + \
        [Line2D([], [], color=c, lw=2, label=n) for n, c in MODELS.values()]
    fig.legend(handles=h, loc="upper left", ncol=len(h), frameon=False, fontsize=8, bbox_to_anchor=(0.005, 0.955))


def plot_mtu(f: pd.DataFrame) -> pd.DataFrame:
    mtu = f.index.get_level_values(1)
    rows = {}
    for v in MODELS:
        e = f["y_true"] - f[v]
        rows[(v, "rmse")] = (e ** 2).groupby(mtu).mean() ** 0.5
        rows[(v, "bias")] = e.groupby(mtu).mean()
    t = pd.DataFrame(rows)
    hours = (t.index.to_numpy() - 1) / 4
    fig, axes = plt.subplots(2, 1, figsize=(9.5, 5.6), sharex=True, gridspec_kw={"height_ratios": [3, 2]})
    for v, (name, col) in MODELS.items():
        axes[0].plot(hours, t[(v, "rmse")], color=col, lw=2, label=name)
        axes[1].plot(hours, t[(v, "bias")], color=col, lw=2)
    axes[1].axhline(0, color=INK2, lw=0.8)
    axes[0].set_ylabel("RMSE (€/MWh)", fontsize=9, color=INK2)
    axes[1].set_ylabel("Bias Ist − Prognose\n(€/MWh)", fontsize=9, color=INK2)
    axes[1].set_xlabel("Uhrzeit (Lieferzeit, Viertelstunde)", fontsize=9, color=INK2)
    axes[1].set_xticks(range(0, 25, 3))
    axes[1].set_xlim(0, 24)
    for ax in axes:
        _style(ax)
    _legend(fig, extra_actual=False)
    fig.suptitle("D-2 Punkt, Herbst (n = 91 Tage): Fehler je Viertelstunde", fontsize=11, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"mtu.{ext}", dpi=200 if ext == "png" else None)
    plt.close(fig)
    return t


def _panel(ax, f: pd.DataFrame, title: str, r: pd.Series):
    ax.plot(f["time"], f["y_true"], color=INK, lw=2.4, zorder=5)
    for v, (_, col) in MODELS.items():
        ax.plot(f["time"], f[v], color=col, lw=1.6, zorder=4)
    scores = " · ".join(f"{MODELS[v][0].split(' (')[0]} {r[v]:.1f}" for v in MODELS)
    ax.set_title(f"{title}   RMSE/Tag: {scores}", fontsize=9, color=INK, loc="left")
    ax.set_ylabel("€/MWh", fontsize=9, color=INK2)
    _style(ax)


def plot_periods(f: pd.DataFrame, dr: pd.DataFrame) -> dict:
    days = pd.DatetimeIndex(dr.index)
    week = days - pd.to_timedelta(days.dayofweek, unit="D")
    wk = dr.groupby(week).agg(["mean", "size"])
    full = wk[wk[("base", "size")] == 7]
    wmean = full.xs("mean", axis=1, level=1)
    picks = {"weeks": {"Beste Woche": wmean["base"].idxmin(), "Schlechteste Woche": wmean["base"].idxmax()},
             "days": {"Bester Tag": dr["base"].idxmin(), "Schlechtester Tag": dr["base"].idxmax()}}
    fdays = pd.DatetimeIndex(f.index.get_level_values(0))
    info = {}
    for kind, sel in picks.items():
        fig, axes = plt.subplots(2, 1, figsize=(11 if kind == "weeks" else 9.5, 6.2))
        for ax, (label, start) in zip(axes, sel.items()):
            start = pd.Timestamp(start)
            end = start + pd.Timedelta(days=6 if kind == "weeks" else 0)
            sub = f[(fdays >= start) & (fdays <= end)]
            r = dr.loc[start:end].mean()
            span = f"{start:%d.%m.}–{end:%d.%m.%Y}" if kind == "weeks" else f"{WD[start.weekday()]} {start:%d.%m.%Y}"
            _panel(ax, sub, f"{label} {span}", r)
            if kind == "weeks":
                ax.xaxis.set_major_locator(mdates.DayLocator())
                ax.xaxis.set_major_formatter(plt.FuncFormatter(
                    lambda x, _: (lambda d: f"{WD[d.weekday()]} {d:%d.%m.}")(mdates.num2date(x))))
            else:
                ax.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 3)))
                ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
            info[label] = {"start": str(start.date()), "end": str(end.date()), **{v: round(float(r[v]), 2) for v in MODELS}}
        _legend(fig)
        what = "Wochen" if kind == "weeks" else "Tage"
        fig.suptitle(f"D-2 Punkt, Herbst: beste und schlechteste {what} (Rang nach Slot-MLP live)", fontsize=11,
                     color=INK, x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.9))
        for ext in ("png", "svg"):
            fig.savefig(OUT / f"{kind}.{ext}", dpi=200 if ext == "png" else None)
        plt.close(fig)
    return info


def diagnostics(f: pd.DataFrame, dr: pd.DataFrame) -> dict:
    dr = dr.copy()
    dr.index = pd.DatetimeIndex(dr.index)
    d = dr["BL"] - dr["base"]
    terc = pd.qcut(dr["base"], 3, labels=["easy", "medium", "hard"])
    seeds = {v: float(pd.read_csv(arch.run_dir(v, "autumn") / "mlp_seeds.csv.gz")
                      .groupby(["delivery_date", "mtu"])["y_pred"].std().mean()) for v in MODELS}
    e = {v: (f["y_true"] - f[v]).to_numpy() for v in MODELS}
    avg = (f["base"] + f["BL"]) / 2
    r_avg = ((f["y_true"] - avg) ** 2).groupby(level=0).mean() ** 0.5
    out = {"n_days": int(len(dr)),
           "paired_BL_minus_base": {"mean": d.mean(), "median": d.median(), "BL_better_days": int((d < 0).sum())},
           "rmse_by_tercile_of_base": dr.groupby(terc, observed=True).mean().to_dict(),
           "BL_better_share_by_tercile": (d < 0).groupby(terc, observed=True).mean().to_dict(),
           "rmse_by_weekday_0_mon": dr.groupby(dr.index.dayofweek).mean().to_dict(),
           "mean_abs_change_15min": {v: float(f[v].groupby(level=0).diff().abs().mean()) for v in ["y_true", *MODELS]},
           "seed_sd_mean": seeds,
           "corr_errors": {"base_BL": float(np.corrcoef(e["base"], e["BL"])[0, 1]),
                           "base_DM": float(np.corrcoef(e["base"], e["DM"])[0, 1])},
           "corr_daily_rmse_base_BL": float(dr["base"].corr(dr["BL"])),
           "mean_base_BL_rmse_daily": float(r_avg.mean()), "base_rmse_daily": float(dr["base"].mean())}
    return json.loads(json.dumps(out, default=lambda x: round(float(x), 3)), parse_float=lambda x: round(float(x), 3))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    f = load()
    dr = daily_rmse(f)
    t = plot_mtu(f)
    t.round(2).to_csv(OUT / "mtu.csv")
    info = plot_periods(f, dr)
    for k, v in info.items():
        print(k, v)
    hours = {"Nacht 0-6": (1, 24), "Morgen 6-10": (25, 40), "Mittag 10-16": (41, 64), "Abend 16-21": (65, 84),
             "spät 21-24": (85, 96)}
    for name, (a, b) in hours.items():
        sl = t.loc[a:b]
        print(name, {v: round(float(np.sqrt((sl[(v, "rmse")] ** 2).mean())), 1) for v in MODELS})
    diag = diagnostics(f, dr)
    (OUT / "diagnostics.json").write_text(json.dumps(diag, indent=1, default=str))
    print(json.dumps(diag)[:1500])
    print("wrote", OUT.relative_to(REPO))


if __name__ == "__main__":
    main()
