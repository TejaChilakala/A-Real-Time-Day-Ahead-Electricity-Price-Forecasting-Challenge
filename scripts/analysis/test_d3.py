"""One-off evaluation of the D-3 backtest test period 01.09.-30.11.2026 (decided 03.12.2026, run once).

Point (primary, Arena point challenge scored by RMSE):
  models: point MLP (results/nn_backtest/D-3/point/final), SQRA median (results/cutoff_backtest/D-3),
          naive d-7 (price of the same MTU seven days earlier)
  metric: RMSE per day (mean of daily RMSEs); also pooled RMSE, MAE, bias
  tests (pre-specified, Holm over the three): point MLP vs SQRA median (two-sided),
          point MLP vs naive and SQRA median vs naive (one-sided, model better than naive);
          multivariate Giacomini-White on the daily mean squared error (evaluation.evaluation_core.GW_loss)
Quantiles (secondary):
  models: quantile MLP (results/nn_backtest/D-3/final), SQRA; ensemble (quantile-wise mean) as table row only
  metric: pinball per day, coverage and width of the 50 % / 95 % intervals
  test: quantile MLP vs SQRA (two-sided GW on daily pinball)

Output: reports/test_d3/summary.json, point_daily.csv, quantile_daily.csv
Options (04.12.2026): --lear <dir> (default results/cutoff_backtest/D-3 = v1), --out <dir>, e.g.
    python scripts/analysis/test_d3.py --lear results/cutoff_backtest/D-3/v2 --out reports/test_d3_v2
"""

from __future__ import annotations

import json
from pathlib import Path

import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evaluation.evaluation_core import GW_loss  # noqa: E402
from pipeline.nn.backtest import QCOLS, period_summary, point_summary
from pipeline.nn.features import compact_frame
from pipeline.nn.model import QUANTILES

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "reports" / "test_d3"  # v1 (with t2m/ENS in LEAR) kept in reports/test_d3_v1
START, END = "2026-09-01", "2026-11-30"


def _read(f) -> pd.DataFrame:
    d = pd.read_csv(REPO / f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"])
    days = d.index.get_level_values(0)
    return d[(days >= START) & (days <= END)].sort_index()


def _matrix(s: pd.Series) -> np.ndarray:
    return s.unstack("mtu").to_numpy(float)


def gw_two_sided(l1: np.ndarray, l2: np.ndarray) -> float:
    return float(min(1.0, 2 * min(GW_loss(l1, l2), GW_loss(l2, l1))))


def holm(p: dict) -> dict:
    keys = sorted(p, key=p.get)
    m, adj, run = len(keys), {}, 0.0
    for i, k in enumerate(keys):
        run = max(run, min(1.0, (m - i) * p[k]))
        adj[k] = run
    return adj


def pinball_matrix(q: pd.DataFrame) -> np.ndarray:
    y = q["y_true"].to_numpy()
    pin = np.mean([np.maximum(t * (y - q[c]), (t - 1) * (y - q[c])) for c, t in zip(QCOLS, QUANTILES)], axis=0)
    return _matrix(pd.Series(pin, index=q.index))


def main() -> None:
    import argparse
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--lear", default="results/cutoff_backtest/D-3")
    ap.add_argument("--out", default=str(OUT.relative_to(REPO)))
    a = ap.parse_args()
    OUT = REPO / a.out
    OUT.mkdir(parents=True, exist_ok=True)
    nn_p = _read("results/nn_backtest/D-3/point/final/mlp_point.csv")
    sqra = _read(f"{a.lear}/sqra.csv")
    nn_q = _read("results/nn_backtest/D-3/final/mlp.csv")
    idx = nn_p.index.intersection(sqra.index).intersection(nn_q.index)
    days = idx.get_level_values(0).unique()
    idx = idx[idx.get_level_values(0).isin([d for d in days if (idx.get_level_values(0) == d).sum() == 96])]
    nn_p, sqra, nn_q = nn_p.loc[idx], sqra.loc[idx], nn_q.loc[idx]
    assert np.allclose(nn_p["y_true"], sqra["y_true"]) and np.allclose(nn_q["y_true"], sqra["y_true"])

    f = compact_frame("D-3")
    naive = f["price_lag7"]
    naive.index = pd.MultiIndex.from_arrays([pd.DatetimeIndex(naive.index.get_level_values(0)),
                                             naive.index.get_level_values(1)], names=["delivery_date", "mtu"])
    points = {"point_mlp": nn_p["y_pred"], "sqra_median": sqra["q0.500"], "naive_d7": naive.reindex(idx)}
    y = sqra["y_true"]
    point_tab = {k: point_summary(pd.DataFrame({"y_pred": v, "y_true": y})) for k, v in points.items()}
    se = {k: _matrix((y - v) ** 2) for k, v in points.items()}
    p_raw = {"point_mlp vs sqra_median (two-sided)": gw_two_sided(se["point_mlp"], se["sqra_median"]),
             "point_mlp better than naive_d7": GW_loss(se["naive_d7"], se["point_mlp"]),
             "sqra_median better than naive_d7": GW_loss(se["naive_d7"], se["sqra_median"])}
    p_holm = holm(p_raw)
    daily_rmse = pd.DataFrame({k: np.sqrt(v.mean(axis=1)) for k, v in se.items()}, index=days[:len(se["point_mlp"])])
    daily_rmse.to_csv(OUT / "point_daily.csv")
    d = daily_rmse["point_mlp"] - daily_rmse["sqra_median"]

    ens = sqra[QCOLS].add(nn_q[QCOLS]).div(2)
    ens[QCOLS] = np.sort(ens.to_numpy(), axis=1)
    ens["y_true"] = y
    quant = {"quantile_mlp": nn_q, "sqra": sqra, "ensemble": ens}
    quant_tab = {k: period_summary(v[QCOLS + ["y_true"]]) for k, v in quant.items()}
    pin = {k: pinball_matrix(v) for k, v in quant.items()}
    pd.DataFrame({k: v.mean(axis=1) for k, v in pin.items()}, index=daily_rmse.index).to_csv(OUT / "quantile_daily.csv")
    p_q = gw_two_sided(pin["quantile_mlp"], pin["sqra"])

    summary = {"period": [START, END], "n_days": int(len(daily_rmse)),
               "point": point_tab, "point_tests_gw_raw": p_raw, "point_tests_gw_holm": p_holm,
               "point_mlp_minus_sqra_daily_rmse": {"mean": round(float(d.mean()), 3),
                                                  "days_mlp_better": int((d < 0).sum())},
               "quantile": quant_tab, "quantile_mlp_vs_sqra_gw_two_sided": p_q}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
