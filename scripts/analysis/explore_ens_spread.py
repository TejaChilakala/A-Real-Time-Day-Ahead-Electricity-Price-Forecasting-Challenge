"""Exploratory analysis: which IFS-ENS spread aggregates carry information about price uncertainty (D-3).

Question: are three aggregate spreads (wind land, wind offshore, radiation) enough, or do the
regional spreads (5 land clusters c5, 4 offshore regions, 5 radiation clusters) add information?

Method (daily, target day D, IFS-ENS 00 UTC run of D-3, steps 72-96 h):
    1. Spread = standard deviation over the 50 members, per 6-h step, averaged over the day.
       Aggregates are formed per member first, then the spread is taken.
    2. Redundancy: pairwise Spearman correlation of the regional spreads.
    3. Information: residual of a daily price model (OLS of daily mean price on ensemble-mean
       weather, weekday and month fixed effects). Target = |residual| / monthly mean price.
       Nested OLS (month fixed effects + 3 aggregates vs. + 14 regional spreads), F-test.

Output: reports/ens_spread/stats.json
Run from the repository root: python scripts/analysis/explore_ens_spread.py
"""

from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr
from scipy import stats as st

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "data"))
from regions import OFFSHORE_FARMS  # noqa: E402

DATA = REPO / "data" / "training"
OUT = REPO / "reports" / "ens_spread"
LAND = [f"c5_0{i}" for i in range(5)]
OFFSHORE = ["N1", "N2", "N3", "O"]
STEPS = [72, 78, 84, 90, 96]


def offshore_weights() -> pd.Series:
    farms = pd.DataFrame(OFFSHORE_FARMS, columns=["name", "region", "mw", "lat", "lon"])
    w = farms.groupby("region").mw.sum()
    return w / w.sum()


def daily_ens_table() -> pd.DataFrame:
    wo = offshore_weights()
    rows = []
    for f in sorted(glob.glob(str(DATA / "ifs_enfo_regions" / "20*" / "*.nc"))):
        ds = xr.open_dataset(f)
        run = pd.Timestamp(Path(f).stem[:8])
        wind = ds.wind100.sel(step=[s for s in STEPS if s in ds.step.values])
        acc = ds.ssrd.sel(step=STEPS[0:1] + STEPS[1:])
        rad = acc.diff("step") / (6 * 3600.0)  # mean W/m2 over the preceding 6 h, per member
        t2m = ds.t2m.sel(step=[s for s in STEPS if s in ds.step.values], region="pop_c1_00") - 273.15
        r = {"day": run + pd.Timedelta(days=3)}
        for reg in ["c1_00"] + LAND + OFFSHORE:
            r[f"mean_ws_{reg}"] = float(wind.sel(region=reg).mean())
        for reg in ["c1_00"] + LAND:
            r[f"mean_rad_{reg}"] = float(rad.sel(region=reg).mean())
        r["mean_t2m"] = float(t2m.mean())
        # regional spreads: std over members per step, then daily mean
        for reg in LAND + OFFSHORE:
            r[f"sd_ws_{reg}"] = float(wind.sel(region=reg).std("member").mean())
        for reg in LAND:
            r[f"sd_rad_{reg}"] = float(rad.sel(region=reg).std("member").mean())
        # aggregate spreads: aggregate per member first, then std
        off_member = sum(wind.sel(region=reg) * wo[reg] for reg in OFFSHORE)
        r["sd_ws_land_agg"] = float(wind.sel(region="c1_00").std("member").mean())
        r["sd_ws_off_agg"] = float(off_member.std("member").mean())
        r["sd_rad_agg"] = float(rad.sel(region="c1_00").std("member").mean())
        # relative radiation spread: std / ensemble mean, daylight 6-h blocks only (mean > 20 W/m2)
        rc = rad.sel(region="c1_00")
        m = rc.mean("member")
        r["rel_sd_rad_agg"] = float((rc.std("member") / m).where(m > 20).mean())
        # for comparison: mean of regional spreads (wrong order of operations)
        r["mean_of_sd_ws_off"] = float(sum(wind.sel(region=reg).std("member") * wo[reg] for reg in OFFSHORE).mean())
        rows.append(r)
    return pd.DataFrame(rows).set_index("day")


def daily_prices() -> pd.Series:
    p = pd.read_csv(DATA / "entsoe" / "day_ahead_prices_DE_LU_sdac.csv", parse_dates=["timestamp_utc"])
    p = p[p.resolution_min == 15]
    day = p.timestamp_utc.dt.tz_convert("Europe/Berlin").dt.tz_localize(None).dt.normalize()
    g = p.groupby(day).price_eur_mwh
    return pd.DataFrame({"price": g.mean(), "range": g.max() - g.min()})


