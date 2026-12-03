"""EXPLORATORY: NN level variants on the backtest test days 01.09.-30.11.2026 (Teja, 03.12.2026, exception).

Not part of the pre-specified model selection. The test days were already evaluated (scripts/analysis/test_d3.py)
and are now used once more, deliberately, to understand the autumn price-level regime. Rules fixed before running:
- the reported backtest test result stays the configuration of 03.12. (point MLP RMSE 48.31, quantile pinball 13.46);
- a variant may only be considered for the LIVE configuration if it is >= 2 % better here AND at most 2 % worse on
  the tuning days (reports/nn_tuning/D-3_level.json); a switch needs Teja's OK and is judged only on the live test;
- no further variants or rounds on these days.
Variants (same as nn_level_tuning.py, all computed on this machine): start, V1 level="week",
V2 level="week" + target="ratio", V3 trend=True; each on top of the start configuration.

Output: reports/nn_tuning/D-3_level_test_explore.json, level_test_explore_monthly.csv
Runs: results/nn_backtest/D-3/[point/]explore_test/<name>/
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from evaluation.evaluation_core import GW_loss  # noqa: E402
from pipeline.nn.backtest import QCOLS, period_summary, point_summary  # noqa: E402
from pipeline.nn.model import QUANTILES  # noqa: E402

DAYS = "2026-09-01:2026-11-30"
VARIANTS = {"start": {}, "V1_level-week": {"level": "week"},
            "V2_ratio-week": {"level": "week", "target": "ratio"}, "V3_trend": {"trend": True}}


def _read(f: Path) -> pd.DataFrame:
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def _start(kind: str) -> dict:
    return dict(json.loads((REPO / "reports" / "nn_tuning" / f"D-3{'_point' if kind == 'point' else ''}.json")
                           .read_text())["final_config"])


def _daily_loss(kind: str, d: pd.DataFrame) -> pd.Series:
    if kind == "point":
        return ((d["y_true"] - d["y_pred"]) ** 2).groupby(level=0).mean()
    y = d["y_true"].to_numpy()
    pin = np.mean([np.maximum(t * (y - d[c]), (t - 1) * (y - d[c])) for c, t in zip(QCOLS, QUANTILES)], axis=0)
    return pd.Series(pin, index=d.index).groupby(level=0).mean()


def main(jobs: int = 4) -> None:
    out, monthly = {"days": DAYS, "exploratory": True}, []
    tuning = json.loads((REPO / "reports" / "nn_tuning" / "D-3_level.json").read_text())
    for kind in ("point", "quantile"):
        start = _start(kind)
        res, loss = {}, {}
        for name, v in VARIANTS.items():
            tag = ("point/" if kind == "point" else "") + "explore_test/" + name
            f = REPO / "results" / "nn_backtest" / "D-3" / tag / ("mlp_point.csv" if kind == "point" else "mlp.csv")
            if not f.exists():
                subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", "D-3", "--days", DAYS,
                                       "--jobs", str(jobs), "--config", json.dumps({**start, **v}), "--out-tag", tag],
                                      cwd=REPO)
            d = _read(f)
            res[name] = point_summary(d) if kind == "point" else period_summary(d)
            loss[name] = _daily_loss(kind, d)
            score = (np.sqrt(loss[name])).groupby(loss[name].index.month).mean() if kind == "point" else \
                loss[name].groupby(loss[name].index.month).mean()
            for m, s in score.items():
                monthly.append({"model": kind, "variant": name, "month": m, "score": round(float(s), 3)})
        key = "RMSE_daily_mean" if kind == "point" else "pinball_mean"
        base = res["start"][key]
        tune_scores = {r["tag"].rsplit("/", 1)[-1]: r["score"] for s in tuning[kind]["steps"][1:] for r in s["results"]}
        tune_map = {"V1_level-week": "level-week", "V2_ratio-week": "level-week_target-ratio", "V3_trend": "trend-True"}
        tune_start = tuning[kind]["steps"][0]["score"]
        for name in VARIANTS:
            if name == "start":
                continue
            l0 = loss["start"].to_numpy()[:, None]
            l1 = loss[name].reindex(loss["start"].index).to_numpy()[:, None]
            p2 = float(min(1.0, 2 * min(GW_loss(l0, l1), GW_loss(l1, l0))))
            g_test = 1 - res[name][key] / base
            g_tune = 1 - tune_scores[tune_map[name]] / tune_start
            res[name].update({"gain_test": round(g_test, 4), "gain_tuning_days": round(g_tune, 4),
                              "gw_two_sided_p": round(p2, 4),
                              "eligible_for_live": bool(g_test >= 0.02 and g_tune >= -0.02)})
        out[kind] = res
        print(kind, json.dumps({k: {kk: v.get(kk) for kk in (key, "gain_test", "gain_tuning_days", "gw_two_sided_p",
                                                               "eligible_for_live", "bias_true_minus_pred",
                                                               "coverage_50", "coverage_95")} for k, v in res.items()}),
              flush=True)
    (REPO / "reports" / "nn_tuning" / "D-3_level_test_explore.json").write_text(json.dumps(out, indent=1))
    pd.DataFrame(monthly).to_csv(REPO / "reports" / "nn_tuning" / "level_test_explore_monthly.csv", index=False)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
