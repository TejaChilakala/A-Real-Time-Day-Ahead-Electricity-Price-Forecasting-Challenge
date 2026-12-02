"""LEAR/SQRA backtest for the D-3 and D-2 cut-offs on the feature cache (pipeline/features).

Design (fixed before running, see CLAUDE.md / Notion "Umsetzung D-3/D-2"):
- Daily wide design matrix: every 15-min feature becomes 96 columns (one per canonical MTU),
  as in Eiser's LEAR; IFS-ENS spreads enter as daily means (3 columns); weekday dummies, holiday.
- LEAR: one LassoLarsCV per MTU, robust scaling + asinh (reused from pipeline.lear.lear_model),
  window = all days since TRAIN_START up to the day before the forecast day, capped at the member length.
- SQRA members: LEAR with windows 56, 112 and 364 days (as Eiser's EXAA-only SQRA); pooled SQRA,
  60-day calibration window, Arena quantiles.
- Days with missing inputs are dropped from training (only week load is ever missing).

Usage: python -m pipeline.lear.cutoff_backtest --cutoff D-3 [--days 2026-06-05:2026-11-30] [--jobs 4]
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline.features import build as fb
from pipeline.lear.lear_model import rolling_point_forecast

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "results" / "cutoff_backtest"
TZ = "Europe/Berlin"
TRAIN_START = pd.Timestamp("2025-10-04")
MEMBERS = (56, 112, 364)
SQRA_DAYS = 60
QUANTILES = (0.025, 0.25, 0.5, 0.75, 0.975)
DEFAULT_DAYS = ("2026-06-05", "2026-11-30")  # 60-day SQRA lead-in before validation 04.08.
PER_MTU = ["ws_c5_00", "ws_c5_01", "ws_c5_02", "ws_c5_03", "ws_c5_04", "ws_N1", "ws_N2", "ws_N3", "ws_O",
           "t2m", "hdd", "rad_c5_00", "rad_c5_01", "rad_c5_02", "rad_c5_03", "rad_c5_04"]
DAILY = ["ens_sd_ws_land", "ens_sd_ws_off", "ens_rel_sd_rad"]


def _rename(col: str) -> str:
    """Map feature names onto the column families scale_fold_point recognises."""
    if col.startswith("price_lag"):
        return f"price_d{col[9:]}"          # asinh(robust)
    if col.startswith("ws_"):
        return f"wind_speed_{col[3:]}"      # robust
    if col.startswith("rad_"):
        return f"ssrd_{col[4:]}"            # min-max, degenerate filter
    return col                               # load_* robust, rest min-max


def daily_matrix(cutoff: str, use_week_load: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    f = fb.load_cache(cutoff).copy()
    f["hdd"] = np.clip(15.0 - f["t2m"], 0.0, None)
    lags = [c for c in f.columns if c.startswith("price_lag")]
    per_mtu = PER_MTU + lags + (["load_week_min", "load_week_max"] if use_week_load else [])
    wide = f[per_mtu].unstack("mtu")
    wide.columns = [f"{_rename(c)}_mtu_{m}" for c, m in wide.columns]
    day = f.groupby(level="delivery_date")
    cal = pd.DataFrame(index=wide.index)
    for c in DAILY:
        cal[c] = day[c].mean()
    dow = day["dow"].first()
    for d in range(1, 7):
        cal[f"weekday_{d}"] = (dow == d).astype(float)
    cal["is_holiday"] = day["holiday"].first().astype(float)
    X = pd.concat([wide, cal], axis=1)
    Y = f["price"].unstack("mtu")
    Y.columns = range(96)
    idx = pd.DatetimeIndex(X.index).tz_localize(TZ)
    X.index, Y.index = idx, idx
    keep = X.notna().all(axis=1) & Y.notna().all(axis=1) & (X.index >= TRAIN_START.tz_localize(TZ))
    return X.loc[keep], Y.loc[keep]


def _run_chunk(args):
    X, Y, days, window = args
    fc, rt, coef, *_ = rolling_point_forecast(X, Y, days, train_days=window,
                                              lars_start_date=pd.Timestamp("1900-01-01", tz=TZ),
                                              use_vst=True, progress=False)
    return fc, rt, coef[["forecast_day", "mtu", "n_nonzero", "alpha"]]


def run_lear(cutoff: str, days: pd.DatetimeIndex, window: int, jobs: int, use_week_load: bool):
    X, Y = daily_matrix(cutoff, use_week_load)
    days = pd.DatetimeIndex([d for d in days if d in X.index])
    chunks = [days[i::jobs] for i in range(jobs)]
    with ProcessPoolExecutor(jobs) as ex:
        parts = list(ex.map(_run_chunk, [(X, Y, c, window) for c in chunks if len(c)]))
    fc = pd.concat([p[0] for p in parts]).sort_index()
    rt = pd.concat([p[1] for p in parts])
    coef = pd.concat([p[2] for p in parts])
    return fc, rt, coef, X.shape


def run_sqra(members: list[pd.DataFrame], days: pd.DatetimeIndex) -> pd.DataFrame:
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
    first = panel.index.get_level_values("delivery_date").min() + pd.Timedelta(days=SQRA_DAYS)
    fdays = [d for d in days.tz_localize(None) if d >= first]
    q, _ = generate_sqra_forecast(panel, fdays, SQRA_DAYS, QUANTILES, cols, mtu_specific=False)
    return q


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", required=True, choices=sorted(fb.CUTOFFS))
    ap.add_argument("--days", default=":".join(DEFAULT_DAYS))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--members", default=",".join(map(str, MEMBERS)))
    ap.add_argument("--week-load", action="store_true", help="include week-ahead load (publication time unverified)")
    a = ap.parse_args(argv)
    start, end = a.days.split(":")
    days = pd.date_range(start, end, freq="D", tz=TZ)
    out = OUT / a.cutoff
    out.mkdir(parents=True, exist_ok=True)
    meta = {"cutoff": a.cutoff, "days": [start, end], "week_load": a.week_load, "members": {}}
    members = []
    for w in map(int, a.members.split(",")):
        t0 = time.perf_counter()
        fc, rt, coef, shape = run_lear(a.cutoff, days, w, a.jobs, a.week_load)
        fc.to_csv(out / f"lear_d{w}.csv")
        coef.to_csv(out / f"lear_d{w}_coef.csv", index=False)
        members.append(fc)
        meta["members"][w] = {"X_shape": list(shape), "n_days": int(fc.index.get_level_values(0).nunique()),
                              "wall_s": round(time.perf_counter() - t0, 1),
                              "cpu_s_per_day_median": round(float(rt.runtime_seconds.median()), 2),
                              "median_nonzero_coef": float(coef.n_nonzero.median())}
        print(w, meta["members"][w], flush=True)
    if len(members) == len(MEMBERS):
        q = run_sqra(members, days)
        q.to_csv(out / "sqra.csv")
        meta["sqra_days"] = int(q.index.get_level_values(0).nunique())
    meta["feature_commit"] = fb._git_commit()
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str))


if __name__ == "__main__":
    main()
