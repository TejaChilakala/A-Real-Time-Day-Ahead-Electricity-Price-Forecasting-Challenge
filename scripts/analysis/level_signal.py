"""How well can the daily price level be estimated from the information available at the D-3 / D-2 cut-off? Exploratory.

Motivation (06.12.2026, scripts/analysis/nn_night_anchor.py): the excess error of the point NN over SQRA is a daily
level error, and the NN level follows the anchor (daily mean of the last published day) more strongly than SQRA.
Question: does a dedicated daily level model, fitted only on information public at the cut-off, estimate the daily
mean price better than the NN's own daily mean, and which inputs carry the signal?

Target: daily mean price y_d (canonical 96 MTU). Rolling daily refit, window = up to 364 published days ending at
D-lead (same information rule as the NN), first training day 04.10.2025. Evaluation days 01.09.-06.12.2026 (n = 97;
01.09.-30.11. seen and used for D-2 tuning, so in-sample in that sense; 01.-06.12. new).
Level estimates compared (RMSE of the daily mean, €/MWh):
  naive  A1 anchor d-lead; A2 median of the 3 last published days; A3 mean of the 7 last published days;
         A4 (D-2) daily mean EXAA price of D-1
  model  M1 OLS of (y - anchor) on weather daily means (wind land/offshore, Δ wind to the previous day, radiation,
            temperature), gas 7-day change, weekday, holiday
         M2 LassoCV (5-fold, standardised) of (y - anchor) on all daily inputs of the compact NN frame
            (anchor variants, trend days, weather, Δ wind, ENS spreads, gas level/change, EXAA D-1, calendar)
  NN     daily mean of the live point NN (results/nn_backtest/<cutoff>/point/...), SQRA D-3 median for reference
Potential gain, if the NN kept its intraday shape but took the level of M2: v = p - mean_d(p) + M2_d.
Lasso selection share per input over all daily refits.

Output: reports/level_signal/summary.json
Usage (repository root): python scripts/analysis/level_signal.py
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LassoCV, LinearRegression
from sklearn.preprocessing import StandardScaler

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from pipeline.nn.features import compact_frame  # noqa: E402

OUT = REPO / "reports" / "level_signal"
NB = REPO / "results" / "nn_backtest"
EVAL = ("2026-09-01", "2026-12-06")
WINDOW = 364
POINT = {"D-3": ["point/final", "point/last7"], "D-2": ["point/gas/G1", "point/last7"]}
LEAD = {"D-3": 3, "D-2": 2}
warnings.filterwarnings("ignore")


def daily(cutoff: str) -> pd.DataFrame:
    c = compact_frame(cutoff)
    g = c.groupby(level="delivery_date")
    rad = [x for x in c.columns if x.startswith("rad_c5")]
    d = pd.DataFrame({
        "y": g["price"].mean(), "anchor": g["level"].first(), "week": g["level_week"].first(),
        "ws_land": g["ws_land_daymean"].first(), "ws_off": g["ws_off_daymean"].first(),
        "dws_land": g["dwind_land"].first(), "dws_off": g["dwind_off"].first(),
        "rad": c[rad].mean(axis=1).groupby(level="delivery_date").mean(), "t2m": g["t2m"].mean(),
        "ens_land": g["ens_sd_ws_land"].first(), "ens_off": g["ens_sd_ws_off"].first(),
        "ens_rad": g["ens_rel_sd_rad"].first(), "gas": g["gas"].first(), "gas_chg7": g["gas_chg7"].first(),
        "holiday": g["holiday"].first(), "lag7": g[[x for x in c.columns if x.startswith("price_lag7_daymean")][0]].first()})
    lead = LEAD[cutoff]
    tr = [f"trend_dm{k}" for k in range(lead + 1, lead + 4)]
    for k in tr:
        d[k] = g[k].first()
    d["median3"] = d[["anchor"] + tr[:2]].median(axis=1)
    if "exaa_lag1_daymean" in c:
        d["exaa"] = g["exaa_lag1_daymean"].first()
    for k in range(7):
        d[f"dow_{k}"] = g[f"dow_{k}"].first()
    d.index = pd.DatetimeIndex(d.index)
    return d


def nn_mean(cutoff: str) -> tuple[pd.Series, pd.DataFrame]:
    p = pd.concat([pd.read_csv(NB / cutoff / s / "mlp_point.csv") for s in POINT[cutoff]]).drop_duplicates(["delivery_date", "mtu"])
    p["delivery_date"] = pd.to_datetime(p.delivery_date)
    return p.groupby("delivery_date").y_pred.mean(), p


def run(cutoff: str) -> dict:
    d = daily(cutoff)
    lead = LEAD[cutoff]
    m1_cols = ["ws_land", "ws_off", "dws_land", "dws_off", "rad", "t2m", "gas_chg7", "holiday"] + [f"dow_{k}" for k in range(6)]
    m2_cols = [c for c in d.columns if c not in ("y",)]
    days = d.loc[EVAL[0]:EVAL[1]].index
    pred = {k: pd.Series(np.nan, index=days) for k in ("M1", "M2")}
    sel = pd.Series(0.0, index=m2_cols)
    nfit = 0
    for t in days:
        tr = d.loc[t - pd.Timedelta(days=lead + WINDOW - 1): t - pd.Timedelta(days=lead)].dropna(subset=["y"] + m2_cols)
        x = d.loc[[t]]
        if x[m2_cols].isna().any(axis=None) or len(tr) < 60:
            continue
        r = tr.y - tr.anchor
        pred["M1"][t] = x.anchor.iloc[0] + LinearRegression().fit(tr[m1_cols], r).predict(x[m1_cols])[0]
        sc = StandardScaler().fit(tr[m2_cols])
        las = LassoCV(cv=5, alphas=50, max_iter=20000).fit(sc.transform(tr[m2_cols]), r)
        pred["M2"][t] = x.anchor.iloc[0] + las.predict(sc.transform(x[m2_cols]))[0]
        sel += (np.abs(las.coef_) > 1e-9).astype(float)
        nfit += 1
    nnm, p = nn_mean(cutoff)
    e = d.loc[days]
    cand = {"A1 anchor d-lead": e.anchor, "A2 median 3 days": e.median3, "A3 mean 7 days": e.week,
            "M1 OLS weather+calendar": pred["M1"], "M2 Lasso all inputs": pred["M2"], "NN daily mean": nnm.reindex(days)}
    if "exaa" in e:
        cand["A4 EXAA D-1"] = e.exaa
    if cutoff == "D-3":
        s = pd.concat([pd.read_csv(REPO / "results/cutoff_backtest/D-3/v2/sqra.csv")])
        s["delivery_date"] = pd.to_datetime(s.delivery_date)
        cand["SQRA median daily mean (to 30.11.)"] = s.groupby("delivery_date")["q0.500"].mean().reindex(days)
    ok = pd.concat(cand, axis=1).dropna().index.intersection(e.index[e.y.notna()])
    ok_nov = ok[ok <= "2026-11-30"]
    res = {"n_days": len(ok), "n_days_to_30_11": len(ok_nov), "n_fits": nfit, "level_rmse": {}, "level_rmse_to_30_11": {},
           "level_rmse_without_03_06_12": {}}
    quiet = ok[~ok.isin(pd.to_datetime(["2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06"]))]
    for k, v in cand.items():
        res["level_rmse"][k] = round(float(np.sqrt(((e.y - v)[ok] ** 2).mean())), 2)
        res["level_rmse_to_30_11"][k] = round(float(np.sqrt(((e.y - v)[ok_nov] ** 2).mean())), 2)
        res["level_rmse_without_03_06_12"][k] = round(float(np.sqrt(((e.y - v)[quiet] ** 2).mean())), 2)
    # NN shape + M2 level
    p = p[p.delivery_date.isin(ok)].copy()
    p["v"] = p.y_pred - p.delivery_date.map(nnm) + p.delivery_date.map(pred["M2"])
    g = p.groupby("delivery_date")
    r_nn = g.apply(lambda x: np.sqrt(((x.y_true - x.y_pred) ** 2).mean()))
    r_v = g.apply(lambda x: np.sqrt(((x.y_true - x.v) ** 2).mean()))
    res["rmse_per_day_nn"] = round(float(r_nn.mean()), 2)
    res["rmse_per_day_nn_shape_M2_level"] = round(float(r_v.mean()), 2)
    res["days_better_with_M2_level"] = int((r_v < r_nn).sum())
    res["lasso_selection_share"] = (sel / max(nfit, 1)).round(2).sort_values(ascending=False).to_dict()
    return res


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    res = {c: run(c) for c in ("D-3", "D-2")}
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
