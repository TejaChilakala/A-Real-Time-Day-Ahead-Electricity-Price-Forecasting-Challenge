"""P1: point forecast = mean of point MLP and SQRA median (LEAR v2 + gas), D-3 (decided 04.12.2026).

Rule fixed before running: the average is used for the point submission if, against the better of the two
single models on each day set, (tuning gain >= 2 % and test gain >= -2 %) or (test gain >= 2 % and tuning
gain >= -2 %). Criterion RMSE per day. Tuning days = 04.08.-31.08.2026 (n = 28, first days with SQRA v2;
the point MLP has 05.06.-31.08.), test 01.09.-30.11.2026 (n = 91, already seen). Paired tests on daily MSE.
Inputs: results/nn_backtest/D-3/point/gas_{tune,test}/start/mlp_point.csv, results/cutoff_backtest/D-3/v2/sqra.csv
Output: reports/test_d3_v2/point_ensemble.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from evaluation.evaluation_core import GW_loss  # noqa: E402


def _r(f):
    return pd.read_csv(REPO / f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def main():
    q = _r("results/cutoff_backtest/D-3/v2/sqra.csv")
    out = {"rule": __doc__.split("Inputs:")[0].strip()}
    for s in ("tune", "test"):
        n = _r(f"results/nn_backtest/D-3/point/gas_{s}/start/mlp_point.csv")
        idx = n.index.intersection(q.index)
        y = n.loc[idx, "y_true"]
        f = {"nn": n.loc[idx, "y_pred"], "sqra": q.loc[idx, "q0.500"]}
        f["mean"] = (f["nn"] + f["sqra"]) / 2
        mse = {k: ((y - v) ** 2).groupby(level=0).mean() for k, v in f.items()}
        rmse = {k: float((v ** 0.5).mean()) for k, v in mse.items()}
        best = min(("nn", "sqra"), key=rmse.get)
        a, b = mse[best].to_numpy()[:, None], mse["mean"].to_numpy()[:, None]
        out[s] = {"n_days": int(len(mse["mean"])), "rmse_per_day": {k: round(v, 3) for k, v in rmse.items()},
                  "best_single": best, "gain_vs_best": round(1 - rmse["mean"] / rmse[best], 4),
                  "gain_vs_nn": round(1 - rmse["mean"] / rmse["nn"], 4),
                  "gw_two_sided_p": round(float(min(1, 2 * min(GW_loss(a, b), GW_loss(b, a)))), 4),
                  "t_test_p_rmse": round(float(stats.ttest_rel(mse[best] ** 0.5, mse["mean"] ** 0.5).pvalue), 4),
                  "days_mean_better": int((mse["mean"] < mse[best]).sum())}
    gt, gs = out["tune"]["gain_vs_best"], out["test"]["gain_vs_best"]
    out["adopt"] = bool((gt >= 0.02 and gs >= -0.02) or (gs >= 0.02 and gt >= -0.02))
    (REPO / "reports" / "test_d3_v2" / "point_ensemble.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1)[:2000])


if __name__ == "__main__":
    main()
