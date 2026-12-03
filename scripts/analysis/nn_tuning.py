"""Greedy, pre-listed tuning of the quantile MLP on the tuning days 05.06.-31.08.2026 (88 days).

Test days (01.09.-30.11.2026) are never used. Each step compares the listed variants on the
mean daily pinball loss (5 seeds, quantile-wise mean) and carries the best one forward; coverage
and interval widths are recorded alongside. Steps (decided 03.12.2026, before seeing results):
 1 target: absolute vs relative to the last published daily price level
 2 early stopping: last 28 days / random 28 days / fixed 20 / fixed 50 epochs
 3 recency weighting: none / half-life 60 / 120 / 240 days
 4 architecture: (128,64) / (256,128) / (64,32) / (128,64)+dropout 0.1 / (128,64)+weight decay 1e-3
 5 conformal widening of the 50 % and 95 % intervals: off / on

Usage: python scripts/analysis/nn_tuning.py --cutoff D-3 [--jobs 4]
Output: reports/nn_tuning/<cutoff>.json (all variants, chosen config), results under
results/nn_backtest/<cutoff>/tune/<variant>/.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DAYS = "2026-06-05:2026-08-31"
STEPS = [
    ("target", [{"target": "abs"}, {"target": "level"}]),
    ("holdout", [{"holdout": "last"}, {"holdout": "random"}, {"holdout": "none", "epochs": 20},
                 {"holdout": "none", "epochs": 50}]),
    ("recency", [{"half_life": None}, {"half_life": 60}, {"half_life": 120}, {"half_life": 240}]),
    ("architecture", [{}, {"hidden": [256, 128]}, {"hidden": [64, 32]}, {"dropout": 0.1},
                      {"weight_decay": 1e-3}]),
    ("conformal", [{"conformal": False}, {"conformal": True}]),
]


def _non_default(cfg: dict) -> dict:
    sys.path.insert(0, str(REPO))
    from pipeline.nn.model import Config
    d = Config().as_dict()
    return {k: v for k, v in cfg.items()
            if not (k in d and (tuple(v) if isinstance(v, list) else v) == d[k])}


def name_of(cfg: dict) -> str:
    cfg = _non_default(cfg)
    return "_".join(f"{k}-{'-'.join(map(str, v)) if isinstance(v, list) else v}" for k, v in sorted(cfg.items())) or "base"


def run(cutoff: str, cfg: dict, jobs: int, cache: dict) -> dict:
    cfg = _non_default(cfg)
    tag = "tune/" + name_of(cfg)
    if tag in cache:
        return cache[tag]
    summary_file = REPO / "results" / "nn_backtest" / cutoff / tag / "validation_summary.json"
    if not summary_file.exists():
        subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", cutoff, "--days", DAYS,
                               "--jobs", str(jobs), "--config", json.dumps(cfg), "--out-tag", tag], cwd=REPO)
    res = json.loads(summary_file.read_text())["all_run_days"]
    cache[tag] = res
    print(f"{tag}: {res}", flush=True)
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", default="D-3")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    best: dict = {}
    log, cache = [], {}
    for step, variants in STEPS:
        rows = []
        for v in variants:
            cfg = {**best, **v}
            cfg = {k: x for k, x in cfg.items() if x is not None or k == "half_life"}
            rows.append({"variant": v, "config": cfg, **run(a.cutoff, cfg, a.jobs, cache)})
        winner = min(rows, key=lambda r: r["pinball_mean"])
        best = winner["config"]
        log.append({"step": step, "results": rows, "chosen": winner["variant"]})
        print(f"STEP {step}: chosen {winner['variant']} pinball {winner['pinball_mean']}", flush=True)
    out = REPO / "reports" / "nn_tuning"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.cutoff}.json").write_text(json.dumps({"tuning_days": DAYS, "steps": log, "final_config": best},
                                                     indent=1, default=str))
    print("FINAL", json.dumps(best))


if __name__ == "__main__":
    main()
