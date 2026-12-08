"""Evaluate the D-1 wind variants by the pre-registered rule (reports/d1_backtest/wind120_preregistration.md).

Variants a (10 m reference), w (120 m), p (power curve) per cut-off D-1_07/08/09; periods autumn 01.09.-30.11.2026
and December 01.-06.12.2026. Gain = 1 - loss(variant) / loss(a), losses = mean daily loss averaged over the
cut-offs (LEAR: D-1_08 only, mean of the 3 windows). Per cut-off: gain, two-sided GW p and paired t p on daily
MSE / pinball with Holm over the two comparisons (w, p vs a), share of days better. Missing runs are skipped.
Output: reports/d1_backtest/wind_variants.json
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

NB, CB = REPO / "results" / "nn_backtest", REPO / "results" / "cutoff_backtest"
OUT = REPO / "reports" / "d1_backtest" / "wind_variants.json"
BASES = ["D-1_07", "D-1_08", "D-1_09"]
PERIODS = {"autumn": ("2026-09-01", "2026-11-30"), "december": ("2026-12-01", "2026-12-06")}
MIN_GAIN, MAX_LOSS_DEC, MIN_COV95 = 2.0, -2.0, 0.90


def _cut(d: pd.DataFrame, period: str) -> pd.DataFrame:
    a, b = PERIODS[period]
    x = d.index.get_level_values(0)
    return d[(x >= pd.Timestamp(a)) & (x <= pd.Timestamp(b))]


def _holm(ps: list[float]) -> list[float]:
    order = np.argsort(ps)
    out, run = [0.0] * len(ps), 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i]))
        out[i] = run
    return out


def _load(model: str, c: str) -> pd.DataFrame | None:
    if model == "lear":
        fs = [CB / c / f"lear_d{w}.csv" for w in (56, 112, 364)]
        if not all(f.exists() for f in fs):
            return None
        xs = [_read(f) for f in fs]
        return xs[0].assign(y_pred=sum(x["y_pred"] for x in xs) / 3)[["y_pred", "y_true"]]
    f = NB / c / ("point/final/mlp_point.csv" if model == "point" else "final/mlp.csv")
    return _read(f) if f.exists() else None


def evaluate(model: str) -> dict:
    kind = "quantile" if model == "quantile" else "point"
    bases = ["D-1_08"] if model == "lear" else BASES
    res: dict = {"per_cutoff": {}, "pooled": {}}
    losses = {p: {v: [] for v in "awp"} for p in PERIODS}
    cov95 = {v: [] for v in "awp"}
    for b in bases:
        frames = {v: _load(model, b + v) for v in "awp"}
        if any(frames[v] is None for v in ("a",)) or all(frames[v] is None for v in "wp"):
            continue
        rb = {}
        for p in PERIODS:
            daily = {v: _daily(kind, _cut(f, p)) for v, f in frames.items() if f is not None}
            days = sorted(set.intersection(*(set(x.index) for x in daily.values())))
            daily = {v: x.loc[days] for v, x in daily.items()}
            rp = {"n_days": len(days), "loss": {v: round(float(x.mean()), 3) for v, x in daily.items()}}
            if kind == "quantile":
                rp["summary"] = {v: period_summary(_cut(frames[v], p).loc[lambda d: d.index.get_level_values(0).isin(days)])
                                 for v in daily}
            comps, ps = {}, []
            for v in ("w", "p"):
                if v not in daily:
                    continue
                e = 2 if kind == "point" else 1
                from scipy.stats import ttest_rel
                gw = _gw(daily["a"], daily[v], kind) if len(days) >= 10 else float("nan")
                comps[v] = {"gain_pct": round(float(100 * (1 - daily[v].mean() / daily["a"].mean())), 2),
                            "gw_p": round(gw, 4) if gw == gw else None,
                            "t_p": round(float(ttest_rel(daily["a"] ** e, daily[v] ** e).pvalue), 4),
                            "share_days_better": round(float((daily[v] < daily["a"]).mean()), 3)}
                ps.append(gw if gw == gw else 1.0)
            for (v, cmp), h in zip(comps.items(), _holm(ps)):
                cmp["gw_p_holm"] = round(h, 4)
            rp["vs_a"] = comps
            rb[p] = rp
            for v, x in daily.items():
                losses[p][v].append(float(x.mean()))
            if kind == "quantile" and p == "autumn":
                for v in daily:
                    cov95[v].append(rp["summary"][v]["coverage_95"])
        res["per_cutoff"][b] = rb
    decision = {}
    for v in ("w", "p"):
        if not losses["autumn"][v] or len(losses["autumn"][v]) != len(losses["autumn"]["a"]):
            continue
        g = {p: round(float(100 * (1 - np.mean(losses[p][v]) / np.mean(losses[p]["a"]))), 2) for p in PERIODS}
        ok = g["autumn"] >= MIN_GAIN and g["december"] >= MAX_LOSS_DEC
        if kind == "quantile":
            c = float(np.mean(cov95[v]))
            ok = ok and c >= MIN_COV95
            g["autumn_cov95"] = round(c, 3)
        decision[v] = {**{f"gain_{k}": x for k, x in g.items()}, "passes": bool(ok)}
    passing = [v for v in decision if decision[v]["passes"]]
    res["pooled"] = decision
    res["adopt"] = max(passing, key=lambda v: decision[v]["gain_autumn"]) if passing else "a (10 m, unchanged)"
    res["n_cutoffs"] = len(res["per_cutoff"])
    return res


def main() -> None:
    res = {"source": "scripts/analysis/eval_d1_wind_variants.py",
           "rule": "reports/d1_backtest/wind120_preregistration.md",
           "point_nn": evaluate("point"), "quantile_nn": evaluate("quantile"), "lear_08": evaluate("lear")}
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: (v["pooled"], v["adopt"]) if isinstance(v, dict) else v for k, v in res.items()}, indent=1))


if __name__ == "__main__":
    main()
