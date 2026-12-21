"""LEAR/SQRA backtest for the D-3 and D-2 cut-offs on the feature cache (pipeline/features).

Design (fixed before running, see CLAUDE.md / Notion "Umsetzung D-3/D-2"):
- Daily wide design matrix: every 15-min feature becomes 96 columns (one per canonical MTU),
  as in Eiser's LEAR; IFS-ENS spreads enter as daily means (3 columns); weekday dummies, holiday.
- LEAR: one LassoLarsCV per MTU, robust scaling + asinh (reused from pipeline.lear.lear_model),
  window = all days since TRAIN_START up to the day before the forecast day, capped at the member length.
- SQRA members: LEAR with windows 56, 112 and 364 days (as Eiser's EXAA-only SQRA); pooled SQRA,
  60-day calibration window, Arena quantiles.
- Days with missing inputs are dropped from training (only week load is ever missing).

Outputs in results/cutoff_backtest/<cutoff>/: lear_d<W>.csv, lear_d<W>_coef.csv, sqra.csv, meta.json and
validation_summary.json (metrics on 04.-31.08.2026 only; test days are not summarised).
SQRA needs remodels: pip install --no-deps remodels tqdm (its pins on pandas/matplotlib are not needed).

Usage: python -m pipeline.lear.cutoff_backtest --cutoff D-3 [--days 2026-06-03:2026-11-30] [--jobs 4]
"""

from __future__ import annotations

import os

# One BLAS thread per worker process; otherwise workers oversubscribe the cores.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline.features import build as fb
from pipeline.features import icon_d1  # registers the D-1 cut-offs (ICON-D2, run mix)
from pipeline.lear.lear_model import rolling_point_forecast

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "results" / "cutoff_backtest"
TZ = "Europe/Berlin"
TRAIN_START = pd.Timestamp("2025-10-04")
MEMBERS = (56, 112, 364)
# Estimator: LassoLarsCV for all windows. Deviation from Eiser (experiment_manifest.py, runner.py use
# LassoCV for 364 days), decided 03.12.2026: LassoCV took > 25 min per forecast day for 364 days on one
# core vs ~7.5 min for LassoLarsCV; both fit the same LASSO objective, only the CV path differs.
LARS_START = {56: "1900-01-01", 112: "1900-01-01", 364: "1900-01-01"}
SQRA_DAYS = 60
QUANTILES = (0.025, 0.25, 0.5, 0.75, 0.975)
DEFAULT_DAYS = ("2026-06-03", "2026-11-30")  # 60 published days before validation 04.08. at D-3
VALIDATION = ("2026-08-04", "2026-08-31")  # summary only covers these days; test days stay unseen  # 60-day SQRA lead-in before validation 04.08.
# Decision 03.12.2026: temperature (t2m) and the IFS-ENS spreads removed from LEAR. LASSO selected t2m in
# 0-4 % and the spreads in 6-25 % of the per-MTU models (backtest 03.06.-30.11.2026); heating degree
# days (from t2m) stay. The NN keeps both (t2m is its only temperature input; spreads feed its quantiles).
# Decision 03.12.2026: wind enters hourly (mean of the 4 quarter-hours), as in Eiser (ICON-D2 wind is
# hourly there). The IFS steps for D-3 are 3-hourly; averaging the interpolated 15-min values to hours
# loses 0.08-0.13 % of the variance (scripts/analysis/lear_feature_redundancy.py). Radiation stays
# quarter-hourly (11 % of its variance lies within 3 h because of the solar geometry).
WIND_HOURLY = ["ws_c5_00", "ws_c5_01", "ws_c5_02", "ws_c5_03", "ws_c5_04", "ws_N1", "ws_N2", "ws_N3", "ws_O"]
PER_MTU = ["hdd", "rad_c5_00", "rad_c5_01", "rad_c5_02", "rad_c5_03", "rad_c5_04"]
DAILY: list[str] = []
# Gas (variable 18, THE gas day index of the run date - 1) enters as one daily column if enabled.
# Default follows the NN decision (04.12.2026); --gas / --no-gas override it.
LEAR_GAS = True  # 04.12.2026: quantile MLP adopted gas (reports/nn_tuning/D-3_gas.json) -> LEAR gets it too
# Wind change vs the previous delivery day (daily mean land c5 / offshore, as Config.dwind of the NN) for the
# cut-offs listed here (04.12.2026, Teja: the D-2 NN adopted dwind in round 2 -> LEAR gets the same information,
# fairness rule "same inputs"). Two daily columns; D-3 unchanged.
LEAR_DWIND = {"D-2", *icon_d1.D1}  # D-1 (06.12.2026): the D-1 NN takes the D-2 live config incl. dwind (E3)


