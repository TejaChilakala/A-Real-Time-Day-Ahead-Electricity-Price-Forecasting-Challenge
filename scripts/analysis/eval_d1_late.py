"""D-1_10/11/12 backtest: one new information per step, compared with the previous cut-off.

Steps (Hypothesis A ablation), order fixed by Teja on 09.12.2026 before the new D-1_10 was computed:
09 -> 10 JAO MaxBex, 10 -> 11 day-ahead load of D, 11 -> 12 EXAA of D. Reason for the order: availability
(MaxBex 09:50-09:52, the day-ahead load is due only by 10:00). The order of 08.12. (09 -> 10 load -> 11 MaxBex, its
results in reports/d1_backtest/late_cutoffs_order0812.json) was known when the new order was chosen; its steps are
repeated here as a descriptive reference with D-1_10L (= the D-1_10 of 08.12.), without Holm.
Weather: 09/10/11/12 all use ICON-D2 06 UTC in winter time; in summer time 09 and 10 use 03 UTC, 11 and 12 06 UTC,
so 10 -> 11 also changes the weather run before 25.10.2026 -> reported in addition on winter days only.

Models per cut-off (NN configs fixed = E3, no tuning; LEAR/SQRA as for 07/08/09):
    NN       point NN and quantile NN, 01.09.-30.11.2026 (n = 91)
    LEAR     mean of the 3 windows, 01.09.-30.11. (point)
    SQRA     31.10.-30.11. (60 calibration days), SQRA median (point) and quantiles, plus the ensembles
Daily loss: RMSE per day (point), mean pinball per day (quantile). Per model the three pre-specified neighbour
comparisons get a two-sided Giacomini-White p (daily MSE / pinball) and Holm over the three. The 01.09.-30.11. days
were used to choose the D-2 configuration the D-1 NN copies (E3): in-sample character; the live test counts.
Output: reports/d1_backtest/late_cutoffs.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from nn_d2_variants import _daily, _gw, _holm, _read  # noqa: E402

from pipeline.nn.backtest import period_summary  # noqa: E402
from pipeline.operational.live_cutoff import ensemble  # noqa: E402

CB, NB = REPO / "results" / "cutoff_backtest", REPO / "results" / "nn_backtest"
OUT = REPO / "reports" / "d1_backtest" / "late_cutoffs.json"
CUTOFFS = ["D-1_09", "D-1_10", "D-1_11", "D-1_12", "D-1_10L"]
STEPS = [("D-1_09", "D-1_10", "MaxBex"), ("D-1_10", "D-1_11", "day-ahead load"), ("D-1_11", "D-1_12", "EXAA")]
REF_STEPS = [("D-1_09", "D-1_10L", "day-ahead load (order of 08.12.)"), ("D-1_10L", "D-1_11", "MaxBex (order of 08.12.)")]
START, END, WINTER = pd.Timestamp("2026-09-01"), pd.Timestamp("2026-11-30"), pd.Timestamp("2026-10-25")


def _cut(d: pd.DataFrame, days) -> pd.DataFrame:
    return d[d.index.get_level_values(0).isin(days)]


def _cmp(da: pd.Series, db: pd.Series, kind: str) -> dict:
    """b relative to a: gain in % of the mean daily loss (> 0: b better), two-sided GW p, share of days b better."""
    from scipy.stats import ttest_rel
    e = 2 if kind == "point" else 1
    return {"n_days": int(len(da)), "mean_daily_loss": [round(float(da.mean()), 3), round(float(db.mean()), 3)],
            "gain_pct": round(float(100 * (1 - db.mean() / da.mean())), 2), "gw_p": round(_gw(da, db, kind), 4),
            "t_p": round(float(ttest_rel(da ** e, db ** e).pvalue), 4),
            "share_days_better": round(float((db < da).mean()), 3)}


def models(c: str) -> dict:
    """{name: (kind, frame with y_pred / quantile columns and y_true)} of one cut-off, whatever exists."""
    out = {}
    pn, qn = NB / c / "point" / "final" / "mlp_point.csv", NB / c / "final" / "mlp.csv"
    if pn.exists():
        out["nn_point"] = ("point", _read(pn))
    if qn.exists():
        out["nn_quantile"] = ("quantile", _read(qn))
    lear = [CB / c / f"lear_d{w}.csv" for w in (56, 112, 364)]
    if all(p.exists() for p in lear):
        ls = [_read(p) for p in lear]
        days = sorted(set.intersection(*(set(x.index.get_level_values(0)) for x in ls)))
        ls = [_cut(x, days) for x in ls]
        out["lear_mean3"] = ("point", ls[0].assign(y_pred=sum(x["y_pred"] for x in ls) / 3))
    if (CB / c / "sqra.csv").exists():
        sq = _read(CB / c / "sqra.csv")
        out["sqra_median"] = ("point", sq[["q0.500", "y_true"]].rename(columns={"q0.500": "y_pred"}))
        out["sqra"] = ("quantile", sq)
        if "nn_point" in out:
            p = out["nn_point"][1]
            p = _cut(p, set(sq.index.get_level_values(0)))
            out["ensemble_point"] = ("point", p.assign(y_pred=(p["y_pred"] + out["sqra_median"][1]["y_pred"]
                                                                .reindex(p.index)) / 2))
        if "nn_quantile" in out:
            q = _cut(out["nn_quantile"][1], set(sq.index.get_level_values(0)))
            out["ensemble_quantile"] = ("quantile", ensemble(_cut(sq, set(q.index.get_level_values(0))), q))
    return out


def benchmarks(m: dict) -> dict:
    """Naive d-1 (SDAC of D-1, public at every D-1 cut-off) and EXAA naive (EXAA of D, public at 12:00), point,
    01.09.-30.11., with the point models of D-1_12 compared to EXAA naive."""
    from pipeline.features import icon_d1
    f = icon_d1.load_cache("D-1_12", check_inputs=False, live=True)
    d = pd.DatetimeIndex(f.index.get_level_values(0))
    f = f[(d >= START) & (d <= END)]
    bench = {"naive_d1": pd.DataFrame({"y_pred": f["price_lag1"], "y_true": f["price"]}),
             "exaa_naive": pd.DataFrame({"y_pred": f["exaa_lag0"], "y_true": f["price"]})}
    out = {k: period_summary(v) for k, v in bench.items()}
    ex = _daily("point", bench["exaa_naive"])
    for name in ("nn_point", "lear_mean3", "sqra_median", "ensemble_point"):
        if name in m["D-1_12"]:
            x = _daily("point", m["D-1_12"][name][1])
            x = x[(x.index >= START) & (x.index <= END)]
            out[f"D-1_12_{name}_vs_exaa_naive"] = _cmp(ex.reindex(x.index), x, "point")
    return out


def variant_level_exaa() -> dict:
    """Descriptive D-1_12 variant (not pre-registered, 08.12.2026): level anchor = daily mean EXAA of D
    (Config level='exaa', as the D-2 live quantile NN), compared with the base D-1_12 NN on the same days."""
    out = {}
    for kind, base, var in (("point", NB / "D-1_12" / "point" / "final" / "mlp_point.csv",
                             NB / "D-1_12" / "point" / "level_exaa" / "mlp_point.csv"),
                            ("quantile", NB / "D-1_12" / "final" / "mlp.csv",
                             NB / "D-1_12" / "level_exaa" / "mlp.csv")):
        if base.exists() and var.exists():
            a, b = _read(base), _read(var)
            days = sorted(set(a.index.get_level_values(0)) & set(b.index.get_level_values(0)))
            a, b = _cut(a, days), _cut(b, days)
            out[kind] = {"base": period_summary(a), "level_exaa": period_summary(b),
                         "variant_vs_base": _cmp(_daily(kind, a), _daily(kind, b), kind)}
    return out


def main() -> None:
    res = {"source": "scripts/analysis/eval_d1_late.py",
           "note": "descriptive + pre-specified neighbour tests; in-sample character (E3); live test counts",
           "steps": {f"{a}->{b}": what for a, b, what in STEPS},
           "reference_steps": {f"{a}->{b}": what for a, b, what in REF_STEPS}}
    m = {c: models(c) for c in CUTOFFS}
    names = sorted({k for v in m.values() for k in v})
    for name in names:
        have = [c for c in CUTOFFS if name in m[c]]
        if len(have) < 2:
            continue
        kind = m[have[0]][name][0]
        frames = {c: m[c][name][1] for c in have}
        days = sorted(set.intersection(*(set(d.index.get_level_values(0)) for d in frames.values())))
        days = [d for d in days if START <= d <= END]
        frames = {c: _cut(d, days) for c, d in frames.items()}
        daily = {c: _daily(kind, d) for c, d in frames.items()}
        block = {"kind": kind, "days": [str(days[0].date()), str(days[-1].date())], "n_days": len(days),
                 "summary": {c: period_summary(d) for c, d in frames.items()}, "steps": {}}
        for a, b, what in STEPS:
            if a in daily and b in daily:
                block["steps"][f"{a}->{b}"] = {"new": what, **_cmp(daily[a], daily[b], kind)}
        ps = {k: v["gw_p"] for k, v in block["steps"].items()}
        for k, p in _holm(ps).items():
            block["steps"][k]["gw_p_holm"] = p
        block["reference_steps"] = {f"{a}->{b}": {"new": what, **_cmp(daily[a], daily[b], kind)}
                                    for a, b, what in REF_STEPS if a in daily and b in daily}
        if "D-1_10" in daily and "D-1_11" in daily:  # identical weather run only in winter time
            w = daily["D-1_10"].index >= WINTER
            if w.sum() >= 10:
                block["D-1_10->D-1_11_winter_only"] = _cmp(daily["D-1_10"][w], daily["D-1_11"][w], kind)
        if "D-1_09" in daily and "D-1_12" in daily:
            block["D-1_09->D-1_12_total"] = _cmp(daily["D-1_09"], daily["D-1_12"], kind)
        res[name] = block
    res["benchmarks_point"] = benchmarks(m)
    res["variant_level_exaa_D-1_12"] = variant_level_exaa()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
