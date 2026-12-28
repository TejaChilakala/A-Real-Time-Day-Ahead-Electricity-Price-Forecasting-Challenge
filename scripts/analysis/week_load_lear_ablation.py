"""LEAR with / without the two week-ahead load columns (check before rule R1 goes live, 28.12.2026).

Both arms on the same machine and days: every STEP-th delivery day from 01.10. to 27.12.2026 with a published week-ahead
load, windows 56 and 112 (364 left out: its fits take most of the time), same training days in both arms.
Descriptive; unit = day; loss = RMSE per day of the mean of the windows, paired t test.

Usage: python -m scripts.analysis.week_load_lear_ablation [--cutoff D-1_09] [--step 4] [--jobs 4]
  -> reports/d1_backtest/week_load_lear_ablation_<cutoff>.json
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd
from scipy import stats

from pipeline.lear import cutoff_backtest as cb

REPORTS = Path(__file__).resolve().parents[2] / "reports" / "d1_backtest"
WEEK = ["load_week_min", "load_week_max"]


def job(args):
    import warnings
    from sklearn.exceptions import ConvergenceWarning
    X, Y, X_live, day, w, arm = args
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        fc, *_ = cb._run_chunk((X, Y, [day], w, 1, X_live))
    return fc.assign(window=w, arm=arm)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", default="D-1_09")
    ap.add_argument("--step", type=int, default=4)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--windows", type=int, nargs="+", default=[56, 112])
    a = ap.parse_args()
    t0 = time.perf_counter()
    X, Y = cb.daily_matrix(a.cutoff, True)
    X_live = cb.daily_matrix(a.cutoff, True, live=True)[0]
    days = [d for d in pd.date_range("2026-10-01", "2026-12-27", tz=cb.TZ, freq=f"{a.step}D")
            if d in X.index and d in X_live.index]
    arms = {"with": (X, X_live), "without": (X.drop(columns=WEEK), X_live.drop(columns=WEEK))}
    tasks = [(x, Y, xl, d, w, arm) for d in days for w in a.windows for arm, (x, xl) in arms.items()]
    with ProcessPoolExecutor(a.jobs) as ex:
        r = pd.concat(ex.map(job, tasks)).reset_index()
    m = r.groupby(["arm", "delivery_date", "mtu"])[["y_pred", "y_true"]].mean()
    loss = (((m.y_true - m.y_pred) ** 2).groupby(level=[0, 1]).mean() ** 0.5).unstack(0)
    d = loss["without"] - loss["with"]
    half = float(stats.t.ppf(0.975, len(d) - 1) * d.std() / len(d) ** 0.5)
    base = float(loss["with"].mean())
    diff = (m.y_pred["with"] - m.y_pred["without"]).abs()
    res = {"cutoff": a.cutoff, "windows": a.windows, "n_days": len(d), "days": [str(x.date()) for x in loss.index],
           "rmse_with": round(base, 2), "rmse_without": round(float(loss["without"].mean()), 2),
           "change_without_pct": round(100 * float(d.mean()) / base, 2),
           "ci95_pct": [round(100 * (float(d.mean()) + z * half) / base, 2) for z in (-1, 1)],
           "t_p": round(float(stats.ttest_1samp(d, 0).pvalue), 4), "days_without_better": int((d < 0).sum()),
           "mean_abs_forecast_difference": round(float(diff.mean()), 2), "runtime_s": round(time.perf_counter() - t0)}
    (REPORTS / f"week_load_lear_ablation_{a.cutoff}.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "days"}, indent=1))


if __name__ == "__main__":
    main()