def _rename(col: str) -> str:
    """Map feature names onto the column families scale_fold_point recognises."""
    if col.startswith("price_lag"):
        return f"price_d{col[9:]}"          # asinh(robust)
    if col.startswith("exaa_lag"):
        return f"exaa_d{col[8:]}"           # asinh(robust), like price lags (D-2 only, 03.12.2026)
    if col.startswith("ws_"):
        return f"wind_speed_{col[3:]}"      # robust
    if col.startswith("rad_"):
        return f"ssrd_{col[4:]}"            # min-max, degenerate filter
    return col                               # load_* robust, rest min-max


def daily_matrix(cutoff: str, use_week_load: bool = False, keep_days=(),
                 frame: pd.DataFrame | None = None, use_gas: bool | None = None,
                 live: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Wide daily design matrix X and price matrix Y (96 columns).

    Days with incomplete inputs or prices are dropped, except `keep_days` (live target days,
    whose prices are unknown): they are kept if X is complete, with Y = NaN.
    """
    f = (icon_d1.load_cache(cutoff, live=live) if frame is None else frame).copy()
    f["hdd"] = np.clip(15.0 - f["t2m"], 0.0, None)
    lags = [c for c in f.columns if c.startswith(("price_lag", "exaa_lag"))]  # exaa_lag only in D-2 caches
    # D-1_10/11/12 (08.12.2026): day-ahead load forecast per MTU (robust scaling via the 'load' name); exaa_lag0
    # (D-1_12) is in `lags` and scaled like a price
    per_mtu = PER_MTU + lags + [c for c in ("load_de", "load_nb") if c in f.columns]
    wide = f[per_mtu].unstack("mtu")
    wide.columns = [f"{_rename(c)}_mtu_{m}" for c, m in wide.columns]
    w = f[WIND_HOURLY].unstack("mtu")
    hourly = w.T.groupby([w.columns.get_level_values(0), (w.columns.get_level_values(1) - 1) // 4]).mean().T  # MTU 1..96
    hourly.columns = [f"{_rename(c)}_h{h:02d}" for c, h in hourly.columns]
    wide = pd.concat([wide, hourly], axis=1)
    mbx = [c for c in ("maxbex_imp", "maxbex_exp", "netpos_min", "netpos_max") if c in f.columns]
    if mbx:  # D-1_11/12: JAO values are hourly -> one column per hour (the 4 quarter-hours are identical)
        m = f[mbx].unstack("mtu")
        mh = m.T.groupby([m.columns.get_level_values(0), (m.columns.get_level_values(1) - 1) // 4]).mean().T
        mh.columns = [f"{c}_h{h:02d}" for c, h in mh.columns]
        wide = pd.concat([wide, mh], axis=1)
    day = f.groupby(level="delivery_date")
    cal = pd.DataFrame(index=wide.index)
    # Week-ahead load (D-1_08/09): one minimum and one maximum per delivery day, so two daily columns (07.12.2026,
    # Teja). As 96 per-MTU copies the 192 identical columns made LassoLarsCV crash (exact ties in lars_path).
    week = ["load_week_min", "load_week_max"] if use_week_load else []
    for c in DAILY + (["gas"] if (LEAR_GAS if use_gas is None else use_gas) else []) + week:
        cal[c] = day[c].mean()
    if cutoff in LEAR_DWIND:
        days = pd.DatetimeIndex(cal.index)
        for name, cols in (("land", [c for c in WIND_HOURLY if c.startswith("ws_c5")]),
                           ("off", ["ws_N1", "ws_N2", "ws_N3", "ws_O"])):
            wm = f[cols].mean(axis=1).groupby(level="delivery_date").mean()
            wm.index = pd.DatetimeIndex(wm.index)
            cal[f"dwind_{name}"] = wm.reindex(days).to_numpy() - wm.reindex(days - pd.Timedelta(days=1)).to_numpy()
    dow = day["dow"].first()
    for d in range(1, 7):
        cal[f"weekday_{d}"] = (dow == d).astype(float)
    cal["is_holiday"] = day["holiday"].first().astype(float)
    X = pd.concat([wide, cal], axis=1)
    Y = f["price"].unstack("mtu")
    Y.columns = range(96)
    idx = pd.DatetimeIndex(X.index).tz_localize(TZ)
    X.index, Y.index = idx, idx
    target = X.index.isin(pd.DatetimeIndex(list(keep_days)).tz_localize(TZ)) if len(keep_days) else False
    keep = X.notna().all(axis=1) & (Y.notna().all(axis=1) | target) & (X.index >= TRAIN_START.tz_localize(TZ))
    return X.loc[keep], Y.loc[keep]


def unknown_days(day: pd.Timestamp, lead: int) -> list:
    """Delivery days whose prices are not yet published at the cut-off of `day`.

    At the cut-off (12:00 on D-lead) the SDAC prices of D-lead are known (auction on the day
    before), those of D-lead+1 .. D-1 are not. They must not enter training or calibration.
    """
    return [day - pd.DateOffset(days=k) for k in range(1, lead)]


def train_range(Y: pd.DataFrame, day: pd.Timestamp, window: int, lead: int) -> tuple[float, float]:
    """Min and max realised price over the `window` training days ending at D-lead (leak-free)."""
    last = day - pd.Timedelta(days=lead)
    sel = (Y.index <= last) & (Y.index > last - pd.Timedelta(days=window))
    v = Y.loc[sel].to_numpy(float)
    return float(np.nanmin(v)), float(np.nanmax(v))


def clip_forecast(fc: pd.DataFrame, lo: float, hi: float) -> tuple[pd.DataFrame, int]:
    """Clip LEAR point forecasts to the training price range (decision 03.12.2026).

    LEAR is estimated on asinh-transformed prices; a linear extrapolation in asinh space becomes
    exponential after sinh, which produced values up to 5e15 EUR/MWh (5 of ~52,000 forecasts in the
    D-3 backtest, windows 56/112). The clip only acts on such numerical outliers.
    """
    if fc.empty or "y_pred" not in fc:
        return fc, 0
    n = int(((fc["y_pred"] < lo) | (fc["y_pred"] > hi)).sum())
    fc = fc.copy()
    fc["y_pred"] = fc["y_pred"].clip(lo, hi)
    return fc, n


def _run_chunk(args):
    X, Y, days, window, lead, *rest = args
    X_live = rest[0] if rest else None  # D-1 run mix: forecast-day row from the cut-off's own weather run
    out = []
    for day in days:
        # Drop the unpublished days and widen the window, so that exactly `window` days
        # ending at D-lead are used (rolling_point_forecast itself trains up to D-1).
        keep = ~X.index.isin(unknown_days(day, lead))
        Xd, Yd = X.loc[keep], Y.loc[keep]
        if X_live is not None:
            # Live: the training table has no row for the target yet (its 06 UTC run comes later); the
            # reindex is the identity in the backtest, where the row exists.
            Xd = Xd.copy()
            Xd.loc[day] = X_live.loc[day, Xd.columns]
            Xd = Xd.sort_index()
            Yd = Yd.reindex(Xd.index)
        res = list(rolling_point_forecast(Xd, Yd, [day], train_days=window + lead - 1,
                                          lars_start_date=pd.Timestamp(LARS_START.get(window, "2200-01-01"), tz=TZ),
                                          use_vst=True, progress=True))
        res[0], n = clip_forecast(res[0], *train_range(Y, day, window, lead))
        if n:
            print(f"  clipped {n} LEAR forecasts (window {window}, {day.date()})", flush=True)
        out.append(res)
    fc = pd.concat([o[0] for o in out])
    rt = pd.concat([o[1] for o in out])
    coef = pd.concat([o[2] for o in out])
    sel = coef[["forecast_day", "mtu", "nonzero_cols", "nonzero_vals"]].explode(["nonzero_cols", "nonzero_vals"])
    sel = sel.dropna().rename(columns={"nonzero_cols": "feature", "nonzero_vals": "coef"})
    return fc, rt, coef[["forecast_day", "mtu", "n_nonzero", "alpha"]], sel


def exaa_matrix(Y: pd.DataFrame) -> pd.DataFrame:
    """EXAA price of the delivery day per canonical MTU, aligned to Y (rows = delivery days, columns = MTU 0..95)."""
    from pipeline.features import exaa as fx
    m = fx.exaa_canonical()
    e = m.reindex(pd.DatetimeIndex(Y.index.tz_localize(None).normalize()))
    e.index = Y.index
    e.columns = Y.columns
    return e


def run_lear(cutoff: str, days: pd.DatetimeIndex, window: int, jobs: int, use_week_load: bool,
             use_gas: bool | None = None, residual_exaa: bool = False):
    """residual_exaa (D-1_12 optimisation 21.12.2026, Ziel et al. 2015): LEAR is fitted on SDAC - EXAA price of the same
    MTU and the EXAA price is added back (LASSO shrinks towards 0, i.e. towards passing the EXAA price through).
    The clip then acts on the residual range of the training window."""
    X, Y = daily_matrix(cutoff, use_week_load, use_gas=use_gas)
    E = None
    if residual_exaa:
        E = exaa_matrix(Y)
        Y = Y - E
    X_live = daily_matrix(cutoff, use_week_load, use_gas=use_gas, live=True)[0] if icon_d1.is_d1(cutoff) else None
    days = pd.DatetimeIndex([d for d in days if d in X.index and (X_live is None or d in X_live.index)])
    chunks = [days[i::jobs] for i in range(jobs)]
    with ProcessPoolExecutor(jobs) as ex:
        lead = fb.CUTOFFS[cutoff].lead_days
        parts = list(ex.map(_run_chunk, [(X, Y, c, window, lead, X_live) for c in chunks if len(c)]))
    fc = pd.concat([p[0] for p in parts]).sort_index()
    if E is not None:
        d = pd.DatetimeIndex(fc.index.get_level_values(0))
        d = d.tz_localize(TZ) if d.tz is None else d.tz_convert(TZ)
        e = E.reindex(d.normalize()).to_numpy()[np.arange(len(fc)), fc.index.get_level_values(1).to_numpy().astype(int) - 1]
        fc = fc.assign(y_pred=fc["y_pred"].to_numpy() + e, y_true=fc["y_true"].to_numpy() + e)
    rt = pd.concat([p[1] for p in parts])
    coef = pd.concat([p[2] for p in parts])
    sel = pd.concat([p[3] for p in parts])
    return fc, rt, coef, sel, X.shape


def run_sqra(members: list[pd.DataFrame], days: pd.DatetimeIndex, lead: int) -> pd.DataFrame:
    from pipeline.sqra.sqra_model import generate_sqra_forecast
    common = members[0].index
    for m in members[1:]:
        common = common.intersection(m.index)
    panel = pd.DataFrame(index=common.sort_values())
    cols = []
    for i, m in enumerate(members):
        panel[f"prediction_p{i + 1}"] = m.loc[panel.index, "y_pred"]
        cols.append(f"prediction_p{i + 1}")
    panel["y_true"] = members[0].loc[panel.index, "y_true"]
    first = panel.index.get_level_values("delivery_date").min() + pd.Timedelta(days=SQRA_DAYS + lead - 1)
    fdays = [d for d in days.tz_localize(None) if d >= first]
    if not fdays:
        return pd.DataFrame()
    dates = panel.index.get_level_values("delivery_date")
    parts = []
    for d in fdays:
        # Calibrate on the SQRA_DAYS days ending at D-lead (prices of later days unknown).
        p = panel.loc[~dates.isin(unknown_days(d, lead))]
        q, _ = generate_sqra_forecast(p, [d], SQRA_DAYS + lead - 1, QUANTILES, cols, mtu_specific=False)
        parts.append(q)
    return pd.concat(parts).sort_index()


def _pinball(y, q, tau):
    d = y - q
    return np.maximum(tau * d, (tau - 1) * d)


def validation_summary(members: dict, sqra: pd.DataFrame) -> dict:
    """Metrics on the validation days only (daily means averaged over days)."""
    a, b = (pd.Timestamp(x) for x in VALIDATION)
    out = {"days": list(VALIDATION)}

    def sel(df):
        d = pd.to_datetime(df.index.get_level_values("delivery_date"))
        return df.loc[(d >= a) & (d <= b)]

    for w, fc in members.items():
        v = sel(fc)
        e = v.y_pred - v.y_true
        out[f"lear_d{w}"] = {"n_days": int(v.index.get_level_values(0).nunique()),
                             "MAE": round(float(e.abs().mean()), 2),
                             "RMSE": round(float(np.sqrt((e ** 2).mean())), 2)}
    if not sqra.empty:
        v = sel(sqra)
        y = v.y_true.to_numpy()
        cols = [f"q{t:.3f}" for t in QUANTILES]
        pin = np.mean([_pinball(y, v[c].to_numpy(), t) for c, t in zip(cols, QUANTILES)], axis=0)
        out["sqra"] = {"n_days": int(v.index.get_level_values(0).nunique()),
                       "pinball_mean": round(float(pin.mean()), 3),
                       "MAE_median": round(float(np.abs(y - v["q0.500"]).mean()), 2),
                       "coverage_50": round(float(((y >= v["q0.250"]) & (y <= v["q0.750"])).mean()), 3),
                       "coverage_95": round(float(((y >= v["q0.025"]) & (y <= v["q0.975"])).mean()), 3),
                       "width_50": round(float((v["q0.750"] - v["q0.250"]).mean()), 2),
                       "width_95": round(float((v["q0.975"] - v["q0.025"]).mean()), 2)}
    return out


def clip_saved(cutoff: str, out: Path) -> None:
    """Apply the training-range clip to saved LEAR forecasts (raw kept as lear_d<w>_raw.csv), redo SQRA."""
    _, Y = daily_matrix(cutoff)
    lead = fb.CUTOFFS[cutoff].lead_days
    members, log = [], {}
    for w in MEMBERS:
        raw_f, f = out / f"lear_d{w}_raw.csv", out / f"lear_d{w}.csv"
        if not raw_f.exists():
            f.rename(raw_f)
        fc = pd.read_csv(raw_f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"])
        parts, n_tot = [], 0
        for day, g in fc.groupby(level=0):
            c, n = clip_forecast(g, *train_range(Y, pd.Timestamp(day).tz_localize(TZ), w, lead))
            parts.append(c)
            n_tot += n
        fc = pd.concat(parts)
        fc.to_csv(f)
        members.append(fc)
        log[w] = n_tot
    days = pd.DatetimeIndex(sorted(members[0].index.get_level_values(0).unique())).tz_localize(TZ)
    q = run_sqra(members, days, lead)
    q.to_csv(out / "sqra.csv")
    summary = validation_summary(dict(zip(MEMBERS, members)), q)
    (out / "validation_summary.json").write_text(json.dumps(summary, indent=1))
    meta = json.loads((out / "meta.json").read_text())
    meta["clip"] = {"rule": "LEAR forecast clipped to min/max price of its training window (03.12.2026)",
                    "n_clipped": log, "sqra_days": int(q.index.get_level_values(0).nunique())}
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str))
    print("CLIPPED", log, "VALIDATION SUMMARY", json.dumps(summary), flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", required=True, choices=sorted(fb.CUTOFFS))
    ap.add_argument("--days", default=":".join(DEFAULT_DAYS))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--members", default=",".join(map(str, MEMBERS)))
    ap.add_argument("--every", type=int, default=1, help="use every n-th day of --days (sampling)")
    ap.add_argument("--out-tag", default="", help="write into a subfolder, e.g. 'selection_sample'")
    ap.add_argument("--week-load", action="store_true", help="include week-ahead load (publication time unverified)")
    ap.add_argument("--gas", action=argparse.BooleanOptionalAction, default=None,
                    help="include the gas day index as a daily column (default: LEAR_GAS)")
    ap.add_argument("--clip-saved", action="store_true", help="clip saved LEAR forecasts and redo SQRA only")
    ap.add_argument("--residual-exaa", action="store_true",
                    help="fit on SDAC - EXAA price of the same MTU and add EXAA back (D-1_12, 21.12.2026)")
    a = ap.parse_args(argv)
    if a.clip_saved:
        clip_saved(a.cutoff, OUT / a.cutoff / a.out_tag if a.out_tag else OUT / a.cutoff)
        return
    start, end = a.days.split(":")
    days = pd.date_range(start, end, freq="D", tz=TZ)[::a.every]
    out = OUT / a.cutoff / a.out_tag if a.out_tag else OUT / a.cutoff
    out.mkdir(parents=True, exist_ok=True)
    gas = LEAR_GAS if a.gas is None else a.gas
    a.week_load = a.week_load or a.cutoff in icon_d1.WEEK_LOAD  # D-1_08/09 (E2, 06.12.2026)
    meta = {"cutoff": a.cutoff, "days": [start, end], "week_load": a.week_load, "gas": gas,
            "dwind": a.cutoff in LEAR_DWIND, "residual_exaa": a.residual_exaa, "members": {}}
    if (out / "meta.json").exists():  # partial rerun (e.g. --members 364): keep the other members' info
        meta["members"] = {int(k): v for k, v in json.loads((out / "meta.json").read_text()).get("members", {}).items()}
    members = []
    for w in map(int, a.members.split(",")):
        t0 = time.perf_counter()
        fc, rt, coef, sel, shape = run_lear(a.cutoff, days, w, a.jobs, a.week_load, gas, a.residual_exaa)
        fc.to_csv(out / f"lear_d{w}.csv")
        (out / f"lear_d{w}_raw.csv").unlink(missing_ok=True)  # stale raw file of an earlier run
        coef.to_csv(out / f"lear_d{w}_coef.csv", index=False)
        # Selected features and coefficients (on the scaled inputs) per day and MTU.
        sel.to_csv(out / f"lear_d{w}_selection.csv.gz", index=False)
        members.append(fc)
        meta["members"][w] = {"X_shape": list(shape), "n_days": int(fc.index.get_level_values(0).nunique()),
                              "wall_s": round(time.perf_counter() - t0, 1),
                              "cpu_s_per_day_median": round(float(rt.runtime_seconds.median()), 2),
                              "median_nonzero_coef": float(coef.n_nonzero.median())}
        print(w, meta["members"][w], flush=True)
    q = pd.DataFrame()
    if len(members) == len(MEMBERS):
        q = run_sqra(members, days, fb.CUTOFFS[a.cutoff].lead_days)
        if not q.empty:
            q.to_csv(out / "sqra.csv")
        meta["sqra_days"] = int(q.index.get_level_values(0).nunique()) if not q.empty else 0
    widths = [int(w) for w in a.members.split(",")]
    summary = validation_summary(dict(zip(widths, members)), q)
    (out / "validation_summary.json").write_text(json.dumps(summary, indent=1))
    print("VALIDATION SUMMARY", json.dumps(summary), flush=True)
    meta["feature_commit"] = fb._git_commit()
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str))


if __name__ == "__main__":
    main()
