"""D-1: LEAR/SQRA vs NN and the ensembles per cut-off (descriptive, basis for decision E8, 07.12.2026).

Inputs: results/cutoff_backtest/<cutoff>/{lear_d56,lear_d112,lear_d364,sqra}.csv (LEAR from 01.09., SQRA from 31.10.
after 60 calibration days), results/nn_backtest/<cutoff>/{point/final/mlp_point.csv, final/mlp.csv} (01.09.-30.11.).
Two periods:
    lear  01.09.-30.11. (n <= 91): LEAR windows and their mean vs point NN (point only)
    sqra  31.10.-30.11. (n <= 31): SQRA median, point NN, point ensemble (mean of both, as D-3/D-2 live);
          SQRA, quantile NN, quantile ensemble (quantile-wise mean, sorted) with coverage and width
Daily losses: RMSE per day (point), mean pinball per day (quantile); two-sided GW p on daily MSE / pinball.
These days were also used to pick the D-2 configuration the D-1 NN copies (E3): in-sample character, the live
test from 10.12. is the independent test.
Output: reports/d1_backtest/lear_vs_nn.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from nn_d2_variants import _daily, _gw, _read  # noqa: E402

from pipeline.nn.backtest import period_summary  # noqa: E402
from pipeline.operational.live_cutoff import ensemble  # noqa: E402

CB, NB = REPO / "results" / "cutoff_backtest", REPO / "results" / "nn_backtest"
OUT = REPO / "reports" / "d1_backtest" / "lear_vs_nn.json"
CUTOFFS = ["D-1_07", "D-1_08", "D-1_09"]
END = pd.Timestamp("2026-11-30")


def _cut(d: pd.DataFrame, days) -> pd.DataFrame:
    return d[d.index.get_level_values(0).isin(days)]


def _cmp(da: pd.Series, db: pd.Series, kind: str) -> dict:
    """b relative to a: gain in % of the mean daily loss (> 0: b better), two-sided GW p, share of days b better."""
    from scipy.stats import ttest_rel
    e = 2 if kind == "point" else 1  # point: daily MSE, as in _gw
    return {"gain_pct": round(float(100 * (1 - db.mean() / da.mean())), 2), "gw_p": round(_gw(da, db, kind), 4),
            "t_p": round(float(ttest_rel(da ** e, db ** e).pvalue), 4),
            "share_days_better": round(float((db < da).mean()), 3)}


def evaluate(c: str) -> dict:
    lear = {w: _read(CB / c / f"lear_d{w}.csv") for w in (56, 112, 364)}
    pn, qn = _read(NB / c / "point" / "final" / "mlp_point.csv"), _read(NB / c / "final" / "mlp.csv")
    res: dict = {}
    # period 1: LEAR windows vs point NN
    days = sorted(set.intersection(*(set(x.index.get_level_values(0)) for x in [*lear.values(), pn])))
    days = [d for d in days if d <= END]
    lmean = sum(_cut(x, days)["y_pred"] for x in lear.values()) / 3
    point = {f"lear_d{w}": _cut(x, days) for w, x in lear.items()}
    point["lear_mean3"] = _cut(lear[56], days).assign(y_pred=lmean)
    point["nn_point"] = _cut(pn, days)
    res["lear_period"] = {"days": [str(days[0].date()), str(days[-1].date())], "n_days": len(days),
                          "point": {k: period_summary(v) for k, v in point.items()},
                          "nn_vs_lear_mean3": _cmp(_daily("point", point["lear_mean3"]),
                                                   _daily("point", point["nn_point"]), "point")}
    # period 2: SQRA, NN, ensembles
    sq = _read(CB / c / "sqra.csv")
    days = sorted(set(sq.index.get_level_values(0)) & set(pn.index.get_level_values(0))
                  & set(qn.index.get_level_values(0)))
    sq, pn2, qn2 = _cut(sq, days), _cut(pn, days), _cut(qn, days)
    sq_med = sq[["q0.500", "y_true"]].rename(columns={"q0.500": "y_pred"})
    p_ens = pn2.assign(y_pred=(pn2["y_pred"] + sq_med["y_pred"].reindex(pn2.index)) / 2)
    q_ens = ensemble(sq, qn2)
    dp = {k: _daily("point", v) for k, v in (("sqra_median", sq_med), ("nn_point", pn2), ("ensemble_point", p_ens))}
    dq = {k: _daily("quantile", v) for k, v in (("sqra", sq), ("nn_quantile", qn2), ("ensemble_quantile", q_ens))}
    res["sqra_period"] = {
        "days": [str(days[0].date()), str(days[-1].date())], "n_days": len(days),
        "point": {"sqra_median": period_summary(sq_med), "nn_point": period_summary(pn2),
                  "ensemble_point": period_summary(p_ens)},
        "point_comparisons": {"nn_vs_sqra": _cmp(dp["sqra_median"], dp["nn_point"], "point"),
                              "ensemble_vs_nn": _cmp(dp["nn_point"], dp["ensemble_point"], "point"),
                              "ensemble_vs_sqra": _cmp(dp["sqra_median"], dp["ensemble_point"], "point")},
        "quantile": {"sqra": period_summary(sq), "nn_quantile": period_summary(qn2),
                     "ensemble_quantile": period_summary(q_ens)},
        "quantile_comparisons": {"nn_vs_sqra": _cmp(dq["sqra"], dq["nn_quantile"], "quantile"),
                                 "ensemble_vs_nn": _cmp(dq["nn_quantile"], dq["ensemble_quantile"], "quantile"),
                                 "ensemble_vs_sqra": _cmp(dq["sqra"], dq["ensemble_quantile"], "quantile")}}
    return res


def main() -> None:
    res = {"source": "scripts/analysis/eval_d1_lear.py", "note": "descriptive; in-sample character (E3)"}
    for c in CUTOFFS:
        if (CB / c / "sqra.csv").exists() and (NB / c / "final" / "mlp.csv").exists():
            res[c] = evaluate(c)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
