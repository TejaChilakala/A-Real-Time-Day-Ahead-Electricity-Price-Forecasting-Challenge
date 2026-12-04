"""Diagnosis (descriptive, already-seen test days): why the point MLP misses the price level in November 2026.

Reruns the point MLP with its final configuration on 01.-30.11.2026 (fits.csv now logs the bias shift per day and
seed) and checks that the forecasts reproduce results/nn_backtest/D-3/point/final. No model choice.
Questions:
  1. bias shift: value per day (mean over 5 seeds) and the forecast without it (= forecast - shift);
  2. persistence: slope of the daily-mean forecast on the d-3 level vs. slope of the realised daily mean.
Output: reports/nn_tuning/point_nov_diagnosis.json, point_nov_diagnosis_daily.csv
Run (Mac): python scripts/analysis/nn_point_nov_diagnosis.py 9
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
DAYS = "2026-11-01:2026-11-30"
TAG = "point/diag_nov"


def _read(f):
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def main(jobs: int = 4) -> None:
    sys.path.insert(0, str(REPO))
    from pipeline.features import build as fb

    cfg = json.loads((REPO / "reports" / "nn_tuning" / "D-3_point.json").read_text())["final_config"]
    out = REPO / "results" / "nn_backtest" / "D-3" / TAG
    if not (out / "fits.csv").exists():
        subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", "D-3", "--days", DAYS,
                               "--jobs", str(jobs), "--config", json.dumps(cfg), "--out-tag", TAG], cwd=REPO)
    p = _read(out / "mlp_point.csv")
    ref = _read(REPO / "results" / "nn_backtest" / "D-3" / "point" / "final" / "mlp_point.csv").reindex(p.index)
    shift = pd.read_csv(out / "fits.csv", parse_dates=["delivery_date"]).groupby("delivery_date")["shift"].agg(["mean", "std"])
    price = fb.load_cache("D-3")["price"].groupby(level=0).mean()
    price.index = pd.DatetimeIndex(price.index)
    d = pd.DataFrame({"y": p["y_true"].groupby(level=0).mean(), "nn": p["y_pred"].groupby(level=0).mean()})
    d["shift"], d["shift_sd_seeds"] = shift["mean"].reindex(d.index), shift["std"].reindex(d.index)
    d["nn_noshift"] = d["nn"] - d["shift"]
    d["level_d3"] = price.reindex(d.index - pd.Timedelta(days=3)).to_numpy()
    se = (p["y_true"] - p["y_pred"]) ** 2
    se0 = (p["y_true"] - (p["y_pred"] - d["shift"].reindex(p.index.get_level_values(0)).to_numpy())) ** 2
    d["rmse"], d["rmse_noshift"] = se.groupby(level=0).mean() ** 0.5, se0.groupby(level=0).mean() ** 0.5
    slope = lambda a, b: round(float(np.polyfit(d[a], d[b], 1)[0]), 3)  # noqa: E731
    res = {"days": DAYS, "n_days": len(d), "config": cfg,
           "reproduces_final_max_abs_diff": round(float((p["y_pred"] - ref["y_pred"]).abs().max()), 6),
           "shift_mean": round(float(d["shift"].mean()), 2), "shift_min_max": [round(float(d["shift"].min()), 2), round(float(d["shift"].max()), 2)],
           "bias_daymean_with_shift": round(float((d.y - d.nn).mean()), 2),
           "bias_daymean_without_shift": round(float((d.y - d.nn_noshift).mean()), 2),
           "rmse_per_day_with_shift": round(float(d.rmse.mean()), 3),
           "rmse_per_day_without_shift": round(float(d.rmse_noshift.mean()), 3),
           "slope_on_level_d3": {"realised": slope("level_d3", "y"), "nn": slope("level_d3", "nn"),
                                 "nn_noshift": slope("level_d3", "nn_noshift")}}
    d.round(2).to_csv(REPO / "reports" / "nn_tuning" / "point_nov_diagnosis_daily.csv")
    (REPO / "reports" / "nn_tuning" / "point_nov_diagnosis.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
