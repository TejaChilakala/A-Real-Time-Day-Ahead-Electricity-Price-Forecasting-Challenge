"""Live test evaluation (10.12.2026-10.01.2027): benchmarks, Hypothesis A/B tracker, information-gain curve.

Standard library only, so the GitHub Pages build (no numpy/scipy) can run it: webapp/build_data.py calls
`evaluate(...)` and embeds the result in data.js; `python scripts/analysis/live_eval.py` writes the same numbers to
reports/live_eval/summary.json. The app and the paper therefore read one computation.

Inputs: the payloads exactly as built for the Arena (results/live/<cut-off>/<target>/payload_<model>_<kind>.json,
physical MTU order) and the realised SDAC prices (data/training/entsoe). Only payloads with a submission receipt
count ("as submitted"); a payload a rule-R0 run copied from a predecessor counts as that cut-off's forecast
(Teja 09.12.: primary analysis "as submitted", fallback days excluded as a sensitivity).

Daily loss (unit of analysis = day): point RMSE per day, quantile mean pinball over the five Arena quantiles and
the MTUs of the day; quantiles always with coverage and width of the 50 % / 95 % intervals.

Benchmarks (point only; a naive quantile benchmark is not defined yet):
    naive_d7  SDAC of D-7, same MTU (public at every cut-off)
    naive_d1  SDAC of D-1, D-7 on Mondays and nationwide holidays (CLAUDE.md); public at the D-1 cut-offs only
    exaa      EXAA of D (10:15 auction), public only at D-1_12
    Skill score of a point model = 1 - RMSE_model / RMSE_benchmark on the same days, against the benchmark public at
    its cut-off (D-3, D-2: naive_d7; D-1_07-11: naive_d1; D-1_12: exaa).

Hypothesis A (pre-registered steps, eval_d1_late.py, order of 09.12.): 09 -> 10 MaxBex, 10 -> 11 day-ahead load,
11 -> 12 EXAA, per model; two-sided Giacomini-White p on the daily losses (point: daily MSE = RMSE^2, as
nn_d2_variants._gw), Holm over the three steps. Only delivery days from PHASE2_FROM (D-1_10 = 09 + MaxBex is live
from run day 10.12.; before that D-1_11 had a different information set).
Hypothesis B (EXAA step 11 -> 12): per day d = (L11 - L12)_LEAR - (L11 - L12)_NN, H1: mean d > 0, one-sided GW p.
LEAR side = the SQRA payloads as submitted (point: SQRA median; the backtest in umsetzung_d1.md 5.5 used LEAR mean of
3 windows for point). Point: d is reported in RMSE per day, tested on daily MSE.
Information gain: mean daily loss per cut-off D-3 -> D-1_12 on the delivery days where every cut-off submitted.

GW: the repo's evaluation_core.GW_loss ("multivariate", tau = 1) on a single daily loss series; with two regressors
the chi2(2) survival function is exp(-x/2), so no scipy is needed (identity checked in tests/test_live_eval.py).
With few days everything is descriptive; `descriptive` marks n < MIN_N (display marker only, not a test rule).
"""

from __future__ import annotations

import csv
import json
import math
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "reports" / "live_eval" / "summary.json"
SDAC = REPO / "data" / "training" / "entsoe" / "day_ahead_prices_DE_LU_sdac.csv"
EXAA = REPO / "data" / "training" / "entsoe" / "day_ahead_prices_DE_LU_exaa.csv"
QUANTILES = (0.025, 0.25, 0.5, 0.75, 0.975)
MODELS = ("ensemble", "sqra", "nn")
KINDS = ("point", "quantile")
CUTOFFS = ("D-3", "D-2", "D-1_07", "D-1_08", "D-1_09", "D-1_10", "D-1_11", "D-1_12")
STEPS = (("D-1_09", "D-1_10", "MaxBex"), ("D-1_10", "D-1_11", "Day-Ahead-Last"), ("D-1_11", "D-1_12", "EXAA"))
PHASE2_FROM = "2026-12-11"  # first delivery day of the phase-2 D-1_10 (run day 10.12.)
HOLIDAYS = {"2026-12-25", "2026-12-26", "2027-01-01"}  # nationwide public holidays in the live test
BENCH_OF = {"D-3": "naive_d7", "D-2": "naive_d7", "D-1_12": "exaa"}  # others: naive_d1
MIN_N = 20


