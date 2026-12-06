"""D-2 live NNs (point and quantile): forecasts vs actual prices and their weaknesses. Descriptive only.

Models (live configurations, reports/nn_tuning/D-2_point.json / D-2.json live_config):
  point     results/nn_backtest/D-2/point/gas/G1   (P4 + gas = live)       autumn 01.09.-30.11.2026
            results/nn_backtest/D-2/point/summer/P4 (live without gas)     summer 05.06.-31.08.2026 (proxy)
  quantile  results/nn_backtest/D-2/round2/Q3       (= live)               autumn
            results/nn_backtest/D-2/summer/Q3       (= live)               summer
Caveat: autumn was used for tuning (round 2: 01.09.-31.10., check November), so the autumn numbers are in-sample;
summer was not used for any D-2 choice in round 2/3, but round 1 tuned on it.

Unit of analysis: days. Hourly statistics only on days with 96 slots (DST day 25.10. excluded there).
Output: reports/d2_live_nn/summary.json, overview.png, worst_days.png, weaknesses.png, calibration.png

Usage (repository root): python scripts/analysis/plot_d2_live_nn.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from plot_d2_variants import INK2, plt  # noqa: E402
from nn_d2_variants import QCOLS, QUANTILES, _read  # noqa: E402
from d2_error_anatomy import day_frame  # noqa: E402

NB = REPO / "results" / "nn_backtest" / "D-2"
OUT = REPO / "reports" / "d2_live_nn"
RUNS = {"Herbst": (NB / "point/gas/G1/mlp_point.csv", NB / "round2/Q3/mlp.csv"),
        "Sommer": (NB / "point/summer/P4/mlp_point.csv", NB / "summer/Q3/mlp.csv")}
C_Y, C_P, C_Q = "#222222", "#00b894", "#257de0"


def load(period: str) -> pd.DataFrame:
    p, q = (_read(f) for f in RUNS[period])
    d = q.join(p[["y_pred"]], how="inner")
    d["e"] = d["y_true"] - d["y_pred"]
    return d


def pinball(d: pd.DataFrame) -> pd.Series:
    y = d["y_true"].to_numpy()
    return pd.Series(np.mean([np.maximum(t * (y - d[c]), (t - 1) * (y - d[c])) for c, t in zip(QCOLS, QUANTILES)],
                             axis=0), index=d.index)


def summarize(d: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    days = day_frame(d["y_true"], d["y_pred"])
    g = d.groupby(level=0)
    days["rmse"] = days["mse"] ** 0.5
    days["pinball"] = pinball(d).groupby(level=0).mean().to_numpy()
    days["cov50"] = g.apply(lambda x: ((x.y_true >= x["q0.250"]) & (x.y_true <= x["q0.750"])).mean()).to_numpy()
    days["cov95"] = g.apply(lambda x: ((x.y_true >= x["q0.025"]) & (x.y_true <= x["q0.975"])).mean()).to_numpy()
    days["width95"] = g.apply(lambda x: (x["q0.975"] - x["q0.025"]).mean()).to_numpy()
    days["max_y"], days["max_p"] = g["y_true"].max().to_numpy(), g["y_pred"].max().to_numpy()
    days["max_q975"] = g["q0.975"].max().to_numpy()
    days["dow"] = days.index.dayofweek

    tot = days[["c_level", "c_amp", "c_shape"]].sum()
    mz = stats.linregress(days["p_mean"], days["y_mean"])
    mzp = stats.linregress(days["max_p"], days["max_y"])
    full = g.size() == 96
    h = d[full.reindex(d.index.get_level_values(0)).to_numpy()].copy()
    h["hour"] = (h.index.get_level_values(1) - 1) // 4
    hh = h.groupby("hour")
    hourly = pd.DataFrame({
        "rmse": hh["e"].apply(lambda e: (e ** 2).mean() ** 0.5), "bias": hh["e"].mean(),
        "pinball": pinball(h).groupby(h["hour"]).mean(),
        "cov95": hh.apply(lambda x: ((x.y_true >= x["q0.025"]) & (x.y_true <= x["q0.975"])).mean()),
        "below_q025": hh.apply(lambda x: (x.y_true < x["q0.025"]).mean()),
        "above_q975": hh.apply(lambda x: (x.y_true > x["q0.975"]).mean())})
    top = g["y_true"].transform(lambda s: s >= s.quantile(0.9)).astype(bool)
    bot = g["y_true"].transform(lambda s: s <= s.quantile(0.1)).astype(bool)
    dec = pd.qcut(d["y_true"], 10, labels=False)
    worst = days.nlargest(6, "rmse")
    res = {
        "n_days": len(days),
        "point": {
            "rmse_daily_mean": round(days["rmse"].mean(), 2), "bias": round(d["e"].mean(), 2),
            "mse_share_level_amp_shape": [round(float(x), 3) for x in tot / tot.sum()],
            "share_sse_worst_10pct_days": round(float(days["sse"].nlargest(max(1, len(days) // 10)).sum()
                                                      / days["sse"].sum()), 3),
            "share_sse_top10pct_slots": round(float(days["sse_peak"].sum() / days["sse"].sum()), 3),
            "amplitude_ratio_pred_over_true": round(float(days["amp_p"].mean() / days["amp_y"].mean()), 3),
            "daily_max_mean_true_pred": [round(days["max_y"].mean(), 1), round(days["max_p"].mean(), 1)],
            "mz_level_slope_p_slope_eq_1": [round(mz.slope, 3),
                                            float(f"{2 * stats.t.sf(abs((mz.slope - 1) / mz.stderr), len(days) - 2):.2g}")],
            "mz_daily_max_slope_p_slope_eq_1": [round(mzp.slope, 3),
                                                float(f"{2 * stats.t.sf(abs((mzp.slope - 1) / mzp.stderr), len(days) - 2):.2g}")],
            "bias_top10pct_slots": round(float(d["e"][top].mean()), 2),
            "bias_bottom10pct_slots": round(float(d["e"][bot].mean()), 2),
            "bias_by_price_decile": [round(float(x), 1) for x in d["e"].groupby(dec).mean()],
            "rmse_by_weekday_mon_sun": [round(float(x), 1) for x in days.groupby("dow")["rmse"].mean()],
            "worst_days": {str(k.date()): {"rmse": round(r.rmse, 1), "level_err": round(r.level_err, 1),
                                           "max_true": round(r.max_y, 1), "max_pred": round(r.max_p, 1)}
                           for k, r in worst.iterrows()}},
        "quantile": {
            "pinball_daily_mean": round(days["pinball"].mean(), 2),
            "coverage_50_95": [round(days["cov50"].mean(), 3), round(days["cov95"].mean(), 3)],
            "width95_mean": round(days["width95"].mean(), 1),
            "share_below_each_quantile": {c: round(float((d["y_true"] < d[c]).mean()), 3) for c in QCOLS},
            "cov95_top10pct_slots": round(float(((d.y_true >= d["q0.025"]) & (d.y_true <= d["q0.975"]))[top].mean()), 3),
            "above_q975_top10pct_slots": round(float((d.y_true > d["q0.975"])[top].mean()), 3),
            "days_true_max_above_max_q975": int((days["max_y"] > days["max_q975"]).sum()),
            "corr_width95_abs_level_err": round(float(np.corrcoef(days["width95"], days["level_err"].abs())[0, 1]), 3),
            "cov95_by_weekday_mon_sun": [round(float(x), 3) for x in days.groupby("dow")["cov95"].mean()]},
        "hourly": hourly.round(3).to_dict(orient="index")}
    return res, days


def fig_overview(per: dict) -> None:
    fig, axes = plt.subplots(len(per), 1, figsize=(11, 3.6 * len(per)))
    for ax, (name, (d, days)) in zip(np.atleast_1d(axes), per.items()):
        g = d.groupby(level=0)
        x = days.index
        ax.fill_between(x, g["q0.025"].mean(), g["q0.975"].mean(), color=C_Q, alpha=0.15, lw=0, label="Quantil-NN 95 % (Tagesmittel)")
        ax.fill_between(x, g["q0.250"].mean(), g["q0.750"].mean(), color=C_Q, alpha=0.3, lw=0, label="Quantil-NN 50 %")
        ax.plot(x, days["y_mean"], color=C_Y, lw=1.4, label="Ist (Tagesmittel)")
        ax.plot(x, days["p_mean"], color=C_P, lw=1.2, label="Punkt-NN (Tagesmittel)")
        ax.plot(x, days["max_y"], color=C_Y, lw=0.8, ls=":", label="Ist Tagesmax.")
        ax.plot(x, days["max_p"], color=C_P, lw=0.8, ls=":", label="Punkt-NN Tagesmax.")
        for k in days.nlargest(6, "rmse").index:
            ax.axvline(k, color="#d63031", lw=0.6, alpha=0.5)
        ax.set_title(f"{name}: Tagesmittel und Tagesmaximum, rote Linien = 6 schlechteste Tage (RMSE)", loc="left", fontsize=9)
        ax.set_ylabel("€/MWh")
    np.atleast_1d(axes)[0].legend(fontsize=7, ncol=3, loc="upper left")
    fig.tight_layout()
    save(fig, "overview")


def fig_worst(per: dict) -> None:
    sel = [(n, k) for n, (d, days) in per.items() for k in days.nlargest(3, "rmse").index]
    fig, axes = plt.subplots(2, 3, figsize=(12, 6.4), sharey=False)
    for ax, (n, k) in zip(axes.ravel(), sel):
        d, days = per[n]
        x = d.loc[k]
        t = (x.index - 1) / 4
        ax.fill_between(t, x["q0.025"], x["q0.975"], color=C_Q, alpha=0.15, lw=0)
        ax.fill_between(t, x["q0.250"], x["q0.750"], color=C_Q, alpha=0.3, lw=0)
        ax.plot(t, x["y_true"], color=C_Y, lw=1.3)
        ax.plot(t, x["y_pred"], color=C_P, lw=1.2)
        r = days.loc[k]
        ax.set_title(f"{n} {k:%a %d.%m.}: RMSE {r.rmse:.0f}, Niveau {r.level_err:+.0f}\n"
                     f"Max. Ist {r.max_y:.0f} / Punkt {r.max_p:.0f} / q97,5 {r.max_q975:.0f}", loc="left", fontsize=8)
        ax.set_xlim(0, 24)
        ax.set_xticks(range(0, 25, 6))
    axes[0, 0].set_ylabel("€/MWh")
    axes[1, 0].set_ylabel("€/MWh")
    fig.legend(handles=[plt.Line2D([], [], color=C_Y, label="Ist"), plt.Line2D([], [], color=C_P, label="Punkt-NN"),
                        plt.Rectangle((0, 0), 1, 1, color=C_Q, alpha=0.3, label="Quantil-NN 50 %"),
                        plt.Rectangle((0, 0), 1, 1, color=C_Q, alpha=0.15, label="Quantil-NN 95 %")],
               loc="lower center", ncol=4, fontsize=8, frameon=False)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "worst_days")


def fig_weak(per: dict, res: dict) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11, 8))
    cols = {"Herbst": C_P, "Sommer": "#f47230"}
    ax = axes[0, 0]
    for n in per:
        h = pd.DataFrame(res[n]["hourly"]).T
        ax.plot(h.index.astype(int), h["rmse"], color=cols[n], lw=1.4, label=f"{n} RMSE")
        ax.plot(h.index.astype(int), h["bias"], color=cols[n], lw=1, ls="--", label=f"{n} Bias (Ist − Prognose)")
    ax.axhline(0, color=INK2, lw=0.7)
    ax.set(title="(a) Punkt-NN: Fehler nach Stunde", xlabel="Stunde (Berlin)", ylabel="€/MWh")
    ax.legend(fontsize=7)
    ax = axes[0, 1]
    for n, (d, days) in per.items():
        ax.scatter(days["max_p"], days["max_y"], s=12, color=cols[n], alpha=0.75, lw=0,
                   label=f"{n}: MZ-Steigung {res[n]['point']['mz_daily_max_slope_p_slope_eq_1'][0]:.2f}")
    lim = [0, max(ax.get_xlim()[1], ax.get_ylim()[1])]
    ax.plot(lim, lim, color=INK2, lw=0.8)
    ax.set(title="(b) Punkt-NN: Tagesmaximum Ist gegen Prognose", xlabel="Prognose Tagesmax., €/MWh",
           ylabel="Ist Tagesmax., €/MWh", xlim=lim, ylim=lim)
    ax.legend(fontsize=7)
    ax = axes[1, 0]
    w = 0.4
    for i, n in enumerate(per):
        b = res[n]["point"]["bias_by_price_decile"]
        ax.bar(np.arange(10) + (i - 0.5) * w, b, w, color=cols[n], label=n)
    ax.axhline(0, color=INK2, lw=0.7)
    ax.set(title="(c) Punkt-NN: Bias nach Ist-Preis-Dezil", xlabel="Dezil des Ist-Preises (1 = billigste)",
           ylabel="Ist − Prognose, €/MWh", xticks=range(10), xticklabels=range(1, 11))
    ax.legend(fontsize=7)
    ax = axes[1, 1]
    for n in per:
        h = pd.DataFrame(res[n]["hourly"]).T
        ax.plot(h.index.astype(int), h["above_q975"], color=cols[n], lw=1.4, label=f"{n}: Ist > q97,5")
        ax.plot(h.index.astype(int), h["below_q025"], color=cols[n], lw=1, ls="--", label=f"{n}: Ist < q2,5")
    ax.axhline(0.025, color=INK2, lw=0.8, ls=":")
    ax.set(title="(d) Quantil-NN: Ist außerhalb des 95-%-Intervalls (Soll je 0,025)",
           xlabel="Stunde (Berlin)", ylabel="Anteil")
    ax.legend(fontsize=7)
    for a in axes.ravel():
        t = a.get_title()
        a.set_title("")
        a.set_title(t, loc="left", fontsize=9)
    fig.tight_layout()
    save(fig, "weaknesses")


def fig_calib(per: dict, res: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
    cols = {"Herbst": C_P, "Sommer": "#f47230"}
    ax = axes[0]
    for n in per:
        s = res[n]["quantile"]["share_below_each_quantile"]
        ax.plot(QUANTILES, list(s.values()), "o-", color=cols[n], label=n)
    ax.plot([0, 1], [0, 1], color=INK2, lw=0.8)
    ax.set(xlabel="nominales Quantil", ylabel="Anteil Ist < Quantil", xlim=(0, 1), ylim=(0, 1))
    ax.set_title("(a) Kalibrierung je Quantil (alle Viertelstunden)", loc="left", fontsize=9)
    ax.legend(fontsize=7)
    ax = axes[1]
    for n, (d, days) in per.items():
        ax.scatter(days["width95"], days["level_err"].abs(), s=12, color=cols[n], alpha=0.75, lw=0,
                   label=f"{n}: r = {res[n]['quantile']['corr_width95_abs_level_err']:.2f}")
    ax.set(xlabel="mittlere 95-%-Breite am Tag, €/MWh", ylabel="|Niveaufehler Punkt-NN|, €/MWh")
    ax.set_title("(b) Weiß das Quantil-NN, wann es unsicher ist?", loc="left", fontsize=9)
    ax.legend(fontsize=7)
    fig.tight_layout()
    save(fig, "calibration")


def save(fig, name: str) -> None:
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    per, res = {}, {"_runs": {k: [str(f.relative_to(REPO)) for f in v] for k, v in RUNS.items()}}
    for n in RUNS:
        d = load(n)
        res[n], days = summarize(d)
        per[n] = (d, days)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float))
    print(json.dumps({n: {k: v for k, v in res[n].items() if k != "hourly"} for n in RUNS}, indent=1,
                     ensure_ascii=False, default=float))
    fig_overview(per)
    fig_worst(per)
    fig_weak(per, res)
    fig_calib(per, res)


if __name__ == "__main__":
    main()
