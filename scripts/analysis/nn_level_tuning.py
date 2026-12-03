"""Level tuning of the point and quantile MLP (pre-listed 03.12.2026, before any run).

Tuning days 05.06.-31.08.2026 (n = 88); test days 01.09.-30.11. are never used.
Start = current final configurations (reports/nn_tuning/<cutoff>.json and <cutoff>_point.json).
Greedy; a variant is adopted only if it improves the criterion by >= 2 % (decision rule 03.12.):
  step A (level): V1 level="week" (7-day level, target y - L) | V2 target="ratio", level="week" (y / L)
  step B (trend): V3 trend=True (daily means D-4..D-6, same MTU on D-14)
Criterion: point MLP RMSE per day (mean of daily RMSEs); quantile MLP mean pinball per day.
Note: target="level" already makes the price inputs relative to the level, so "lags relative to
the level" is not a separate variant.

Usage: python scripts/analysis/nn_level_tuning.py --cutoff D-3 [--kind point|quantile|both] [--jobs 8] [--fresh-start]
Output: reports/nn_tuning/<cutoff>_level.json; runs under results/nn_backtest/<cutoff>/[point/]tune/level/<name>/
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
from pipeline.nn.backtest import period_summary, point_summary  # noqa: E402

DAYS = "2026-06-05:2026-08-31"
MIN_GAIN = 0.02
STEPS = [("level", [{"level": "week"}, {"level": "week", "target": "ratio"}]),
         ("trend", [{"trend": True}])]
# already computed with the start configuration on the same days
START_RUNS = {"point": "point/tune/bias_shift-True_dropout-0.1",
              "quantile": "tune/conformal-True_target-level_weight_decay-0.001"}


def _read(f: Path) -> pd.DataFrame:
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"])


def _start(cutoff: str, kind: str) -> dict:
    f = REPO / "reports" / "nn_tuning" / f"{cutoff}{'_point' if kind == 'point' else ''}.json"
    return dict(json.loads(f.read_text())["final_config"])


def _score(kind: str, d: pd.DataFrame) -> tuple[float, dict]:
    if kind == "point":
        r = point_summary(d)
        return r["RMSE_daily_mean"], r
    r = period_summary(d)
    return r["pinball_mean"], r


FRESH_START = False  # --fresh-start: recompute the start configuration on this machine (same platform for all runs)


def run(cutoff: str, kind: str, cfg: dict, start: dict, jobs: int) -> tuple[str, float, dict]:
    extra = {k: v for k, v in cfg.items() if start.get(k) != v}
    if not extra and FRESH_START:
        tag = ("point/" if kind == "point" else "") + "tune/level/start"
    elif not extra:
        tag = START_RUNS[kind]
    else:
        name = "_".join(f"{k}-{v}" for k, v in sorted(extra.items()))
        tag = ("point/" if kind == "point" else "") + "tune/level/" + name
    base = REPO / "results" / "nn_backtest" / cutoff / tag
    f = base / ("mlp_point.csv" if kind == "point" else "mlp.csv")
    if not f.exists():
        subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", cutoff, "--days", DAYS,
                               "--jobs", str(jobs), "--config", json.dumps(cfg), "--out-tag", tag], cwd=REPO)
    s, res = _score(kind, _read(f))
    print(f"[{kind}] {tag}: {s}", flush=True)
    return tag, s, res


def tune(cutoff: str, kind: str, jobs: int) -> dict:
    start = _start(cutoff, kind)
    best = dict(start)
    best_tag, best_s, _ = run(cutoff, kind, best, start, jobs)
    log = [{"step": "start", "config": best, "tag": best_tag, "score": best_s}]
    for step, variants in STEPS:
        rows = []
        for v in variants:
            cfg = {**best, **v}
            tag, s, res = run(cutoff, kind, cfg, start, jobs)
            rows.append({"variant": v, "config": cfg, "tag": tag, "score": s,
                         "gain_vs_best": round(1 - s / best_s, 4), **res})
        win = min(rows, key=lambda r: r["score"])
        adopt = win["score"] <= best_s * (1 - MIN_GAIN)
        if adopt:
            best, best_tag, best_s = win["config"], win["tag"], win["score"]
        log.append({"step": step, "results": rows, "adopted": win["variant"] if adopt else None})
        print(f"[{kind}] STEP {step}: best variant {win['variant']} gain {win['gain_vs_best']:.2%} "
              f"-> {'adopted' if adopt else 'not adopted (< 2 %)'}", flush=True)
    return {"criterion": "RMSE_daily_mean" if kind == "point" else "pinball_mean", "steps": log,
            "final_config": best, "final_tag": best_tag, "final_score": best_s}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", default="D-3")
    ap.add_argument("--kind", default="both", choices=["point", "quantile", "both"])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--fresh-start", action="store_true", help="recompute the start configuration here")
    a = ap.parse_args()
    global FRESH_START
    FRESH_START = a.fresh_start
    out = REPO / "reports" / "nn_tuning" / f"{a.cutoff}_level.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    res.update({"tuning_days": DAYS, "min_gain": MIN_GAIN})
    for kind in (["point", "quantile"] if a.kind == "both" else [a.kind]):
        res[kind] = tune(a.cutoff, kind, a.jobs)
    out.write_text(json.dumps(res, indent=1, default=str))
    print("WROTE", out.relative_to(REPO))
    for kind in ("point", "quantile"):
        if kind in res:
            print(f"FINAL {kind}: {json.dumps(res[kind]['final_config'])} score {res[kind]['final_score']}")


if __name__ == "__main__":
    main()