# ---------- inputs ----------
def read_prices(path: Path, days: set[str]) -> dict[str, list[float]]:
    """15-min prices per Berlin delivery day in physical MTU order (last row wins on duplicates)."""
    out: dict[str, dict[str, float]] = {}
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d = r["timestamp_berlin"][:10]
            if d in days and r["resolution_min"] == "15":
                out.setdefault(d, {})[r["timestamp_utc"]] = float(r["price_eur_mwh"])
    return {d: [v[k] for k in sorted(v)] for d, v in out.items()}


def benchmarks(targets: set[str]) -> dict[str, dict[str, list[float]]]:
    """{target: {naive_d7, naive_d1, exaa: 96 values}}, a benchmark only where the source day has the same MTU count."""
    shift = lambda d, k: (date.fromisoformat(d) - timedelta(days=k)).isoformat()
    sdac = read_prices(SDAC, {shift(t, k) for t in targets for k in (1, 7)})
    exaa = read_prices(EXAA, set(targets))
    out: dict[str, dict] = {}
    for t in sorted(targets):
        b = {}
        d1 = 7 if date.fromisoformat(t).weekday() == 0 or t in HOLIDAYS else 1
        for name, src in (("naive_d7", sdac.get(shift(t, 7))), ("naive_d1", sdac.get(shift(t, d1))), ("exaa", exaa.get(t))):
            if src:
                b[name] = [round(v, 2) for v in src]
        out[t] = b
    return out


# ---------- losses ----------
def day_loss(kind: str, pred: list, y: list[float]) -> dict | None:
    if not y or len(pred) != len(y):
        return None
    if kind == "point":
        return {"loss": math.sqrt(sum((p - a) ** 2 for p, a in zip(pred, y)) / len(y))}
    pin = sum(max(t * (a - q[i]), (t - 1) * (a - q[i])) for q, a in zip(pred, y) for i, t in enumerate(QUANTILES))
    n = len(y)
    return {"loss": pin / (n * len(QUANTILES)),
            "cov50": sum(q[1] <= a <= q[3] for q, a in zip(pred, y)) / n,
            "cov95": sum(q[0] <= a <= q[4] for q, a in zip(pred, y)) / n,
            "w50": sum(q[3] - q[1] for q in pred) / n, "w95": sum(q[4] - q[0] for q in pred) / n}


def mean(x):
    x = [v for v in x if v is not None]
    return sum(x) / len(x) if x else None


def rnd(v, k=3):
    return None if v is None else round(v, k)


# ---------- tests ----------
def gw_p(l1: list[float], l2: list[float]) -> float | None:
    """evaluation_core.GW_loss(version='multivariate') for one loss column: p small when l1 > l2 (model 2 better)."""
    d = [a - b for a, b in zip(l1, l2)]
    cur, lag = d[1:], d[:-1]
    n = len(cur)
    if n < 3:
        return None
    x = [(c, l * c) for c, l in zip(cur, lag)]  # instruments (1, d_{t-1}) times d_t
    s11 = sum(a * a for a, _ in x); s12 = sum(a * b for a, b in x); s22 = sum(b * b for _, b in x)
    r1 = sum(a for a, _ in x); r2 = sum(b for _, b in x)
    det = s11 * s22 - s12 * s12
    if s11 == 0:
        return 1.0  # identical losses
    if abs(det) <= 1e-12 * max(1.0, s11 * s22):  # collinear instruments: one-regressor solution
        b1, b2 = r1 / s11, 0.0
    else:
        b1, b2 = (s22 * r1 - s12 * r2) / det, (s11 * r2 - s12 * r1) / det
    err = [1 - (b1 * a + b2 * b) for a, b in x]
    stat = n * (1 - sum(e * e for e in err) / n)
    stat *= (sum(cur) > 0) - (sum(cur) < 0)
    return 1.0 if stat <= 0 else math.exp(-stat / 2)  # chi2(2) survival


