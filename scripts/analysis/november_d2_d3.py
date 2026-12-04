"""November 2026 (01.-30.11., part of the seen autumn) for all D-3 / D-2 models with forecasts there (descriptive).

Point (RMSE per day, mean over days; also MAE and bias = mean(true - forecast)):
    D-2 point MLP V0..V3 (results/nn_backtest/D-2/point/variants), D-2 LEAR 56/112 (results/cutoff_backtest/D-2/v2,
    computed only for the SQRA calibration days 07.10.-03.12.), D-3 point MLP (point/gas_test/start = D-3 live),
    D-3 SQRA median (results/cutoff_backtest/D-3/v2), D-3 point ensemble P1 (mean of both, D-3 live), naive d-7.
Quantile (pinball per day, coverage and width of the 50/95 % intervals):
    D-2 quantile MLP V0..V3, D-3 quantile MLP (gas_test/G1_gas = D-3 live), D-3 SQRA, D-3 ensemble (quantile-wise
    mean of both, sorted).
Weekly table: RMSE per day of the main models per week (Mon-Sun) in November.
No tests, no selection: November is not a pre-specified evaluation period.
Output: reports/nn_tuning/november_d2_d3.json

Usage (repository root): python scripts/analysis/november_d2_d3.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from nn_d2_variants import _daily, _file, _read, run_dir  # noqa: E402
from pipeline.features import build as fb  # noqa: E402
from pipeline.nn.backtest import QCOLS, period_summary  # noqa: E402

START, END = "2026-11-01", "2026-11-30"
NN, CB = REPO / "results" / "nn_backtest", REPO / "results" / "cutoff_backtest"


def nov(d: pd.DataFrame) -> pd.DataFrame:
    days = d.index.get_level_values(0)
    return d[(days >= START) & (days <= END)]


def point_stats(p: pd.Series, y: pd.Series) -> dict:
    e = (y - p).dropna()
    daily = (e ** 2).groupby(level=0).mean() ** 0.5
    return {"n_days": int(len(daily)), "RMSE_daily_mean": round(float(daily.mean()), 2),
            "MAE": round(float(e.abs().mean()), 2), "bias_true_minus_pred": round(float(e.mean()), 2)}


def main() -> None:
    y = nov(_read(_file("point", run_dir("point", "V0"))))["y_true"]
    pts = {f"D-2 Punkt-NN {v}": nov(_read(_file("point", run_dir("point", v))))["y_pred"] for v in ("V0", "V1", "V2", "V3")}
    for w in (56, 112):
        pts[f"D-2 LEAR {w}"] = nov(_read(CB / "D-2" / "v2" / f"lear_d{w}.csv"))["y_pred"]
    d3p = nov(_read(_file("point", NN / "D-3" / "point/gas_test/start")))["y_pred"]
    sq3 = nov(_read(CB / "D-3" / "v2" / "sqra.csv"))
    pts["D-3 Punkt-NN (live)"] = d3p
    pts["D-3 SQRA-Median"] = sq3["q0.500"]
    pts["D-3 Ensemble P1 (live)"] = (d3p + sq3["q0.500"].reindex(d3p.index)) / 2
    lag7 = fb.load_cache("D-3", check_inputs=False)["price_lag7"]
    lag7.index = pd.MultiIndex.from_arrays([pd.DatetimeIndex(lag7.index.get_level_values(0)),
                                            lag7.index.get_level_values(1)], names=["delivery_date", "mtu"])
    pts["naiv d-7"] = lag7.reindex(y.index)
    common = sorted(set.intersection(*(set(s.dropna().index.get_level_values(0)) for s in pts.values())))
    idx = y.index[y.index.get_level_values(0).isin(common)]
    point = {k: point_stats(s.reindex(idx), y.reindex(idx)) for k, s in pts.items()}

    qs = {f"D-2 Quantil-NN {v}": nov(_read(_file("quantile", run_dir("quantile", v)))) for v in ("V0", "V1", "V2", "V3")}
    qs["D-3 Quantil-NN (live)"] = nov(_read(_file("quantile", NN / "D-3" / "gas_test/G1_gas")))
    qs["D-3 SQRA"] = sq3
    e = (qs["D-3 SQRA"][QCOLS] + qs["D-3 Quantil-NN (live)"].reindex(sq3.index)[QCOLS]) / 2
    e[QCOLS] = np.sort(e[QCOLS].to_numpy(), axis=1)
    qs["D-3 Ensemble (live)"] = e.assign(y_true=sq3["y_true"])
    qcommon = sorted(set.intersection(*(set(q.index.get_level_values(0)) for q in qs.values())))
    quant = {k: period_summary(q[q.index.get_level_values(0).isin(qcommon)]) for k, q in qs.items()}

    weekly = {}
    for k in ("D-2 Punkt-NN V0", "D-2 Punkt-NN V1", "D-3 Punkt-NN (live)", "D-3 SQRA-Median", "D-3 Ensemble P1 (live)",
              "naiv d-7"):
        e2 = ((y.reindex(idx) - pts[k].reindex(idx)) ** 2).groupby(level=0).mean() ** 0.5
        wk = e2.groupby(pd.DatetimeIndex(e2.index).to_period("W-SUN")).mean()
        weekly[k] = {str(p.start_time.date()): round(float(v), 1) for p, v in wk.items()}
    out = {"period": [START, END], "note": __doc__.split("Usage")[0].strip(), "n_days_point": len(common),
           "n_days_quantile": len(qcommon), "mean_price": round(float(y.reindex(idx).mean()), 1),
           "point": point, "quantile": quant, "weekly_rmse": weekly}
    f = REPO / "reports" / "nn_tuning" / "november_d2_d3.json"
    f.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps({k: out[k] for k in ("n_days_point", "n_days_quantile", "mean_price")}))
    for k, v in sorted(point.items(), key=lambda x: x[1]["RMSE_daily_mean"]):
        print(f"{k:28s} RMSE {v['RMSE_daily_mean']:6.2f}  MAE {v['MAE']:6.2f}  bias {v['bias_true_minus_pred']:6.2f}")
    for k, v in sorted(quant.items(), key=lambda x: x[1]["pinball_mean"]):
        print(f"{k:28s} pinball {v['pinball_mean']:6.2f}  cov50 {v['coverage_50']:.3f} cov95 {v['coverage_95']:.3f}"
              f"  width50 {v['width_50']:6.1f} width95 {v['width_95']:6.1f}")
    print(json.dumps(weekly, indent=0, ensure_ascii=False))


if __name__ == "__main__":
    main()
