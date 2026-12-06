"""D-2 live NNs in October and November 2026 at 15-minute resolution, plus best/worst days and weeks. Descriptive.

Models: live configurations of the D-2 point NN (live_config in reports/nn_tuning/D-2_point.json) and quantile NN
(live_config in reports/nn_tuning/D-2.json), backtested on the current feature cache as the round-4 bases:
  point     results/nn_backtest/D-2/point/round4/base/autumn/mlp_point.csv
  quantile  results/nn_backtest/D-2/round4/base/autumn/mlp.csv
Caveat: October and November were used for D-2 tuning (rounds 2-4), so all numbers are in-sample.

Time axis: canonical MTU 1-96 per delivery day (the DST day 25.10. is stored on the canonical grid).
Best/worst days ranked by point RMSE per day and by quantile pinball per day; weeks = Monday-Sunday weeks
lying fully in 01.10.-30.11.2026, ranked by the mean of the daily RMSE / pinball.

Output: reports/d2_oct_nov/{month_2026-10,month_2026-11,days_point,days_quantile,weeks}.png/.svg, summary.json
Usage (repository root): python scripts/analysis/plot_d2_oct_nov.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from plot_d2_variants import plt  # noqa: E402

NB = REPO / "results" / "nn_backtest" / "D-2"
POINT = NB / "point/round4/base/autumn/mlp_point.csv"
QUANT = NB / "round4/base/autumn/mlp.csv"
OUT = REPO / "reports" / "d2_oct_nov"
QCOLS = ["q0.025", "q0.250", "q0.500", "q0.750", "q0.975"]
TAUS = [0.025, 0.25, 0.5, 0.75, 0.975]
C_Y, C_P, C_Q = "#222222", "#00b894", "#257de0"
START, END = pd.Timestamp("2026-10-01"), pd.Timestamp("2026-11-30")
DOW = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def load() -> pd.DataFrame:
    p = pd.read_csv(POINT, parse_dates=["delivery_date"])
    q = pd.read_csv(QUANT, parse_dates=["delivery_date"])
    d = q.merge(p[["delivery_date", "mtu", "y_pred"]], on=["delivery_date", "mtu"], how="inner")
    d = d[(d.delivery_date >= START) & (d.delivery_date <= END)].sort_values(["delivery_date", "mtu"])
    d["t"] = d.delivery_date + pd.to_timedelta((d.mtu - 1) * 15, unit="min")
    y = d.y_true.to_numpy()
    d["pin"] = np.mean([np.maximum(t * (y - d[c]), (t - 1) * (y - d[c])) for c, t in zip(QCOLS, TAUS)], axis=0)
    return d.reset_index(drop=True)


def daily(d: pd.DataFrame) -> pd.DataFrame:
    g = d.groupby("delivery_date")
    out = pd.DataFrame({
        "rmse": g.apply(lambda x: float(np.sqrt(np.mean((x.y_true - x.y_pred) ** 2)))),
        "bias": g.apply(lambda x: float(np.mean(x.y_true - x.y_pred))),
        "pinball": g.pin.mean(),
        "cov50": g.apply(lambda x: float(((x.y_true >= x["q0.250"]) & (x.y_true <= x["q0.750"])).mean())),
        "cov95": g.apply(lambda x: float(((x.y_true >= x["q0.025"]) & (x.y_true <= x["q0.975"])).mean())),
        "mean_true": g.y_true.mean(), "max_true": g.y_true.max(), "max_pred": g.y_pred.max(),
    })
    return out


def draw(ax, x: pd.DataFrame, legend: bool = False) -> None:
    ax.fill_between(x.t, x["q0.025"], x["q0.975"], color=C_Q, alpha=0.15, lw=0, label="Quantil-NN 95 %")
    ax.fill_between(x.t, x["q0.250"], x["q0.750"], color=C_Q, alpha=0.35, lw=0, label="Quantil-NN 50 %")
    ax.plot(x.t, x["q0.500"], color=C_Q, lw=0.7, ls="--", label="Quantil-NN Median")
    ax.plot(x.t, x.y_pred, color=C_P, lw=1.0, label="Punkt-NN")
    ax.plot(x.t, x.y_true, color=C_Y, lw=0.9, label="Ist (SDAC 15 min)")
    ax.set_ylabel("€/MWh", fontsize=7)
    ax.tick_params(labelsize=7)
    ax.grid(alpha=0.3, lw=0.4)
    if legend:  # one legend per figure, above the panels (keeps panel widths equal)
        ax.figure.legend(*ax.get_legend_handles_labels(), fontsize=7.5, ncol=5, loc="upper right",
                         bbox_to_anchor=(0.99, 1.0), frameon=False)


def fig_month(d: pd.DataFrame, days: pd.DataFrame, month: str) -> None:
    m = d[d.delivery_date.dt.strftime("%Y-%m") == month]
    mondays = pd.date_range(m.delivery_date.min() - pd.Timedelta(days=m.delivery_date.min().dayofweek),
                            m.delivery_date.max(), freq="7D")
    fig, axes = plt.subplots(len(mondays), 1, figsize=(15, 2.3 * len(mondays)))
    for i, (ax, mo) in enumerate(zip(axes, mondays)):
        x = m[(m.delivery_date >= mo) & (m.delivery_date < mo + pd.Timedelta(days=7))]
        draw(ax, x, legend=i == 0)
        ax.set_xlim(mo, mo + pd.Timedelta(days=7))
        ax.set_xticks(pd.date_range(mo, periods=8, freq="D"))
        ax.set_xticklabels([f"{DOW[k.dayofweek]} {k:%d.%m.}" for k in pd.date_range(mo, periods=8, freq="D")])
        dd = days.loc[x.delivery_date.unique()]
        ax.set_title(f"Woche ab {mo:%d.%m.}: RMSE Punkt {dd.rmse.mean():.1f}, Pinball {dd.pinball.mean():.2f}, "
                     f"Überdeckung 95 % {dd.cov95.mean():.2f} (n = {len(dd)} Tage)", loc="left", fontsize=8)
    fig.suptitle(f"D-2 Live-NNs, {pd.Timestamp(month + '-01'):%B %Y}, 15-Minuten-Auflösung (Backtest, in-sample)",
                 fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    save(fig, f"month_{month}")


def fig_days(d: pd.DataFrame, days: pd.DataFrame, col: str, name: str, label: str, k: int = 3) -> dict:
    r = days[col].sort_values()
    pick = [("beste", t) for t in r.index[:k]] + [("schlechteste", t) for t in r.index[::-1][:k]]
    fig, axes = plt.subplots(2, k, figsize=(15, 6.5), sharey=False)
    for ax, (kind, t) in zip(axes.ravel(), pick):
        x = d[d.delivery_date == t]
        draw(ax, x, legend=ax is axes[0, 0])
        ax.set_xlim(t, t + pd.Timedelta(days=1))
        ax.set_xticks(pd.date_range(t, periods=7, freq="4h"))
        ax.set_xticklabels([f"{h:%H}" for h in pd.date_range(t, periods=7, freq="4h")])
        s = days.loc[t]
        ax.set_title(f"{kind}: {DOW[t.dayofweek]} {t:%d.%m.}  RMSE {s.rmse:.1f}, Pinball {s.pinball:.2f}, "
                     f"Überd. 95 % {s.cov95:.2f}", loc="left", fontsize=7.5)
    fig.suptitle(f"D-2 Live-NNs: beste und schlechteste Tage nach {label} (01.10.-30.11.2026)", fontsize=10,
                 x=0.01, ha="left")
    fig.tight_layout()
    save(fig, name)
    return {kind_t[0] + "_" + kind_t[1].strftime("%Y-%m-%d"): {c: round(float(v), 3) for c, v in days.loc[kind_t[1]].items()}
            for kind_t in pick}


def weeks(days: pd.DataFrame) -> pd.DataFrame:
    w = days.copy()
    w["monday"] = w.index - pd.to_timedelta(w.index.dayofweek, unit="D")
    g = w.groupby("monday")
    out = g[["rmse", "pinball", "cov50", "cov95", "bias", "mean_true"]].mean()
    out["n"] = g.size()
    return out[out.n == 7]


def fig_weeks(d: pd.DataFrame, days: pd.DataFrame, wk: pd.DataFrame) -> dict:
    sel = {"beste Woche Punkt (RMSE)": wk.rmse.idxmin(), "schlechteste Woche Punkt (RMSE)": wk.rmse.idxmax(),
           "beste Woche Quantil (Pinball)": wk.pinball.idxmin(),
           "schlechteste Woche Quantil (Pinball)": wk.pinball.idxmax()}
    if sel["beste Woche Punkt (RMSE)"] == sel["beste Woche Quantil (Pinball)"] and \
            sel["schlechteste Woche Punkt (RMSE)"] == sel["schlechteste Woche Quantil (Pinball)"]:
        sel = {"beste Woche (Punkt und Quantil)": sel["beste Woche Punkt (RMSE)"],
               "schlechteste Woche (Punkt und Quantil)": sel["schlechteste Woche Punkt (RMSE)"]}
    fig, axes = plt.subplots(len(sel), 1, figsize=(15, 2.6 * len(sel)))
    for i, (ax, (lab, mo)) in enumerate(zip(axes, sel.items())):
        x = d[(d.delivery_date >= mo) & (d.delivery_date < mo + pd.Timedelta(days=7))]
        draw(ax, x, legend=i == 0)
        ax.set_xlim(mo, mo + pd.Timedelta(days=7))
        ax.set_xticks(pd.date_range(mo, periods=8, freq="D"))
        ax.set_xticklabels([f"{DOW[k.dayofweek]} {k:%d.%m.}" for k in pd.date_range(mo, periods=8, freq="D")])
        s = wk.loc[mo]
        ax.set_title(f"{lab}: ab {mo:%d.%m.}  RMSE {s.rmse:.1f}, Pinball {s.pinball:.2f}, "
                     f"Überdeckung 50/95 % {s.cov50:.2f}/{s.cov95:.2f}, Bias {s.bias:+.1f}", loc="left", fontsize=8)
    fig.suptitle("D-2 Live-NNs: beste und schlechteste Woche (Mo-So, vollständig im Okt./Nov. 2026)", fontsize=10,
                 x=0.01, ha="left")
    fig.tight_layout()
    save(fig, "weeks")
    return {lab: mo.strftime("%Y-%m-%d") for lab, mo in sel.items()}


def save(fig, name: str) -> None:
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=170, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    d = load()
    days = daily(d)
    wk = weeks(days)
    res = {"runs": [str(POINT.relative_to(REPO)), str(QUANT.relative_to(REPO))]}
    for month in ("2026-10", "2026-11"):
        dm = days[days.index.strftime("%Y-%m") == month]
        dd = d[d.delivery_date.dt.strftime("%Y-%m") == month]
        res[month] = {"n_days": len(dm), "rmse_daily_mean": round(dm.rmse.mean(), 2),
                      "pinball_daily_mean": round(dm.pinball.mean(), 3), "bias": round(dm.bias.mean(), 2),
                      "cov50": round(float(((dd.y_true >= dd["q0.250"]) & (dd.y_true <= dd["q0.750"])).mean()), 3),
                      "cov95": round(float(((dd.y_true >= dd["q0.025"]) & (dd.y_true <= dd["q0.975"])).mean()), 3)}
        fig_month(d, days, month)
    res["days_point"] = fig_days(d, days, "rmse", "days_point", "RMSE Punkt-NN")
    res["days_quantile"] = fig_days(d, days, "pinball", "days_quantile", "Pinball Quantil-NN")
    res["weeks_selected"] = fig_weeks(d, days, wk)
    res["weeks"] = {k.strftime("%Y-%m-%d"): {c: round(float(v), 3) for c, v in r.items()} for k, r in wk.iterrows()}
    res["corr_daily_rmse_pinball"] = round(float(days.rmse.corr(days.pinball)), 3)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in res.items() if k not in ("weeks",)}, indent=1, ensure_ascii=False))
    print(wk.round(2).to_string())


if __name__ == "__main__":
    main()
