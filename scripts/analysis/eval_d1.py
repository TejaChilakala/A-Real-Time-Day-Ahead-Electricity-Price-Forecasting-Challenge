"""D-1 backtest summary (descriptive): point and quantile NN per cut-off on 01.09.-30.11.2026.

Inputs: results/nn_backtest/<D-1_07|D-1_08|D-1_09>/{point/final/mlp_point.csv, final/mlp.csv}
        (scripts/analysis/run_d1_backtests.sh, configs = D-2 live without EXAA, decisions 06.12.2026).
References on the same days (descriptive only): D-2 NN live configs (point/gas/G1, round2/Q3) and the naive
forecast d-1 (price of the same MTU on the previous delivery day, published before every D-1 cut-off).
Neighbour cut-offs (07 -> 08: week-ahead load; 08 -> 09: newer ICON-D2 run in winter) are compared descriptively
(mean difference of daily losses, two-sided GW p); the formal test plan for Hypothesis A is not fixed yet.
Output: reports/d1_backtest/summary.json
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
from nn_d2_variants import _daily, _gw, _read  # noqa: E402

from pipeline.nn.backtest import period_summary  # noqa: E402

NB = REPO / "results" / "nn_backtest"
OUT = REPO / "reports" / "d1_backtest" / "summary.json"
CUTOFFS = ["D-1_07", "D-1_08", "D-1_09"]
FILES = {"point": ("point/final", "mlp_point.csv"), "quantile": ("final", "mlp.csv")}
D2_REF = {"point": NB / "D-2" / "point" / "gas" / "G1" / "mlp_point.csv",
          "quantile": NB / "D-2" / "round2" / "Q3" / "mlp.csv"}


def naive_d1(days: pd.DatetimeIndex) -> pd.DataFrame:
    from pipeline.features import icon_d1

    f = icon_d1.load_cache("D-1_07", check_inputs=False)
    f = f[f.index.get_level_values(0).isin(days)]
    return pd.DataFrame({"y_pred": f["price_lag1"], "y_true": f["price"]})


def main() -> None:
    res = {"source": "scripts/analysis/eval_d1.py", "period": ["2026-09-01", "2026-11-30"]}
    for kind, (sub, name) in FILES.items():
        runs = {c: _read(NB / c / sub / name) for c in CUTOFFS if (NB / c / sub / name).exists()}
        if not runs:
            continue
        common = sorted(set.intersection(*(set(d.index.get_level_values(0)) for d in runs.values())))
        runs = {c: d[d.index.get_level_values(0).isin(common)] for c, d in runs.items()}
        block = {c: period_summary(d) for c, d in runs.items()}
        ref = _read(D2_REF[kind])
        ref = ref[ref.index.get_level_values(0).isin(common)]
        block["D-2_reference"] = period_summary(ref)
        if kind == "point":
            block["naive_d1"] = period_summary(naive_d1(pd.DatetimeIndex(common)))
        daily = {c: _daily(kind, d) for c, d in runs.items()}
        pairs = [("D-1_07", "D-1_08"), ("D-1_08", "D-1_09"), ("D-1_07", "D-1_09")]
        comp = {}
        for a, b in pairs:
            if a in daily and b in daily:
                da, db = daily[a], daily[b]
                comp[f"{a}->{b}"] = {"mean_daily_loss": [round(float(da.mean()), 3), round(float(db.mean()), 3)],
                                     "gain_pct": round(float(100 * (1 - db.mean() / da.mean())), 2),
                                     "gw_p_two_sided": round(_gw(da, db, kind), 4),
                                     "share_days_better": round(float((db < da).mean()), 3)}
        if "D-1_09" in daily:  # 08 -> 09 differs only in winter (09 uses 06 UTC after 25.10.)
            w = daily["D-1_09"].index >= pd.Timestamp("2026-10-25")
            comp["D-1_08->D-1_09_winter_only"] = {
                "n_days": int(w.sum()),
                "gain_pct": round(float(100 * (1 - daily["D-1_09"][w].mean() / daily["D-1_08"][w].mean())), 2),
                "gw_p_two_sided": round(_gw(daily["D-1_08"][w], daily["D-1_09"][w], kind), 4),
                "summer_days_identical_input": bool(np.allclose(daily["D-1_09"][~w], daily["D-1_08"][~w]))}
        block["neighbours_descriptive"] = comp
        res[kind] = block
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
