"""D-1_12: effect of the corrected EXAA trading calendar (exaa.auction_age, 29.12.2026) on the two live NNs.

A correction of an input, not a tuning variant: no selection rule. Compares V4 (quantile) and P6 (point) refitted with the
official calendar with the same models under the old calendar assumption (results/nn_backtest/D-1_12/[point/]surprise/Q0, P6,
same machine) on 01.09.-27.12.2026.

Usage: python scripts/analysis/nn_d1_12_calendar_check.py run | evaluate -> reports/nn_tuning/D-1_12_calendar_check.json
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

import nn_d1_12_exaa_surprise as base
from pipeline.features import icon_d1
from pipeline.features.exaa import auction_age

PERIODS = {k: base.PERIODS[k] for k in ("autumn", "december")}
KINDS = {"quantile": "Q0", "point": "P6"}


def path(kind: str):
    return base.OUT / ("point" if kind == "point" else "") / "calendar" / base.FILE[kind]


def run(jobs: int = 4) -> None:
    from pipeline.nn.backtest import forecast_day
    from pipeline.nn.features import apply_config, compact_frame
    from pipeline.nn.live import tuned_config
    for kind in KINDS:
        cfg = tuned_config(base.C, kind)[0]
        (g, cols), (g_live, _) = (apply_config(compact_frame(base.C, frame=icon_d1.load_cache(base.C, live=x)), cfg)
                                  for x in (False, True))
        days = [d for d in pd.date_range("2026-09-01", "2026-12-27") if d in g.index and d in g_live.index]
        with ProcessPoolExecutor(jobs) as ex:
            r = list(ex.map(forecast_day, [(g, cols, d, 1, tuple(range(5)), cfg, g_live) for d in days]))
        path(kind).parent.mkdir(parents=True, exist_ok=True)
        pd.concat([x[0] for x in r]).sort_index().round(4).to_csv(path(kind))
        print("DONE", kind, len(days), flush=True)


def evaluate() -> None:
    from week_load_ablation import daily_loss
    res = {}
    for kind, v in KINDS.items():
        new, old = base.read(path(kind)), base.read(base.out_dir(kind, v) / base.FILE[kind])
        y = new["y_true"].dropna()
        L = pd.DataFrame({"old": daily_loss(old.reindex(y.index), y, kind), "new": daily_loss(new.reindex(y.index), y, kind)}).dropna()
        L["age"] = auction_age(L.index)
        res[kind] = {}
        for per, (a, b) in PERIODS.items():
            X = L.loc[a:b]
            res[kind][per] = {"n": len(X), "loss_old_calendar": round(X.old.mean(), 3), "loss_new_calendar": round(X.new.mean(), 3),
                              "gain_pct": round(100 * (1 - X.new.mean() / X.old.mean()), 2),
                              "gain_ci95": base.ci95(X.old - X.new)}
        res[kind]["days_with_changed_age"] = {str(d.date()): L.loc[d, ["old", "new", "age"]].round(2).to_dict()
                                              for d in pd.to_datetime(["2026-12-09", "2026-12-25", "2026-12-26", "2026-12-27"]) if d in L.index}
    (base.REPO / "reports" / "nn_tuning" / "D-1_12_calendar_check.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    run() if sys.argv[1] == "run" else evaluate()
