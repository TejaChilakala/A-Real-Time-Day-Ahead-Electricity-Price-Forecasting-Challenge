"""Why gas helps the quantile MLP on the test days but not the point MLP (descriptive, no model choice).

Reads the runs of nn_gas_tuning.py (start vs. G1 gas) on tuning and test days.
Per month: score, daily-mean bias (true - pred), share of MSE from the daily-mean error;
per day: improvement vs. 7-day gas change and price level.
Output: reports/nn_tuning/gas_explain.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from pipeline.features import build as fb  # noqa: E402
from pipeline.nn.backtest import QCOLS  # noqa: E402
from pipeline.nn.model import QUANTILES  # noqa: E402

B = REPO / "results" / "nn_backtest" / "D-3"


def _read(f):
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def _pin(d):
    y = d["y_true"].to_numpy()
    p = np.mean([np.maximum(t * (y - d[c]), (t - 1) * (y - d[c])) for c, t in zip(QCOLS, QUANTILES)], axis=0)
    return pd.Series(p, index=d.index).groupby(level=0).mean()


def main():
    g = fb.gas_features(pd.date_range("2026-06-01", "2026-11-30"), 3, log=lambda *_: None)
    g.index = pd.date_range("2026-06-01", "2026-11-30")
    out = {}
    for kind, sub, fn, col in (("point", "point/", "mlp_point.csv", "y_pred"), ("quantile", "", "mlp.csv", "q0.500")):
        rows, daily = [], []
        for s in ("tune", "test"):
            a, b = (_read(B / f"{sub}gas_{s}/{v}/{fn}") for v in ("start", "G1_gas"))
            for name, d in (("start", a), ("G1", b)):
                e = d["y_true"] - d[col]
                dm = e.groupby(level=0).mean()
                mse = (e ** 2).groupby(level=0).mean()
                score = mse ** 0.5 if kind == "point" else _pin(d)
                df = pd.DataFrame({"score": score, "bias": dm, "lvl_share": dm ** 2 / mse,
                                   "price": d["y_true"].groupby(level=0).mean()})
                for m, x in df.groupby(df.index.month):
                    rows.append({"set": s, "model": name, "month": m, "n": len(x), "score": round(x.score.mean(), 2),
                                 "bias_daymean": round(x.bias.mean(), 2), "level_share_mse": round(x.lvl_share.mean(), 2)})
                if name == "G1":
                    sa = (((a["y_true"] - a[col]) ** 2).groupby(level=0).mean() ** 0.5) if kind == "point" else _pin(a)
                    daily.append(pd.DataFrame({"set": s, "gain": sa - score, "gas_chg7": g["gas_chg7"].reindex(score.index),
                                               "pred_shift": (d[col] - a[col]).groupby(level=0).mean(),
                                               "err_start": (a["y_true"] - a[col]).groupby(level=0).mean()}))
        dd = pd.concat(daily)
        corr = {s: {"gain~gas_chg7": round(x.gain.corr(x.gas_chg7), 3),
                    "pred_shift~gas_chg7": round(x.pred_shift.corr(x.gas_chg7), 3),
                    "pred_shift~err_start": round(x.pred_shift.corr(x.err_start), 3),
                    "mean_pred_shift": round(x.pred_shift.mean(), 2), "days_better": int((x.gain > 0).sum()), "n": len(x)}
                for s, x in dd.groupby("set")}
        out[kind] = {"monthly": rows, "daily_relations": corr}
    (REPO / "reports" / "nn_tuning" / "gas_explain.json").write_text(json.dumps(out, indent=1))
    for k, v in out.items():
        print(k); print(pd.DataFrame(v["monthly"]).pivot_table(index=["set", "month"], columns="model",
                                                               values=["score", "bias_daymean", "level_share_mse"]).to_string())
        print(json.dumps(v["daily_relations"]))


if __name__ == "__main__":
    main()
