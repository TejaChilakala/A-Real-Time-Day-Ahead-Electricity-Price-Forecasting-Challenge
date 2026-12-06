"""Variant B1, block anchor (list and rule fixed 06.12.2026 before any run; Teja: "ja mache B1").

Motivation: scripts/analysis/nn_night_anchor.py (the NN's excess night error over SQRA is a daily level error that
follows the anchor) and the block check of 06.12.: as a naive anchor, the anchor day's block mean beats its daily
mean in the night (D-3 RMSE of the night mean 62.9 vs 73.8, D-2 53.6 vs 65.2; autumn, n = 91), not in the morning.

Variant (one change vs the live configuration; everything else unchanged):
  B1  target and price inputs relative to the anchor day's mean over the slot's hour block instead of its daily mean.
      Blocks: night 22-6 h (MTU 1-24, 89-96), morning 6-11 (25-44), midday 11-16 (45-64), evening 16-22 (65-88).
      Anchor source as in the live configuration: SDAC D-lead -> Config(level="block");
      D-2 quantile NN (live anchor EXAA D-1, level="exaa") -> Config(level="exaa_block").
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
OUT = NNT / "block_anchor.json"


def base_cfg(cutoff: str, kind: str) -> dict:
    f, key = SOURCES[(cutoff, kind)]
    return dict(json.loads((NNT / f).read_text())[key])


def run_dir(cutoff: str, kind: str, v: str, period: str) -> Path:
    return NB / cutoff / "blockanchor" / kind / v / period


def run(jobs: int) -> None:
    for (cutoff, kind) in SOURCES:
        for v in ("base", "B1"):
            cfg = {**base_cfg(cutoff, kind), **(B1[(cutoff, kind)] if v == "B1" else {})}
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
           "configs": {f"{c} {k}": {"base": base_cfg(c, k), "B1": {**base_cfg(c, k), **B1[(c, k)]}} for c, k in SOURCES}}
    pvals = {s: {} for s in SETS}
    for (cutoff, kind) in SOURCES:
        name = f"{cutoff} {kind}"
        if not all((run_dir(cutoff, kind, v, p) / "meta.json").exists() for v in ("base", "B1") for p in PERIOD_DAYS):
            print(f"{name}: runs missing")
            continue
        data = {v: _data(cutoff, kind, v) for v in ("base", "B1")}
        res[name] = {}
        for s in SETS:
            loss = {v: _daily(kind, _period(d, s)) for v, d in data.items()}
            common = sorted(set(loss["base"].index) & set(loss["B1"].index))
            loss = {v: x.loc[common] for v, x in loss.items()}
            m = {v: float(x.mean()) for v, x in loss.items()}
            key = "rmse_daily_mean" if kind == "point" else "pinball_daily_mean"
            row = {"n_days": len(common), f"{key}_base": round(m["base"], 3), f"{key}_B1": round(m["B1"], 3),
                   "gain_vs_base": round(1 - m["B1"] / m["base"], 4), "days_B1_better": int((loss["B1"] < loss["base"]).sum())}
            if kind == "quantile":
                for v in ("base", "B1"):
                    ps = period_summary(_period(data[v], s).loc[common])
                    row.update({f"{k}_{v}": ps[k] for k in ("coverage_50", "coverage_95", "width_50", "width_95")})
            pvals[s][name] = _gw(loss["B1"], loss["base"], kind)
            row["gw_two_sided_p"] = round(pvals[s][name], 4)
            res[name][s] = row
        g = {s: res[name][s]["gain_vs_base"] for s in SETS}
        cov = all(res[name][s].get("coverage_95_B1", 1.0) >= MIN_COV95 for s in SETS)
        ok = g["tune"] >= MIN_GAIN and g["check"] >= MAX_LOSS and g["summer"] >= MAX_LOSS and cov
        res[name]["decision"] = {"eligible": ok, "proposal": "B1" if ok else "base"}
    for s in SETS:
        for name, ph in _holm(pvals[s]).items():
            res[name][s]["gw_holm_p"] = ph
    OUT.write_text(json.dumps(res, indent=1, default=str))
    for name in (f"{c} {k}" for c, k in SOURCES):
        if name in res:
            print(name, {s: res[name][s]["gain_vs_base"] for s in SETS}, "->", res[name]["decision"])
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate"])
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    run(a.jobs) if a.step == "run" else evaluate()
