"""D-2 point forecasts: where does the RMSE come from? Daily level, intraday amplitude (peaks) or shape (descriptive).

Models per period (missing runs are skipped, so the script can be re-run after the Mac summer runs):
    autumn 07.10.-30.11.2026 (all models available): NN P4 (live, dwind), LEAR 364 (v3), mean NN + LEAR 364
    summer 05.06.-31.08.2026: NN V0 (no dwind, tuning days), NN P4 summer and LEAR 364 summer if the Mac runs
                              of scripts/analysis/run_d2_summer.sh exist
Note: the NN was tuned on Sep-Oct (round 2), so autumn numbers are in-sample for the NN; descriptive only.

1. Exact split of the daily MSE (e = y - p within one day, s = std, rho = correlation y/p over the slots):
       MSE = mean(e)^2 + (s_y - s_p)^2 + 2 s_y s_p (1 - rho)
             level       amplitude       shape / timing
   Shares of the summed SSE over all days.
2. Peaks: per day the 10 % slots with the highest actual price; their share of the SSE, the mean signed error there,
   and the amplitude ratio (max(p) - mean(p)) / (max(y) - mean(y)).
3. Reaction of the level: the change of the daily mean vs the anchor (EXAA of D-1, known at D-2 12:00).
   Slope forecast-on-actual is < 1 for any MSE-optimal forecast (it shrinks towards the conditional mean), so the
   test for under-reaction is the Mincer-Zarnowitz slope actual-on-forecast (1 = calibrated, > 1 = forecast changes
   too small, < 1 = too large), with p-value for slope = 1. Same for the intraday shape (day-demeaned prices).
4. Candidate drivers of the daily level error mean(e) and of the peak error: Pearson r with p-value (n days) for
   inputs the models have (wind change, wind level, radiation change, temperature change, gas change, ENS spread,
   weekday) and the week-ahead load change (in the cache, used by neither model because its publication time is
   unverified). Descriptive, no multiple-testing correction; not a causal claim.
5. Per period: pairwise GW two-sided p (daily MSE) and share of days won for NN live / LEAR 364 / mean, RMSE by
   hour of day (top 5) with the mean error per hour, and the 5 days with the largest SSE (RMSE, actual and forecast
   amplitude max - mean).
Output: reports/d2_error_anatomy/summary.json, decomposition.png, reaction.png, hourly.png, peaks.png, drivers.png

Usage (repository root, D-2 feature cache present): python scripts/analysis/d2_error_anatomy.py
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
from plot_d2_variants import INK, INK2, plt  # noqa: E402
from nn_d2_variants import _gw, _read  # noqa: E402
from pipeline.features import build as fb  # noqa: E402
from pipeline.nn.features import compact_frame  # noqa: E402

OUT = REPO / "reports" / "d2_error_anatomy"
NB = REPO / "results" / "nn_backtest" / "D-2"
CB = REPO / "results" / "cutoff_backtest" / "D-2"
PERIODS = {"Herbst": ("2026-10-07", "2026-11-30"), "Sommer": ("2026-06-05", "2026-08-31")}
SOURCES = {  # label: (file, column)
    "NN live (P4, Δ Wind)": [NB / "point/round2/P4/mlp_point.csv", NB / "point/summer/P4/mlp_point.csv"],
    "NN alt (V0)": [NB / "point/variants/V0/mlp_point.csv"],
    "LEAR 364": [CB / "v3/lear_d364.csv", CB / "summer/lear_d364.csv"],
}
COL = {"NN live (P4, Δ Wind)": "#00b894", "NN alt (V0)": "#9adfcf", "LEAR 364": "#257de0",
       "NN + LEAR 364": "#f47230"}
COMP = {"level": "#257de0", "amplitude": "#f47230", "shape": "#9aa0a6"}


def load_models() -> tuple[pd.Series, dict[str, pd.Series]]:
    y, preds = [], {}
    for k, files in SOURCES.items():
        parts = [_read(f) for f in files if f.exists()]
        if not parts:
            continue
        d = pd.concat(parts)
        d = d[~d.index.duplicated(keep="first")]
        preds[k] = d["y_pred"]
        y.append(d["y_true"])
    y = pd.concat(y)
    y = y[~y.index.duplicated(keep="first")].sort_index()
    if "NN live (P4, Δ Wind)" in preds and "LEAR 364" in preds:
        preds["NN + LEAR 364"] = (preds["NN live (P4, Δ Wind)"] + preds["LEAR 364"].reindex(
            preds["NN live (P4, Δ Wind)"].index)) / 2
    return y, preds


def day_frame(y: pd.Series, p: pd.Series) -> pd.DataFrame:
    d = pd.DataFrame({"y": y, "p": p.reindex(y.index)}).dropna()
    d["e"] = d["y"] - d["p"]
    g = d.groupby(level=0)
    top = g["y"].transform(lambda s: s >= s.quantile(0.9))
    out = pd.DataFrame({
        "mse": g["e"].apply(lambda e: (e ** 2).mean()), "level_err": g["e"].mean(),
        "sy": g["y"].std(ddof=0), "sp": g["p"].std(ddof=0),
        "rho": g.apply(lambda x: np.corrcoef(x["y"], x["p"])[0, 1]),
        "y_mean": g["y"].mean(), "p_mean": g["p"].mean(),
        "amp_y": g["y"].max() - g["y"].mean(), "amp_p": g["p"].max() - g["p"].mean(),
        "sse": g["e"].apply(lambda e: (e ** 2).sum()),
        "sse_peak": d["e"].where(top, 0).pow(2).groupby(level=0).sum(),
        "peak_err": d["e"].where(top).groupby(level=0).mean(), "n": g.size()})
    out.index = pd.DatetimeIndex(out.index)
    out["c_level"] = out["level_err"] ** 2
    out["c_amp"] = (out["sy"] - out["sp"]) ** 2
    out["c_shape"] = 2 * out["sy"] * out["sp"] * (1 - out["rho"])
    return out


def drivers() -> pd.DataFrame:
    f = fb.load_cache("D-2", check_inputs=False)
    c = compact_frame("D-2", frame=f)
    first = lambda col: c[col].groupby(level=0).first()  # noqa: E731
    mean = lambda col, src=c: src[col].groupby(level=0).mean()  # noqa: E731
    rad = c[[x for x in c.columns if x.startswith("rad_c5")]].mean(axis=1).groupby(level=0).mean()
    t2m = mean("t2m")
    lw = (f["load_week_min"] + f["load_week_max"]) / 2 if "load_week_min" in f else None
    dv = pd.DataFrame({
        "anchor": first("exaa_lag1_daymean"), "dwind_land": first("dwind_land"), "dwind_off": first("dwind_off"),
        "wind_land": first("ws_land_daymean"), "wind_off": first("ws_off_daymean"),
        "rad": rad, "t2m": t2m, "gas_chg7": first("gas_chg7"), "ens_sd_wind": first("ens_sd_ws_land"),
        "monday": first("dow_0"), "weekend": first("dow_5") + first("dow_6"), "holiday": first("holiday")})
    if lw is not None:
        lwd = lw.groupby(level="delivery_date").mean()
        lwd.index = pd.DatetimeIndex(lwd.index)
        dv.index = pd.DatetimeIndex(dv.index)
        dv["load_week"] = lwd.reindex(dv.index)
    dv.index = pd.DatetimeIndex(dv.index)
    prev = lambda s: s.reindex(dv.index - pd.Timedelta(days=1)).to_numpy()  # noqa: E731
    dv["drad"] = dv["rad"] - prev(dv["rad"])
    dv["dt2m"] = dv["t2m"] - prev(dv["t2m"])
    if "load_week" in dv:
        dv["dload_week"] = dv["load_week"] - prev(dv["load_week"])
    return dv


DRIVER_LABEL = {"dwind_land": "Δ Wind Land", "dwind_off": "Δ Wind Offshore", "wind_land": "Wind Land",
                "wind_off": "Wind Offshore", "drad": "Δ Strahlung", "dt2m": "Δ Temperatur", "gas_chg7": "Δ Gas 7 T",
                "ens_sd_wind": "ENS-Streuung Wind", "monday": "Montag", "weekend": "Wochenende",
                "holiday": "Feiertag", "dload_week": "Δ Wochenlast (ungenutzt)", "load_week": "Wochenlast (ungenutzt)"}


def corr(x: pd.Series, y: pd.Series) -> dict:
    ok = x.notna() & y.notna()
    if ok.sum() < 10 or x[ok].std() == 0:
        return {"r": None, "p": None, "n": int(ok.sum())}
    r, pv = stats.pearsonr(x[ok], y[ok])
    return {"r": round(float(r), 3), "p": float(f"{pv:.2g}"), "n": int(ok.sum())}


def main() -> None:
    y, preds = load_models()
    dv = drivers()
    res, days_by = {}, {}
    for per, (lo, hi) in PERIODS.items():
        res[per] = {}
        for k, p in preds.items():
            d = day_frame(y, p)
            d = d[(d.index >= lo) & (d.index <= hi)]
            if len(d) < 20:
                continue
            days_by[(per, k)] = d
            sse = d["n"] @ d[["c_level", "c_amp", "c_shape"]]
            tot = float(d["sse"].sum())
            anchor = dv["anchor"].reindex(d.index)
            dy, dp = d["y_mean"] - anchor, d["p_mean"] - anchor
            ok = dy.notna() & dp.notna()
            slope = np.polyfit(dy[ok], dp[ok], 1)[0]
            worst = d["sse"].sort_values(ascending=False)
            mz = stats.linregress(dp[ok], dy[ok])
            sub = pd.DataFrame({"y": y, "p": p.reindex(y.index)}).dropna()
            sub = sub[sub.index.get_level_values(0).isin(d.index)]
            yc = sub["y"] - sub["y"].groupby(level=0).transform("mean")
            pc = sub["p"] - sub["p"].groupby(level=0).transform("mean")
            res[per][k] = {
                "n_days": len(d), "RMSE_daily_mean": round(float(np.sqrt(d["mse"]).mean()), 2),
                "bias": round(float(d["level_err"].mean()), 2),
                "sse_share": {"level": round(float(sse["c_level"] / tot), 3),
                              "amplitude": round(float(sse["c_amp"] / tot), 3),
                              "shape": round(float(sse["c_shape"] / tot), 3)},
                "rho_daily_median": round(float(d["rho"].median()), 3),
                "std_ratio_median": round(float((d["sp"] / d["sy"]).median()), 3),
                "peak": {"sse_share_top10pct_slots": round(float(d["sse_peak"].sum() / tot), 3),
                         "mean_err_top10pct_slots": round(float(d["peak_err"].mean()), 1),
                         "amp_ratio_median": round(float((d["amp_p"] / d["amp_y"]).median()), 3),
                         "share_days_peak_underforecast": round(float((d["peak_err"] > 0).mean()), 3)},
                "reaction_slope_vs_exaa_anchor": round(float(slope), 3),
                "mz_level": {"slope": round(float(mz.slope), 3), "se": round(float(mz.stderr), 3),
                             "p_slope_eq_1": round(float(2 * stats.t.sf(abs((mz.slope - 1) / mz.stderr), ok.sum() - 2)), 3),
                             "r2": round(float(mz.rvalue ** 2), 3)},
                "mz_intraday_shape_slope": round(float((yc * pc).sum() / (pc ** 2).sum()), 3),
                "corr_actual_change_level_err": corr(dy, d["level_err"]),
                "sse_share_worst_10pct_days": round(float(worst.iloc[:max(1, len(d) // 10)].sum() / tot), 3),
                "drivers_level_err": {DRIVER_LABEL[c]: corr(dv[c].reindex(d.index), d["level_err"])
                                      for c in DRIVER_LABEL if c in dv},
                "drivers_abs_level_err": {DRIVER_LABEL[c]: corr(dv[c].reindex(d.index).abs()
                                                                if c.startswith("d") else dv[c].reindex(d.index),
                                                                d["level_err"].abs())
                                          for c in DRIVER_LABEL if c in dv},
                "drivers_peak_err": {DRIVER_LABEL[c]: corr(dv[c].reindex(d.index), d["peak_err"])
                                     for c in DRIVER_LABEL if c in dv},
            }
    for per, (lo, hi) in PERIODS.items():
        trio = [k for k in ("NN live (P4, Δ Wind)", "LEAR 364", "NN + LEAR 364") if (per, k) in days_by]
        r = {k: np.sqrt(days_by[(per, k)]["mse"]) for k in trio}
        tests = {}
        for i, a in enumerate(trio):
            for b in trio[i + 1:]:
                c = sorted(set(r[a].index) & set(r[b].index))
                tests[f"{a} vs {b}"] = {"n": len(c), "rmse": [round(float(r[a][c].mean()), 2), round(float(r[b][c].mean()), 2)],
                                        "gw_two_sided_p": round(_gw(r[a][c], r[b][c], "point"), 3),
                                        "share_days_first_better": round(float((r[a][c] < r[b][c]).mean()), 3)}
        res.setdefault("_tests", {})[per] = tests
        for k in trio:
            d = pd.DataFrame({"y": y, "p": preds[k].reindex(y.index)}).dropna()
            dd = pd.DatetimeIndex(d.index.get_level_values(0))
            d = d[(dd >= lo) & (dd <= hi)]
            h = np.minimum((d.index.get_level_values(1).to_numpy() - 1) // 4, 23)
            e = d["y"] - d["p"]
            rh, bh = (e ** 2).groupby(h).mean() ** 0.5, e.groupby(h).mean()
            top = rh.sort_values(ascending=False).head(5)
            w = days_by[(per, k)].sort_values("sse", ascending=False).head(5)
            res[per][k]["hourly_rmse_top5"] = {int(hh): [round(float(top[hh]), 1), round(float(bh[hh]), 1)] for hh in top.index}
            res[per][k]["worst_days"] = [{"day": str(i.date()), "rmse": round(float(np.sqrt(x.mse)), 1),
                                          "amp_true": round(float(x.amp_y), 0), "amp_pred": round(float(x.amp_p), 0)}
                                         for i, x in w.iterrows()]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({p: {k: {kk: v[kk] for kk in ("n_days", "RMSE_daily_mean", "bias", "sse_share", "peak",
                                                   "reaction_slope_vs_exaa_anchor", "mz_level", "mz_intraday_shape_slope", "std_ratio_median",
                                                   "sse_share_worst_10pct_days")}
                          for k, v in r.items()} for p, r in res.items() if p != "_tests"}, indent=1, ensure_ascii=False))
    print(json.dumps(res["_tests"], indent=1, ensure_ascii=False))

    def save(fig, name):
        fig.tight_layout()
        for ext in ("png", "svg"):
            fig.savefig(OUT / f"{name}.{ext}", dpi=200, bbox_inches="tight")
        plt.close(fig)

    # 1. decomposition
    rows = [(per, k) for per in PERIODS for k in res[per]]
    fig, ax = plt.subplots(figsize=(10, 0.5 * len(rows) + 1.4))
    for i, (per, k) in enumerate(rows):
        left = 0.0
        r = res[per][k]
        rmse2 = r["RMSE_daily_mean"]
        for c, lab in (("level", "Tagesniveau"), ("amplitude", "Amplitude (Spitzen/Täler)"), ("shape", "Form/Timing")):
            w = r["sse_share"][c]
            ax.barh(i, w, left=left, color=COMP[c], label=lab if i == 0 else None)
            ax.text(left + w / 2, i, f"{w:.0%}", ha="center", va="center", color="white", fontsize=8)
            left += w
        ax.text(1.01, i, f"RMSE {rmse2:.1f}, n = {r['n_days']}", va="center", fontsize=8, color=INK2)
    ax.set_yticks(range(len(rows)), [f"{per}: {k}" for per, k in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_title("Anteil am quadratischen Fehler: MSE = Niveau² + (σ_Ist − σ_Prognose)² + 2σσ(1 − ρ)", loc="left")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.5 if len(rows) < 6 else -0.3), ncol=3, fontsize=8)
    save(fig, "decomposition")

    # 2. reaction to the level change vs anchor (autumn)
    ks = [k for k in res["Herbst"] if k != "NN alt (V0)"]
    fig, axes = plt.subplots(1, len(ks), figsize=(10, 3.8), sharex=True, sharey=True)
    for ax, k in zip(np.atleast_1d(axes), ks):
        d = days_by[("Herbst", k)]
        a = dv["anchor"].reindex(d.index)
        dy, dp = d["y_mean"] - a, d["p_mean"] - a
        lim = float(np.nanmax(np.abs(np.r_[dy, dp]))) * 1.05
        ax.plot([-lim, lim], [-lim, lim], color=INK2, lw=0.8)
        ax.scatter(dy, dp, s=14, color=COL[k], alpha=0.8, lw=0)
        b = res["Herbst"][k]["reaction_slope_vs_exaa_anchor"]
        mzk = res["Herbst"][k]["mz_level"]
        xs = np.array([-lim, lim])
        ok = dy.notna() & dp.notna()
        ax.plot(xs, np.polyval(np.polyfit(dy[ok], dp[ok], 1), xs), color=INK, lw=1.2)
        ax.set_title(f"{k}\nSteigung Prognose~Ist {b:.2f}; Ist~Prognose (MZ) {mzk['slope']:.2f} "
                     f"(p(=1) {mzk['p_slope_eq_1']:.2f})", loc="left", fontsize=8.5)
        ax.set_xlabel("Ist: Tagesmittel D − EXAA D-1, €/MWh")
    np.atleast_1d(axes)[0].set_ylabel("Prognose: Tagesmittel D − EXAA D-1")
    save(fig, "reaction")

    # 3. error by hour of day (autumn)
    fig, axes = plt.subplots(2, 1, figsize=(10, 5.6), sharex=True)
    for k in ks:
        p = preds[k]
        lo, hi = PERIODS["Herbst"]
        d = pd.DataFrame({"y": y, "p": p.reindex(y.index)}).dropna()
        dd = d.index.get_level_values(0)
        d = d[(dd >= lo) & (dd <= hi)]
        h = np.minimum((d.index.get_level_values(1).to_numpy() - 1) // 4, 23)
        e = d["y"] - d["p"]
        axes[0].plot(range(24), (e ** 2).groupby(h).mean().pow(0.5), color=COL[k], marker="o", ms=3, label=k)
        axes[1].plot(range(24), e.groupby(h).mean(), color=COL[k], marker="o", ms=3)
    axes[0].set_title("Herbst: RMSE je Stunde (über alle Tage)", loc="left")
    axes[1].set_title("Herbst: mittlerer Fehler Ist − Prognose je Stunde (> 0 = Prognose zu tief)", loc="left")
    axes[1].axhline(0, color=INK2, lw=0.8)
    axes[1].set_xlabel("Stunde (Berlin)")
    for ax in axes:
        ax.set_ylabel("€/MWh")
    axes[0].legend(fontsize=8)
    save(fig, "hourly")

    # 4. peak amplitude
    fig, axes = plt.subplots(1, len(ks), figsize=(10, 3.8), sharex=True, sharey=True)
    for ax, k in zip(np.atleast_1d(axes), ks):
        d = days_by[("Herbst", k)]
        lim = float(max(d["amp_y"].max(), d["amp_p"].max())) * 1.05
        ax.plot([0, lim], [0, lim], color=INK2, lw=0.8)
        ax.scatter(d["amp_y"], d["amp_p"], s=14, color=COL[k], alpha=0.8, lw=0)
        r = res["Herbst"][k]["peak"]
        ax.set_title(f"{k}\nMedian Verhältnis {r['amp_ratio_median']:.2f}", loc="left", fontsize=9)
        ax.set_xlabel("Ist: Tagesmax − Tagesmittel, €/MWh")
    np.atleast_1d(axes)[0].set_ylabel("Prognose: Tagesmax − Tagesmittel")
    save(fig, "peaks")

    # 5. driver correlations with the level error (autumn, live NN and LEAR)
    labs = [DRIVER_LABEL[c] for c in DRIVER_LABEL if c in dv]
    fig, ax = plt.subplots(figsize=(10, 4.4))
    w = 0.8 / len(ks)
    for j, k in enumerate(ks):
        rr = [res["Herbst"][k]["drivers_level_err"][lab]["r"] or 0 for lab in labs]
        pp = [res["Herbst"][k]["drivers_level_err"][lab]["p"] or 1 for lab in labs]
        x = np.arange(len(labs)) + (j - (len(ks) - 1) / 2) * w
        ax.bar(x, rr, width=w, color=COL[k], label=k)
        for xi, ri, pi in zip(x, rr, pp):
            if pi < 0.05:
                ax.text(xi, ri + (0.02 if ri >= 0 else -0.06), "*", ha="center", fontsize=10)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_xticks(range(len(labs)), labs, rotation=35, ha="right")
    ax.set_ylabel("Pearson r")
    ax.set_title("Herbst: Korrelation des Tagesniveau-Fehlers (Ist − Prognose) mit Merkmalen; * p < 0,05 (unkorrigiert)",
                 loc="left")
    ax.legend(fontsize=8)
    save(fig, "drivers")
    print("wrote", OUT.relative_to(REPO))


if __name__ == "__main__":
    main()
