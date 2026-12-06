"""D-2 NNs, round 4: fixes for the weaknesses found in scripts/analysis/plot_d2_live_nn.py
(list and rule fixed 05.12.2026 before any run; Teja: "Mache alle 4").

Bases (frozen) = live configurations of 05.12.2026:
  point     reports/nn_tuning/D-2_point.json live_config (round-2 P4 + gas, run point/gas/G1)
  quantile  reports/nn_tuning/D-2.json live_config        (round-2 Q3, runs round2/Q3 and summer/Q3)

Variants (one change each vs the base; options of pipeline.nn.model.Config, all off by default):
  package 1, quantile interval (problems Q1/Q2: upper bound too low at peaks, width misplaced over the day)
    QC1  cq_blocks="hour4"                    CQR per hour block (night 22-6, morning 6-11, midday 11-16, evening 16-22)
    QC2  cq_blocks="hour4", cq_asym=True      same, lower and upper bound calibrated separately
  package 2, evening inputs (problem P3/Q2: errors largest 17-21 h)
    PE1 / QE1  evening=True                   wind land/offshore 17-21 h of the delivery day and change vs previous day
    PE2 / QE2  evening=True, peak=True        plus daily maximum of the latest SDAC lag and of EXAA D-1
  package 3, point post-calibration (problems P2/P4: profile too flat, daily mean over-reacts, MZ slope 0.90)
    PA1  amp_scale=True                       intraday profile scaled around the daily mean, factor from the hold-out
    PL1  level_shrink=True                    daily mean shrunk towards the anchor, factor from the hold-out
  package 4, peaks and Monday (problems P1/P5)
    PW1 / QW1  peak_weight=2                  training weight 3 for slots at or above their day's 90th percentile
    PM1  level="workday"                      point anchor = latest published Mon-Fri non-holiday day for working-day
                                              targets (Monday/Tuesday no longer anchored on the weekend)
  Deviation from the proposal: a separate spike model (P1 b) is not built; only 13 of 431 days since 20.09.2025 have
  a daily maximum > 500 EUR/MWh, too few to train a second model; sample weighting (PW1/QW1) is the pre-specified
  substitute.

Sets: tune 01.09.-31.10.2026 (n = 61), check November (n = 30), summer 05.06.-31.08.2026 (n = 88). All three were
already used for earlier D-2 decisions (round 1 summer, rounds 2/3 autumn): every number is in-sample; the live test
from 10.12.2026 is the only independent test.
Criterion: point RMSE per day, quantile pinball per day (mean over days).
Rule: eligible if tune gain >= 2 %, check gain >= -2 % and summer gain >= -2 %;
      quantile additionally 95 % coverage >= 0.90 in all three sets.
Combination: from each package at most one variant (the eligible one with the larger tune gain); if two or more
packages have an eligible variant, step "combo" runs them together; the combination is chosen if it is eligible
and its tune gain >= that of the best single variant, otherwise the best single variant; none eligible -> base.
Tests vs base on daily losses (point: daily MSE): GW two-sided, Holm over the variants per model and set.
Bases are re-run on the same feature cache as the variants (round4/base, point/round4/base).
Runs: results/nn_backtest/D-2/round4/<V>/{autumn,summer} and results/nn_backtest/D-2/point/round4/<V>/{autumn,summer}.
Output: reports/nn_tuning/D-2_round4.json

Usage (repository root):
    python scripts/analysis/nn_d2_round4.py run [--jobs 4] [--only point|quantile]
    python scripts/analysis/nn_d2_round4.py evaluate        # prints whether a "combo" run is needed
    python scripts/analysis/nn_d2_round4.py combo [--jobs 4] && python scripts/analysis/nn_d2_round4.py evaluate
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from nn_d2_variants import _daily, _file, _gw, _holm, _read  # noqa: E402
from pipeline.nn.backtest import period_summary  # noqa: E402

NB = REPO / "results" / "nn_backtest" / "D-2"
NNT = REPO / "reports" / "nn_tuning"
SETS = {"tune": ("2026-09-01", "2026-10-31"), "check": ("2026-11-01", "2026-11-30"),
        "summer": ("2026-06-05", "2026-08-31")}
PERIOD_DAYS = {"autumn": "2026-09-01:2026-11-30", "summer": "2026-06-05:2026-08-31"}
MIN_GAIN, MAX_LOSS, MIN_COV95 = 0.02, -0.02, 0.90
BASE_CFG = {
    "point": {"target": "level", "weight_decay": 0.001, "loss": "mse", "bias_shift": True, "dropout": 0.1,
              "dwind": True, "gas": "level"},
    "quantile": {"target": "level", "holdout": "last", "half_life": None, "weight_decay": 0.001, "conformal": True,
                 "trend": True, "gas": "level", "level": "exaa", "dwind": True}}
# Bases are re-run here on the current feature cache: the rebuilt D-2 cache (input data updated since round 2) changes
# the quantile base by up to 2.2 EUR/MWh on 10./11.11. (point base identical; code change verified bit-identical on the
# same cache), so base and variants must come from the same cache.
BASE_RUN: dict = {}
VARIANTS = {  # name: (package, config override)
    "point": {"PE1": (2, {"evening": True}), "PE2": (2, {"evening": True, "peak": True}),
              "PA1": (3, {"amp_scale": True}), "PL1": (3, {"level_shrink": True}),
              "PW1": (4, {"peak_weight": 2.0}), "PM1": (4, {"level": "workday"})},
    "quantile": {"QC1": (1, {"cq_blocks": "hour4"}), "QC2": (1, {"cq_blocks": "hour4", "cq_asym": True}),
                 "QE1": (2, {"evening": True}), "QE2": (2, {"evening": True, "peak": True}),
                 "QW1": (4, {"peak_weight": 2.0})}}
OUT = NNT / "D-2_round4.json"


def run_dir(kind: str, v: str, period: str) -> Path:
    if v == "base" and (kind, period) in BASE_RUN:
        return BASE_RUN[(kind, period)]
    return NB / ("point/round4" if kind == "point" else "round4") / v / period


def tag(kind: str, v: str, period: str) -> str:
    return str(run_dir(kind, v, period).relative_to(NB))


def _run(kind: str, v: str, over: dict, jobs: int) -> None:
    for period, days in PERIOD_DAYS.items():
        out = run_dir(kind, v, period)
        if (out / "meta.json").exists():
            print(f"skip {kind} {v} {period} (done)", flush=True)
            continue
        cfg = {**BASE_CFG[kind], **over}
        print(f"=== {kind} {v} {period}: {cfg}", flush=True)
        subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", "D-2", "--days", days,
                               "--jobs", str(jobs), "--seeds", "5", "--config", json.dumps(cfg),
                               "--out-tag", tag(kind, v, period)], cwd=REPO)


def run(jobs: int, only: str | None) -> None:
    for kind in ("quantile", "point"):
        if only and kind != only:
            continue
        _run(kind, "base", {}, jobs)  # runs only the missing point summer base
        for v, (_, over) in VARIANTS[kind].items():
            _run(kind, v, over, jobs)


def _data(kind: str, v: str) -> pd.DataFrame:
    return pd.concat([_read(_file(kind, run_dir(kind, v, p))) for p in PERIOD_DAYS]).sort_index()


def _period(d: pd.DataFrame, s: str) -> pd.DataFrame:
    lo, hi = SETS[s]
    days = d.index.get_level_values(0)
    return d[(days >= lo) & (days <= hi)]


def _choose(kind: str, res: dict, names: list[str]) -> dict:
    def ok(v):
        g = {s: res[kind][s][v]["gain_vs_base"] for s in SETS}
        cov = all(res[kind][s][v].get("coverage_95", 1.0) >= MIN_COV95 for s in SETS)
        return g["tune"] >= MIN_GAIN and g["check"] >= MAX_LOSS and g["summer"] >= MAX_LOSS and cov
    eligible = [v for v in names if v not in ("base", "combo") and ok(v)]
    best_pkg = {}
    for v in eligible:
        p = VARIANTS[kind][v][0]
        if p not in best_pkg or res[kind]["tune"][v]["gain_vs_base"] > res[kind]["tune"][best_pkg[p]]["gain_vs_base"]:
            best_pkg[p] = v
    picks = sorted(best_pkg.values())
    best = max(picks, key=lambda v: res[kind]["tune"][v]["gain_vs_base"]) if picks else "base"
    out = {"eligible": eligible, "per_package": picks, "best_single": best, "combo_needed": len(picks) >= 2}
    if "combo" in names:
        cg = res[kind]["tune"]["combo"]["gain_vs_base"]
        out["live_choice"] = "combo" if ok("combo") and cg >= res[kind]["tune"][best]["gain_vs_base"] else best
    else:
        out["live_choice"] = best if len(picks) < 2 else "pending combo"
    return out


def combo_config(kind: str, picks: list[str]) -> dict:
    over = {}
    for v in picks:
        over.update(VARIANTS[kind][v][1])
    return over


def evaluate() -> dict:
    res = {"rules": __doc__.split("Usage")[0].strip(), "base_config": BASE_CFG,
           "variants": {k: {v: o for v, (_, o) in d.items()} for k, d in VARIANTS.items()}}
    prev = json.loads(OUT.read_text()) if OUT.exists() else {}
    for kind in ("point", "quantile"):
        names = ["base"] + [v for v in VARIANTS[kind] if all((run_dir(kind, v, p) / "meta.json").exists()
                                                            for p in PERIOD_DAYS)]
        if all((run_dir(kind, "combo", p) / "meta.json").exists() for p in PERIOD_DAYS):
            names.append("combo")
        if not all((run_dir(kind, "base", p) / "meta.json").exists() for p in PERIOD_DAYS):
            print(f"{kind}: base runs missing")
            continue
        data = {v: _data(kind, v) for v in names}
        res[kind] = {}
        for s in SETS:
            loss = {v: _daily(kind, _period(d, s)) for v, d in data.items()}
            common = sorted(set.intersection(*(set(x.index) for x in loss.values())))
            loss = {v: x.loc[common] for v, x in loss.items()}
            base = float(loss["base"].mean())
            rows, pv = {}, {}
            for v in names:
                m = float(loss[v].mean())
                rows[v] = {"n_days": len(common), ("rmse_daily_mean" if kind == "point" else "pinball_daily_mean"):
                           round(m, 3), "gain_vs_base": round(1 - m / base, 4)}
                if kind == "quantile":
                    ps = period_summary(_period(data[v], s).loc[common])
                    rows[v].update({k: ps[k] for k in ("coverage_50", "coverage_95", "width_50", "width_95")})
                if v != "base":
                    pv[v] = _gw(loss[v], loss["base"], kind)
                    rows[v]["gw_two_sided_p"] = round(pv[v], 4)
            for v, ph in _holm({k: p for k, p in pv.items() if k != "combo"}).items():
                rows[v]["gw_holm_p"] = ph
            res[kind][s] = rows
        res[kind]["decision"] = _choose(kind, res, names)
        if res[kind]["decision"]["combo_needed"]:
            res[kind]["decision"]["combo_config"] = combo_config(kind, res[kind]["decision"]["per_package"])
    if prev.get("combo_frozen"):
        res["combo_frozen"] = prev["combo_frozen"]
    OUT.write_text(json.dumps(res, indent=1, default=str))
    for kind in ("point", "quantile"):
        if kind in res:
            print(kind, json.dumps({s: {v: r["gain_vs_base"] for v, r in res[kind][s].items()} for s in SETS}),
                  "\n  ->", res[kind]["decision"])
    return res


def combo(jobs: int) -> None:
    res = evaluate()
    frozen = {}
    for kind in ("point", "quantile"):
        dec = res.get(kind, {}).get("decision", {})
        if dec.get("combo_needed"):
            frozen[kind] = dec["combo_config"]
            _run(kind, "combo", dec["combo_config"], jobs)
    res["combo_frozen"] = frozen
    OUT.write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate", "combo"])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", choices=["point", "quantile"])
    a = ap.parse_args()
    {"run": lambda: run(a.jobs, a.only), "evaluate": evaluate, "combo": lambda: combo(a.jobs)}[a.step]()
