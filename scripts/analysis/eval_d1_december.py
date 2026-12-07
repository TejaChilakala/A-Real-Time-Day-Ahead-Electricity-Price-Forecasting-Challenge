"""D-1: December 2026 performance per cut-off before going live (descriptive, n <= 6, 07.12.2026).

Inputs: results/nn_backtest/<cutoff>/{dec/mlp.csv, point/dec/mlp_point.csv} (NN, days 01.-06.12.),
results/cutoff_backtest/<cutoff>/{lear_d56,lear_d112,lear_d364,sqra}.csv. Models as they would be submitted:
point NN, SQRA median, LEAR mean of 3 windows, point ensemble (mean of point NN and SQRA median); quantile NN, SQRA,
quantile ensemble (quantile-wise mean, sorted). Benchmark: naive d-1 (price of the last published day, same MTU;
for D-1 that is delivery day - 1, available at every D-1 cut-off).
Per day: RMSE, bias (mean forecast - actual), pinball; over the period: means, coverage 50/95 %, width.
Only days present for every model are compared. No tests: n is too small for any inference.
Output: reports/d1_backtest/december.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from nn_d2_variants import _daily, _read  # noqa: E402

from pipeline.nn.backtest import period_summary  # noqa: E402
from pipeline.operational.live_cutoff import ensemble  # noqa: E402

CB, NB = REPO / "results" / "cutoff_backtest", REPO / "results" / "nn_backtest"
OUT = REPO / "reports" / "d1_backtest" / "december.json"
CUTOFFS = ["D-1_07", "D-1_08", "D-1_09"]
START = pd.Timestamp("2026-12-01")


def _days(*frames) -> list:
    s = set.intersection(*(set(f.index.get_level_values(0)) for f in frames))
    return sorted(d for d in s if d >= START)


def _cut(d: pd.DataFrame, days) -> pd.DataFrame:
    return d[d.index.get_level_values(0).isin(days)]


def _naive(ref: pd.DataFrame) -> pd.DataFrame:
    """Naive d-1 from realised prices: y_true of the previous day, same MTU (realised prices taken from all files)."""
    y = ref["y_true"]
    prev = y.copy()
    prev.index = pd.MultiIndex.from_arrays([y.index.get_level_values(0) + pd.Timedelta(days=1),
                                            y.index.get_level_values(1)], names=y.index.names)
    return pd.DataFrame({"y_pred": prev.reindex(y.index), "y_true": y}).dropna()


def evaluate(c: str) -> dict | None:
    f_pn, f_qn = NB / c / "point" / "dec" / "mlp_point.csv", NB / c / "dec" / "mlp.csv"
    if not (f_pn.exists() and f_qn.exists() and (CB / c / "sqra.csv").exists()):
        return None
    pn, qn, sq = _read(f_pn), _read(f_qn), _read(CB / c / "sqra.csv")
    lear = {w: _read(CB / c / f"lear_d{w}.csv") for w in (56, 112, 364)}
    # realised prices incl. 30.11. for the naive forecast on 01.12.
    ref = pd.concat([x[["y_true"]] for x in (*lear.values(), pn)])
    ref = ref[~ref.index.duplicated()].sort_index()
    naive = _naive(ref)
    days = _days(pn, qn, sq, naive, *lear.values())
    if not days:
        return None
    pn, qn, sq, naive = (_cut(x, days) for x in (pn, qn, sq, naive))
    lear = {w: _cut(x, days) for w, x in lear.items()}
    sq_med = sq[["q0.500", "y_true"]].rename(columns={"q0.500": "y_pred"})
    point = {"nn_point": pn, "sqra_median": sq_med,
             "lear_mean3": lear[56].assign(y_pred=sum(x["y_pred"] for x in lear.values()) / 3),
             "ensemble_point": pn.assign(y_pred=(pn["y_pred"] + sq_med["y_pred"].reindex(pn.index)) / 2),
             "naive_d1": naive}
    quant = {"nn_quantile": qn, "sqra": sq, "ensemble_quantile": ensemble(sq, qn)}
    per_day = {}
    for k, v in point.items():
        rmse = _daily("point", v)
        bias = (v["y_pred"] - v["y_true"]).groupby(level=0).mean()
        per_day[k] = {str(d.date()): {"rmse": round(float(rmse[d]), 2), "bias": round(float(bias[d]), 2)}
                      for d in rmse.index}
    for k, v in quant.items():
        pin = _daily("quantile", v)
        per_day[k] = {str(d.date()): {"pinball": round(float(pin[d]), 3)} for d in pin.index}
    price = ref["y_true"].groupby(level=0).agg(["mean", "min", "max", "std"])
    return {"days": [str(d.date()) for d in days], "n_days": len(days),
            "price": {str(d.date()): {k: round(float(price.loc[d, k]), 1) for k in price.columns} for d in days},
            "point": {k: {**period_summary(v),
                          "bias": round(float((v["y_pred"] - v["y_true"]).mean()), 2)} for k, v in point.items()},
            "quantile": {k: period_summary(v) for k, v in quant.items()},
            "per_day": per_day}


def main() -> None:
    res = {"source": "scripts/analysis/eval_d1_december.py",
           "note": "descriptive, n <= 6; SQRA/LEAR December days are true out-of-sample backtest days, "
                   "NN configuration copied from D-2 (E3)"}
    for c in CUTOFFS:
        r = evaluate(c)
        if r:
            res[c] = r
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps({c: {"n": r["n_days"], "point": {k: (v["RMSE_daily_mean"] if "RMSE_daily_mean" in v else v)
                                                       for k, v in r["point"].items()},
                          "quantile": r["quantile"]} for c, r in res.items() if isinstance(r, dict)}, indent=1))


if __name__ == "__main__":
    main()
