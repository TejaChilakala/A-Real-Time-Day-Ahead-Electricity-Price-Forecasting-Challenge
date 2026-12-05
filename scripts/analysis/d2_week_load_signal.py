"""Does the ENTSO-E week-ahead load forecast (daily min/max, A65/A31) carry information on the D-2 price level and peaks
beyond what the models already have? Descriptive, archive data.

Caveat: the archive holds the latest version of each forecast (the API has no version history); revisions after the
cut-off would make every number here optimistic (scripts/data/log_week_load.py measures this going forward).

1. Quality of the week load: daily max/min vs the day-ahead load forecast DE-LU (15-min, A65/A01, daily max/min).
2. Prices (all SDAC days with features, 04.10.2025-30.11.2026): daily mean price and amplitude (max - mean) on
   calendar (weekday, holiday, month) + D-2 weather (wind land/offshore daily mean, radiation, temperature) + gas;
   increment of R^2 when adding the week-load features (max, min, max - min), F-test.
3. Model errors: daily level error (mean(true - forecast)) and peak error (mean error on the 10 % highest-price
   slots) of NN P4 / LEAR 364 / mean (autumn 07.10.-30.11., n = 55) and NN V0 (summer 05.06.-31.08., n = 88):
   Pearson r with the week-load features (level, change vs D-1 and vs D-7) and the R^2 increment of all
   week-load features on top of a constant (F-test).
Output: reports/d2_week_load/summary.json, scatter.png

Usage (repository root): python scripts/analysis/d2_week_load_signal.py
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
import d2_error_anatomy as A  # noqa: E402
from plot_d2_variants import INK2, plt  # noqa: E402

OUT = REPO / "reports" / "d2_week_load"
ENT = REPO / "data" / "training" / "entsoe"
TZ = "Europe/Berlin"


def week_load() -> pd.DataFrame:
    d = pd.read_csv(ENT / "load_week_DE_LU.csv")
    w = d.pivot_table(index="delivery_day", columns="business_type", values="load_mw") / 1000
    w = w.rename(columns={"A60": "wl_min", "A61": "wl_max"})
    w.index = pd.DatetimeIndex(w.index)
    w["wl_range"] = w["wl_max"] - w["wl_min"]
    for c in ("wl_max", "wl_min"):
        w[f"{c}_d1"] = w[c] - w[c].reindex(w.index - pd.Timedelta(days=1)).to_numpy()
        w[f"{c}_d7"] = w[c] - w[c].reindex(w.index - pd.Timedelta(days=7)).to_numpy()
    return w


def day_ahead_load() -> pd.DataFrame:
    d = pd.read_csv(ENT / "load_day_DE_LU.csv")
    g = (d["load_mw"] / 1000).groupby(d["delivery_day"] if "delivery_day" in d else
                                      pd.to_datetime(d["timestamp_utc"], utc=True).dt.tz_convert(TZ).dt.date.astype(str))
    out = pd.DataFrame({"da_max": g.max(), "da_min": g.min()})
    out.index = pd.DatetimeIndex(out.index)
    return out


def ols_r2(y: np.ndarray, X: np.ndarray) -> tuple[float, float, int]:
    X = np.column_stack([np.ones(len(y)), X])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ beta
    return 1 - res @ res / ((y - y.mean()) @ (y - y.mean())), float(res @ res), X.shape[1]


def increment(y: pd.Series, base: pd.DataFrame | None, add: pd.DataFrame) -> dict:
    df = pd.concat([y.rename("y"), base, add], axis=1).dropna() if base is not None else \
        pd.concat([y.rename("y"), add], axis=1).dropna()
    yy = df["y"].to_numpy()
    Xb = df[base.columns].to_numpy(float) if base is not None else np.empty((len(df), 0))
    Xf = np.column_stack([Xb, df[add.columns].to_numpy(float)])
    r2b, rssb, kb = ols_r2(yy, Xb) if Xb.shape[1] else (0.0, float(((yy - yy.mean()) ** 2).sum()), 1)
    r2f, rssf, kf = ols_r2(yy, Xf)
    q, n = kf - kb, len(yy)
    F = ((rssb - rssf) / q) / (rssf / (n - kf))
    return {"n": n, "r2_base": round(float(r2b), 3), "r2_full": round(float(r2f), 3),
            "r2_increment": round(float(r2f - r2b), 3), "F_p": float(f"{stats.f.sf(F, q, n - kf):.2g}")}


def corr(x: pd.Series, y: pd.Series) -> dict:
    ok = x.notna() & y.notna()
    r, p = stats.pearsonr(x[ok], y[ok])
    return {"r": round(float(r), 3), "p": float(f"{p:.2g}"), "n": int(ok.sum())}


def main() -> None:
    wl, da, dv = week_load(), day_ahead_load(), A.drivers()
    res = {}

    # 1. quality vs day-ahead load forecast
    j = wl.join(da, how="inner")
    res["quality_vs_day_ahead"] = {
        "n_days": len(j),
        "max": {"r": round(float(j["wl_max"].corr(j["da_max"])), 3),
                "mape_pct": round(float((j["wl_max"] / j["da_max"] - 1).abs().mean() * 100), 2),
                "bias_GW": round(float((j["wl_max"] - j["da_max"]).mean()), 2)},
        "min": {"r": round(float(j["wl_min"].corr(j["da_min"])), 3),
                "mape_pct": round(float((j["wl_min"] / j["da_min"] - 1).abs().mean() * 100), 2),
                "bias_GW": round(float((j["wl_min"] - j["da_min"]).mean()), 2)}}

    # 2. prices
    y, preds = A.load_models()
    sdac = pd.read_csv(ENT / "day_ahead_prices_DE_LU_sdac.csv")
    sdac = sdac[sdac["resolution_min"] == 15].drop_duplicates("timestamp_utc")
    t = pd.to_datetime(sdac["timestamp_utc"], utc=True).dt.tz_convert(TZ)
    pr = sdac["price_eur_mwh"].groupby(t.dt.date.astype(str))
    price = pd.DataFrame({"mean": pr.mean(), "amp": pr.max() - pr.mean(), "n": pr.size()})
    price.index = pd.DatetimeIndex(price.index)
    price = price[(price["n"] >= 92) & (price.index >= "2025-10-04") & (price.index <= "2026-11-30")]
    cal = pd.get_dummies(price.index.dayofweek, prefix="dow", drop_first=True).astype(float)
    cal.index = price.index
    mon = pd.get_dummies(price.index.to_period("M").astype(str), prefix="m", drop_first=True).astype(float)
    mon.index = price.index
    weather = dv[["wind_land", "wind_off", "rad", "t2m", "holiday"]].reindex(price.index)
    gas = A.compact_frame("D-2", frame=A.fb.load_cache("D-2", check_inputs=False))["gas"].groupby(level=0).first()
    gas.index = pd.DatetimeIndex(gas.index)
    base = pd.concat([cal, mon, weather, gas.reindex(price.index).rename("gas")], axis=1)
    feats = wl[["wl_max", "wl_min", "wl_range"]].reindex(price.index)
    res["prices"] = {k: {"calendar_weather_gas_plus_week_load": increment(price[k], base, feats),
                         "week_load_only": increment(price[k], None, feats),
                         "corr_wl_max": corr(feats["wl_max"], price[k]),
                         "corr_wl_range": corr(feats["wl_range"], price[k])}
                     for k in ("mean", "amp")}

    # 3. model errors
    cols = ["wl_max", "wl_min", "wl_range", "wl_max_d1", "wl_min_d1", "wl_max_d7", "wl_min_d7"]
    res["errors"] = {}
    sets = [("Herbst", k) for k in ("NN live (P4, Δ Wind)", "LEAR 364", "NN + LEAR 364")] + [("Sommer", "NN alt (V0)")]
    keep = {}
    for per, k in sets:
        if k not in preds:
            continue
        lo, hi = A.PERIODS[per]
        d = A.day_frame(y, preds[k])
        d = d[(d.index >= lo) & (d.index <= hi)]
        f = wl[cols].reindex(d.index)
        keep[(per, k)] = (d, f)
        res["errors"][f"{per}: {k}"] = {
            "n_days": len(d),
            "level_err": {c: corr(f[c], d["level_err"]) for c in cols},
            "peak_err": {c: corr(f[c], d["peak_err"]) for c in cols},
            "level_err_increment_all": increment(d["level_err"], None, f[["wl_max", "wl_min", "wl_max_d1", "wl_min_d1"]]),
            "peak_err_increment_all": increment(d["peak_err"], None, f[["wl_max", "wl_min", "wl_max_d1", "wl_min_d1"]]),
        }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))

    # figure: peak error vs change of the week-load max, level error vs change of the week-load max
    pick = [x for x in keep if x[1] != "NN + LEAR 364"]
    fig, axes = plt.subplots(2, len(pick), figsize=(10, 6.2), sharex="col")
    for j, key in enumerate(pick):
        d, f = keep[key]
        for i, (e, lab) in enumerate((("level_err", "Niveaufehler"), ("peak_err", "Fehler an den Spitzen"))):
            ax = axes[i, j]
            x, yy = f["wl_max_d1"], d[e]
            ok = x.notna() & yy.notna()
            ax.scatter(x[ok], yy[ok], s=12, color=A.COL[key[1]], alpha=0.8, lw=0)
            b = np.polyfit(x[ok], yy[ok], 1)
            xs = np.linspace(x[ok].min(), x[ok].max(), 2)
            ax.plot(xs, np.polyval(b, xs), color="#222", lw=1.1)
            ax.axhline(0, color=INK2, lw=0.8)
            c = corr(x, yy)
            ax.set_title(f"{key[0]}: {key[1]}\n{lab}: r = {c['r']:.2f}, p = {c['p']:.2g}, n = {c['n']}",
                         loc="left", fontsize=8)
            if j == 0:
                ax.set_ylabel(f"{lab}\nIst − Prognose, €/MWh", fontsize=8)
            if i == 1:
                ax.set_xlabel("Δ Wochenlast-Max. ggü. Vortag, GW", fontsize=8)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"scatter.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
