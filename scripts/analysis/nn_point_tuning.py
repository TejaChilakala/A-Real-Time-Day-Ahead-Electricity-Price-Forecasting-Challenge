"""Greedy, pre-listed tuning of the point MLP (MSE loss, conditional mean) on the tuning days
05.06.-31.08.2026 (88 days); criterion: mean of daily RMSEs (Arena point challenge is scored by RMSE).

Test days (01.09.-30.11.2026) are never used. Steps (listed 03.12.2026 before seeing results):
 1 bias correction: none / shift by the mean hold-out residual (last 28 days)
 2 recency weighting: none / half-life 60 / 120 days
 3 architecture: (128,64) / (64,32) / dropout 0.1 / weight decay 1e-4
 4 final forecast: point MLP alone / mean of point MLP and the tuned quantile MLP's median
Start: the tuned quantile configuration with loss="mse" (target level, weight decay 1e-3).

Usage: python scripts/analysis/nn_point_tuning.py --cutoff D-3 [--jobs 4]
Output: reports/nn_tuning/<cutoff>_point.json; runs under results/nn_backtest/<cutoff>/point/tune/<variant>/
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
from pipeline.nn.backtest import point_summary  # noqa: E402

DAYS = "2026-06-05:2026-08-31"
START = {"target": "level", "weight_decay": 0.001, "loss": "mse"}
STEPS = [
    ("bias", [{}, {"bias_shift": True}]),
    ("recency", [{}, {"half_life": 60}, {"half_life": 120}]),
    ("architecture", [{}, {"hidden": [64, 32]}, {"dropout": 0.1}, {"weight_decay": 1e-4}]),
]
QUANTILE_RUN = "tune/conformal-True_target-level_weight_decay-0.001"  # tuned quantile MLP, same days


def name_of(cfg: dict) -> str:
    extra = {k: v for k, v in cfg.items() if START.get(k, None) != v}
    return "_".join(f"{k}-{'-'.join(map(str, v)) if isinstance(v, list) else v}"
                    for k, v in sorted(extra.items())) or "base"


def _read(f: Path) -> pd.DataFrame:
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"])


def run(cutoff: str, cfg: dict, jobs: int) -> tuple[str, dict]:
    tag = "point/tune/" + name_of(cfg)
    f = REPO / "results" / "nn_backtest" / cutoff / tag / "mlp_point.csv"
    if not f.exists():
        subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", cutoff, "--days", DAYS,
                               "--jobs", str(jobs), "--config", json.dumps(cfg), "--out-tag", tag], cwd=REPO)
    res = point_summary(_read(f))
    print(f"{tag}: {res}", flush=True)
    return tag, res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", default="D-3")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    best, log = dict(START), []
    best_tag = None
    for step, variants in STEPS:
        rows = []
        for v in variants:
            cfg = {**best, **v}
            tag, res = run(a.cutoff, cfg, a.jobs)
            rows.append({"variant": v, "config": cfg, "tag": tag, **res})
        win = min(rows, key=lambda r: r["RMSE_daily_mean"])
        best, best_tag = win["config"], win["tag"]
        log.append({"step": step, "results": rows, "chosen": win["variant"]})
        print(f"STEP {step}: chosen {win['variant']} RMSE {win['RMSE_daily_mean']}", flush=True)
    base = REPO / "results" / "nn_backtest" / a.cutoff
    p = _read(base / best_tag / "mlp_point.csv")
    q = _read(base / QUANTILE_RUN / "mlp.csv")
    comb = p.copy()
    comb["y_pred"] = (p["y_pred"] + q["q0.500"].reindex(p.index)) / 2
    rows = [{"variant": "point alone", **point_summary(p)}, {"variant": "mean(point, quantile median)", **point_summary(comb)}]
    win = min(rows, key=lambda r: r["RMSE_daily_mean"])
    log.append({"step": "final forecast", "results": rows, "chosen": win["variant"]})
    print(f"STEP final: chosen {win['variant']} RMSE {win['RMSE_daily_mean']}", flush=True)
    out = REPO / "reports" / "nn_tuning"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.cutoff}_point.json").write_text(json.dumps(
        {"tuning_days": DAYS, "criterion": "RMSE_daily_mean", "steps": log, "final_config": best,
         "final_forecast": win["variant"]}, indent=1, default=str))
    print("FINAL", json.dumps(best), win["variant"])


if __name__ == "__main__":
    main()
