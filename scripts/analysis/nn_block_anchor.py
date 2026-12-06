"""Variant B1, block anchor (list and rule fixed 06.12.2026 before any run; Teja: "ja mache B1").

Motivation: scripts/analysis/nn_night_anchor.py (the NN's excess night error over SQRA is a daily level error that
follows the anchor) and the block check of 06.12.: as a naive anchor, the anchor day's block mean beats its daily
mean in the night (D-3 RMSE of the night mean 62.9 vs 73.8, D-2 53.6 vs 65.2; autumn, n = 91), not in the morning.

Variant (one change vs the live configuration; everything else unchanged):
  B1  target and price inputs relative to the anchor day's mean over the slot's hour block instead of its daily mean.
      Blocks: night 22-6 h (MTU 1-24, 89-96), morning 6-11 (25-44), midday 11-16 (45-64), evening 16-22 (65-88).
      Anchor source as in the live configuration: SDAC D-lead -> Config(level="block");
      D-2 quantile NN (live anchor EXAA D-1, level="exaa") -> Config(level="exaa_block").
Addendum 06.12.2026 (fixed before its runs; Teja: "Teste bitte die Mischform"), variant B2 = post hoc:
  B2  block anchor only in the night block (22-6 h), daily anchor in all other slots
      -> Config(level="nightblock"); D-2 quantile NN -> Config(level="exaa_nightblock").
  B2 was formed after seeing B1 (night better, day worse; Sep/Oct worse, November better), on the same sets, so a
  pass of the rule is weaker evidence than for B1. Same rule, same tests; Holm over the 4 models per set and variant.
  If B1 and B2 were both eligible for a model, the larger tune gain would be proposed (B1 is eligible for none).
Models (bases = live configurations of 06.12.2026, re-run on the current feature cache):
  D-3 point     reports/nn_tuning/D-3_point.json final_config
  D-3 quantile  reports/nn_tuning/D-3.json live_config
  D-2 point     reports/nn_tuning/D-2_point.json live_config
  D-2 quantile  reports/nn_tuning/D-2.json live_config
Sets: tune 01.09.-31.10.2026 (n = 61), check November (n = 30), summer 05.06.-31.08.2026 (n = 88), as in D-2 round 4.
All three were used for earlier decisions: every number is in-sample; the live test from 10.12.2026 is the only
independent test.
Criterion: point RMSE per day, quantile pinball per day (mean over days).
Rule (per model): eligible if tune gain >= 2 %, check gain >= -2 % and summer gain >= -2 %;
      quantile additionally 95 % coverage >= 0.90 in all three sets. Eligible -> proposed for live, Teja decides.
Tests vs base on daily losses (point: daily MSE): GW two-sided, Holm over the 4 models per set.
Runs: results/nn_backtest/<cutoff>/blockanchor/<kind>/<base|B1>/<autumn|summer>.
Output: reports/nn_tuning/block_anchor.json

Usage (repository root):
    python scripts/analysis/nn_block_anchor.py run [--jobs 4]
    python scripts/analysis/nn_block_anchor.py evaluate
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

NB = REPO / "results" / "nn_backtest"
NNT = REPO / "reports" / "nn_tuning"
SETS = {"tune": ("2026-09-01", "2026-10-31"), "check": ("2026-11-01", "2026-11-30"),
        "summer": ("2026-06-05", "2026-08-31")}
PERIOD_DAYS = {"autumn": "2026-09-01:2026-11-30", "summer": "2026-06-05:2026-08-31"}
MIN_GAIN, MAX_LOSS, MIN_COV95 = 0.02, -0.02, 0.90
SOURCES = {("D-3", "point"): ("D-3_point.json", "final_config"), ("D-3", "quantile"): ("D-3.json", "live_config"),
           ("D-2", "point"): ("D-2_point.json", "live_config"), ("D-2", "quantile"): ("D-2.json", "live_config")}
B1 = {("D-3", "point"): {"level": "block"}, ("D-3", "quantile"): {"level": "block"},
      ("D-2", "point"): {"level": "block"}, ("D-2", "quantile"): {"level": "exaa_block"}}
B2 = {("D-3", "point"): {"level": "nightblock"}, ("D-3", "quantile"): {"level": "nightblock"},
      ("D-2", "point"): {"level": "nightblock"}, ("D-2", "quantile"): {"level": "exaa_nightblock"}}
VARIANTS = {"B1": B1, "B2": B2}
OUT = NNT / "block_anchor.json"


def base_cfg(cutoff: str, kind: str) -> dict:
    f, key = SOURCES[(cutoff, kind)]
    return dict(json.loads((NNT / f).read_text())[key])


def run_dir(cutoff: str, kind: str, v: str, period: str) -> Path:
    return NB / cutoff / "blockanchor" / kind / v / period


def run(jobs: int) -> None:
    for (cutoff, kind) in SOURCES:
        for v in ("base", "B1", "B2"):
            cfg = {**base_cfg(cutoff, kind), **(VARIANTS[v][(cutoff, kind)] if v != "base" else {})}
            for period, days in PERIOD_DAYS.items():
                out = run_dir(cutoff, kind, v, period)
                if (out / "meta.json").exists():
                    print(f"skip {cutoff} {kind} {v} {period} (done)", flush=True)
                    continue
                print(f"=== {cutoff} {kind} {v} {period}: {cfg}", flush=True)
                subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", cutoff, "--days", days,
                                       "--jobs", str(jobs), "--seeds", "5", "--config", json.dumps(cfg),
                                       "--out-tag", str(out.relative_to(NB / cutoff))], cwd=REPO)


def _data(cutoff: str, kind: str, v: str) -> pd.DataFrame:
    return pd.concat([_read(_file(kind, run_dir(cutoff, kind, v, p))) for p in PERIOD_DAYS]).sort_index()


def _period(d: pd.DataFrame, s: str) -> pd.DataFrame:
    lo, hi = SETS[s]
    days = d.index.get_level_values(0)
    return d[(days >= lo) & (days <= hi)]


def evaluate() -> dict:
    res = {"rules": __doc__.split("Usage")[0].strip(),
           "configs": {f"{c} {k}": {"base": base_cfg(c, k), **{v: {**base_cfg(c, k), **VARIANTS[v][(c, k)]} for v in VARIANTS}}
                       for c, k in SOURCES}}
    pvals = {(v, s): {} for v in VARIANTS for s in SETS}
    for (cutoff, kind) in SOURCES:
        name = f"{cutoff} {kind}"
        have = [v for v in VARIANTS if all((run_dir(cutoff, kind, x, p) / "meta.json").exists()
                                           for x in ("base", v) for p in PERIOD_DAYS)]
        if not have:
            print(f"{name}: runs missing")
            continue
        data = {v: _data(cutoff, kind, v) for v in ["base"] + have}
        res[name] = {}
        dec = {}
        for v in have:
            res[name][v] = {}
            for s in SETS:
                loss = {x: _daily(kind, _period(data[x], s)) for x in ("base", v)}
                common = sorted(set(loss["base"].index) & set(loss[v].index))
                loss = {x: y.loc[common] for x, y in loss.items()}
                m = {x: float(y.mean()) for x, y in loss.items()}
                key = "rmse_daily_mean" if kind == "point" else "pinball_daily_mean"
                row = {"n_days": len(common), f"{key}_base": round(m["base"], 3), f"{key}_{v}": round(m[v], 3),
                       "gain_vs_base": round(1 - m[v] / m["base"], 4), f"days_{v}_better": int((loss[v] < loss["base"]).sum())}
                if kind == "quantile":
                    for x in ("base", v):
                        ps = period_summary(_period(data[x], s).loc[common])
                        row.update({f"{k}_{x}": ps[k] for k in ("coverage_50", "coverage_95", "width_50", "width_95")})
                pvals[(v, s)][name] = _gw(loss[v], loss["base"], kind)
                row["gw_two_sided_p"] = round(pvals[(v, s)][name], 4)
                res[name][v][s] = row
            g = {s: res[name][v][s]["gain_vs_base"] for s in SETS}
            cov = all(res[name][v][s].get(f"coverage_95_{v}", 1.0) >= MIN_COV95 for s in SETS)
            dec[v] = g["tune"] >= MIN_GAIN and g["check"] >= MAX_LOSS and g["summer"] >= MAX_LOSS and cov
        ok = [v for v in have if dec[v]]
        best = max(ok, key=lambda v: res[name][v]["tune"]["gain_vs_base"]) if ok else "base"
        res[name]["decision"] = {"eligible": dec, "proposal": best}
    for (v, s), p in pvals.items():
        for name, ph in _holm(p).items():
            res[name][v][s]["gw_holm_p"] = ph
    OUT.write_text(json.dumps(res, indent=1, default=str))
    for name in (f"{c} {k}" for c, k in SOURCES):
        if name in res:
            print(name, {v: {s: res[name][v][s]["gain_vs_base"] for s in SETS} for v in VARIANTS if v in res[name]},
                  "->", res[name]["decision"])
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate"])
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    run(a.jobs) if a.step == "run" else evaluate()