def gw_two_sided(a: list[float], b: list[float], kind: str) -> float | None:
    """As nn_d2_variants._gw: point on daily MSE."""
    e = 2 if kind == "point" else 1
    a, b = [v ** e for v in a], [v ** e for v in b]
    p1, p2 = gw_p(a, b), gw_p(b, a)
    return None if p1 is None else min(1.0, 2 * min(p1, p2))


def holm(p: dict) -> dict:
    keys = sorted((k for k in p if p[k] is not None), key=p.get)
    out, run = {k: None for k in p}, 0.0
    for i, k in enumerate(keys):
        run = max(run, min(1.0, (len(keys) - i) * p[k]))
        out[k] = round(run, 4)
    return out


# ---------- evaluation ----------
def evaluate(forecasts: dict, actuals: dict, bench: dict) -> dict:
    """forecasts[target][cut-off][f'{model}_{kind}'] = {values, sent, from?} (as in data.js)."""
    losses: dict = {}  # (cut, mk) -> {target: day loss dict}
    r0: dict = {}  # (cut, mk) -> set of targets that are R0 copies
    for t, cuts in forecasts.items():
        y = actuals.get(t)
        for cut, pl in cuts.items():
            for mk, p in pl.items():
                if not p.get("sent"):
                    continue
                dl = day_loss(mk.split("_")[1], p["values"], y)
                if dl:
                    losses.setdefault((cut, mk), {})[t] = dl
                    if p.get("from"):
                        r0.setdefault((cut, mk), set()).add(t)
    bl = {(name, t): day_loss("point", v, actuals.get(t)) for t, b in bench.items() for name, v in b.items()}
    bl = {k: v["loss"] for k, v in bl.items() if v}

    # per cut-off x model over all evaluable days + skill score
    table = []
    for cut in CUTOFFS:
        for mk in (f"{m}_{k}" for m in MODELS for k in KINDS):
            L = losses.get((cut, mk))
            if not L:
                continue
            row = {"cutoff": cut, "model": mk, "n": len(L), "loss": rnd(mean(v["loss"] for v in L.values()))}
            if mk.endswith("quantile"):
                for k in ("cov50", "cov95", "w50", "w95"):
                    row[k] = rnd(mean(v[k] for v in L.values()))
            else:
                bn = BENCH_OF.get(cut, "naive_d1")
                days = [t for t in L if (bn, t) in bl]
                if days:
                    m_, b_ = mean(L[t]["loss"] for t in days), mean(bl[(bn, t)] for t in days)
                    row.update(bench=bn, bench_loss=rnd(b_), skill=rnd(1 - m_ / b_, 4), n_skill=len(days))
            table.append(row)
    bench_rows = [{"bench": name, "n": len(v), "loss": rnd(mean(v))}
                  for name in ("naive_d7", "naive_d1", "exaa")
                  if (v := [l for (n_, t), l in bl.items() if n_ == name])]

    # Hypothesis A
    hyp_a = {}
    for mk in (f"{m}_{k}" for m in MODELS for k in KINDS):
        kind = mk.split("_")[1]
        out = {}
        for variant in ("as_submitted", "without_r0"):
            steps, p = {}, {}
            for a, b, info in STEPS:
                La, Lb = losses.get((a, mk), {}), losses.get((b, mk), {})
                days = sorted(t for t in La if t in Lb and t >= PHASE2_FROM)
                if variant == "without_r0":
                    days = [t for t in days if t not in r0.get((a, mk), set()) | r0.get((b, mk), set())]
                xa, xb = [La[t]["loss"] for t in days], [Lb[t]["loss"] for t in days]
                ma, mb = mean(xa), mean(xb)
                key = f"{a}->{b}"
                p[key] = gw_two_sided(xa, xb, kind) if days else None
                steps[key] = {"info": info, "n": len(days), "loss_a": rnd(ma), "loss_b": rnd(mb),
                              "gain_pct": rnd(100 * (1 - mb / ma), 2) if ma else None,
                              "share_better": rnd(sum(y_ < x_ for x_, y_ in zip(xa, xb)) / len(days)) if days else None,
                              "gw_p": rnd(p[key], 4), "descriptive": len(days) < MIN_N}
            for k, v in holm(p).items():
                steps[k]["holm_p"] = v
            out[variant] = steps
        hyp_a[mk] = out

    # Hypothesis B
    hyp_b = {}
    for kind in KINDS:
        L11, L12 = losses.get(("D-1_11", f"sqra_{kind}"), {}), losses.get(("D-1_12", f"sqra_{kind}"), {})
        N11, N12 = losses.get(("D-1_11", f"nn_{kind}"), {}), losses.get(("D-1_12", f"nn_{kind}"), {})
        days = sorted(t for t in L11 if t in L12 and t in N11 and t in N12 and t >= PHASE2_FROM)
        g = lambda D, t: D[t]["loss"]
        imp_l = [g(L11, t) - g(L12, t) for t in days]
        imp_n = [g(N11, t) - g(N12, t) for t in days]
        dd = [a - b for a, b in zip(imp_l, imp_n)]
        e = 2 if kind == "point" else 1
        a_ = [g(L11, t) ** e + g(N12, t) ** e for t in days]
        b_ = [g(L12, t) ** e + g(N11, t) ** e for t in days]
        hyp_b[kind] = {"n": len(days), "improvement_lear": rnd(mean(imp_l)), "improvement_nn": rnd(mean(imp_n)),
                       "mean_d": rnd(mean(dd)), "share_d_pos": rnd(sum(x > 0 for x in dd) / len(dd)) if dd else None,
                       "gw_p_one_sided": rnd(gw_p(a_, b_), 4) if days else None, "descriptive": len(days) < MIN_N,
                       "days": [{"day": t, "d": rnd(x)} for t, x in zip(days, dd)]}

    # information-gain curve on the days every cut-off submitted
    curve = {}
    for mk in (f"{m}_{k}" for m in MODELS for k in KINDS):
        sets = [set(losses.get((c, mk), {})) for c in CUTOFFS]
        common = sorted(set.intersection(*sets)) if all(sets) else []
        pts = []
        for c in CUTOFFS:
            L = losses.get((c, mk), {})
            pt = {"cutoff": c, "loss": rnd(mean(L[t]["loss"] for t in common)), "n_all": len(L)}
            if mk.endswith("quantile"):
                pt.update({k: rnd(mean(L[t][k] for t in common)) for k in ("cov50", "cov95", "w95")})
            pts.append(pt)
        curve[mk] = {"days": common, "n": len(common), "points": pts,
                     "bench": {name: rnd(mean(bl.get((name, t)) for t in common))
                               for name in ("naive_d7", "naive_d1", "exaa")} if mk.endswith("point") else {}}

    return {"min_n": MIN_N, "phase2_from": PHASE2_FROM, "table": table, "bench": bench_rows,
            "hyp_a": hyp_a, "hyp_b": hyp_b, "curve": curve,
            "days_with_actuals": sorted(t for t in forecasts if t in actuals)}


def main() -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_data", REPO / "webapp" / "build_data.py")
    bd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bd)
    forecasts = bd.collect_forecasts()
    actuals = bd.read_actuals(set(forecasts))
    res = evaluate(forecasts, actuals, benchmarks(set(forecasts)))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO)}: {len(res['days_with_actuals'])} delivery days with actuals, "
          f"common days of all cut-offs {res['curve'].get('nn_point', {}).get('n')}")


if __name__ == "__main__":
    main()