def ols(y: np.ndarray, X: np.ndarray):
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ b
    return res, float(res @ res)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    d = daily_ens_table().join(daily_prices(), how="inner").dropna()
    n = len(d)
    month = pd.get_dummies(d.index.to_period("M").astype(str), drop_first=True).to_numpy(float)
    dow = pd.get_dummies(d.index.dayofweek, drop_first=True).to_numpy(float)
    mean_cols = [f"mean_ws_{r}" for r in LAND + OFFSHORE] + ["mean_rad_c1_00", "mean_t2m"]
    Xm = np.column_stack([np.ones(n), d[mean_cols].to_numpy(), d.mean_t2m.to_numpy() ** 2, dow, month])
    res, _ = ols(d.price.to_numpy(), Xm)
    level = d.price.groupby(d.index.to_period("M")).transform("mean").to_numpy()
    y = np.abs(res) / level  # relative absolute residual

    agg = ["sd_ws_land_agg", "sd_ws_off_agg", "sd_rad_agg"]
    reg = [f"sd_ws_{r}" for r in LAND + OFFSHORE] + [f"sd_rad_{r}" for r in LAND]
    base = np.column_stack([np.ones(n), month])
    X1 = np.column_stack([base, d[agg].to_numpy()])
    X2 = np.column_stack([X1, d[reg].to_numpy()])
    _, rss0 = ols(y, base)
    _, rss1 = ols(y, X1)
    _, rss2 = ols(y, X2)
    tss = float(((y - y.mean()) ** 2).sum())
    k1, k2 = X1.shape[1], X2.shape[1]
    F = ((rss1 - rss2) / (k2 - k1)) / (rss2 / (n - k2))
    p = 1 - st.f.cdf(F, k2 - k1, n - k2)
    F0 = ((rss0 - rss1) / (k1 - base.shape[1])) / (rss1 / (n - k1))
    p0 = 1 - st.f.cdf(F0, k1 - base.shape[1], n - k1)

    def pair_summary(cols):
        c = d[cols].corr(method="spearman").to_numpy()
        iu = np.triu_indices(len(cols), 1)
        return {"min": round(float(c[iu].min()), 3), "median": round(float(np.median(c[iu])), 3), "max": round(float(c[iu].max()), 3)}

    stats = {
        "n_days": n, "period": [str(d.index.min().date()), str(d.index.max().date())],
        "pairwise_spearman_regional_spreads": {
            "wind_land_c5": pair_summary([f"sd_ws_{r}" for r in LAND]),
            "wind_offshore": pair_summary([f"sd_ws_{r}" for r in OFFSHORE]),
            "radiation_c5": pair_summary([f"sd_rad_{r}" for r in LAND]),
        },
        "offshore_spread_aggregate_vs_mean_of_regional": {
            "std_of_aggregate_mean": round(float(d.sd_ws_off_agg.mean()), 3),
            "mean_of_regional_std": round(float(d.mean_of_sd_ws_off.mean()), 3),
        },
        "spearman_abs_rel_residual_vs_aggregate_spread": {c: round(float(st.spearmanr(d[c], y)[0]), 3) for c in agg},
        "spearman_pvalue": {c: float(st.spearmanr(d[c], y)[1]) for c in agg},
        "nested_ols_target_abs_rel_residual": {
            "r2_month_fe": round(1 - rss0 / tss, 4),
            "r2_plus_3_aggregates": round(1 - rss1 / tss, 4),
            "r2_plus_14_regional": round(1 - rss2 / tss, 4),
            "F_aggregates_vs_month_fe": round(F0, 3), "p_aggregates_vs_month_fe": round(p0, 4),
            "F_regional_vs_aggregates": round(F, 3), "df": [k2 - k1, n - k2], "p_regional_vs_aggregates": round(p, 4),
        },
    }
    # Intraday target: radiation acts on the daily profile, not the daily mean. Residual of the
    # daily price range (max - min) model, relative to its monthly mean.
    res_r, _ = ols(d["range"].to_numpy(), Xm)
    lvl_r = d["range"].groupby(d.index.to_period("M")).transform("mean").to_numpy()
    y_r = np.abs(res_r) / lvl_r
    stats["spearman_abs_rel_range_residual_vs_aggregate_spread"] = {
        c: [round(float(st.spearmanr(d[c], y_r)[0]), 3), round(float(st.spearmanr(d[c], y_r)[1]), 4)] for c in agg + ["rel_sd_rad_agg"]}
    stats["spearman_abs_rel_residual_daily_mean_rel_sd_rad"] = [round(float(st.spearmanr(d.rel_sd_rad_agg, y)[0]), 3), round(float(st.spearmanr(d.rel_sd_rad_agg, y)[1]), 4)]
    stats["spearman_sd_rad_vs_mean_rad"] = round(float(st.spearmanr(d.sd_rad_agg, d.mean_rad_c1_00)[0]), 3)
    (OUT / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
