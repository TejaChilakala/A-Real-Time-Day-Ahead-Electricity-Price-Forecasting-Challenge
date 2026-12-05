"""D-2 point MLP: gas variants on top of the live point configuration (list and rule fixed 05.12.2026 before any run,
Teja OK 05.12.2026).

Motivation (scripts/analysis/d2_error_anatomy.py, autumn 07.10.-30.11.2026, n = 55): the daily level error of every
model correlates with the 7-day gas change (NN P4 r = +0.27, p = 0.044; LEAR 364 r = +0.28, p = 0.035); the live
point MLP has no gas input. Caveat: this diagnosis used the same autumn days as the tuning and check sets below,
so the selection is not independent; the live test 10.12.2026-10.01.2027 is the only independent test.

Base: live point configuration (reports/nn_tuning/D-2_point.json live_config = round-2 P4),
      run results/nn_backtest/D-2/point/round2/P4 (reused).
Variants (one change each):  G1 gas = "level" (gas index of run date - 1)
                             G2 gas = "level+chg" (gas index and its 7-day change)
Rule (as round 2, scripts/analysis/nn_d2_round2.py): tune 01.09.-31.10.2026 (n = 61), check 01.11.-30.11.2026
(n = 30); criterion RMSE per day; eligible: tune gain >= 2 % and check gain >= -2 %; the eligible variant with the
largest tune gain goes live; GW two-sided on daily MSE vs base, Holm over the 2 variants per set.
Runs: results/nn_backtest/D-2/point/gas/<V>/. Output: reports/nn_tuning/D-2_point_gas.json

Usage (repository root):  python scripts/analysis/nn_d2_gas_point.py run [--jobs 4]
                          python scripts/analysis/nn_d2_gas_point.py evaluate
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from nn_d2_variants import _daily, _file, _gw, _holm, _read  # noqa: E402
from nn_d2_round2 import BASE_CFG as R2_BASE, MAX_LOSS, MIN_GAIN, SETS, _period, run_dir as r2_dir  # noqa: E402

DAYS = "2026-09-01:2026-11-30"
BASE_CFG = {**R2_BASE["point"], "dwind": True}  # = live point config (round-2 P4), frozen
BASE_RUN = r2_dir("point", "P4")
VARIANTS = {"G1": {"gas": "level"}, "G2": {"gas": "level+chg"}}
OUT = REPO / "reports" / "nn_tuning" / "D-2_point_gas.json"


def run_dir(v: str) -> Path:
    return BASE_RUN if v == "base" else REPO / "results" / "nn_backtest" / "D-2" / "point" / "gas" / v


def run(jobs: int) -> None:
    for v, over in VARIANTS.items():
        out = run_dir(v)
        if (out / "meta.json").exists():
            print(f"skip {v} (done)", flush=True)
            continue
        cfg = {**BASE_CFG, **over}
        print(f"=== {v}: {cfg}", flush=True)
        subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", "D-2", "--days", DAYS,
                               "--jobs", str(jobs), "--seeds", "5", "--config", json.dumps(cfg),
                               "--out-tag", f"point/gas/{v}"], cwd=REPO)


def evaluate() -> dict:
    names = ["base"] + list(VARIANTS)
    data = {v: _read(_file("point", run_dir(v))) for v in names}
    res = {"rules": __doc__.split("Usage")[0].strip(), "base_config": BASE_CFG,
           "base_run": str(BASE_RUN.relative_to(REPO)), "variants": VARIANTS}
    gains = {}
    for s in SETS:
        loss = {v: _daily("point", _period(d, s)) for v, d in data.items()}
        common = sorted(set.intersection(*(set(x.index) for x in loss.values())))
        loss = {v: x.loc[common] for v, x in loss.items()}
        base = float(loss["base"].mean())
        rows, pv = {}, {}
        for v in names:
            m = float(loss[v].mean())
            rows[v] = {"n_days": len(common), "rmse_daily_mean": round(m, 3), "gain_vs_base": round(1 - m / base, 4)}
            if v != "base":
                pv[v] = _gw(loss[v], loss["base"], "point")
                rows[v]["gw_two_sided_p"] = round(pv[v], 4)
        for v, ph in _holm(pv).items():
            rows[v]["gw_holm_p"] = ph
        gains[s] = {v: rows[v]["gain_vs_base"] for v in names}
        res[s] = rows
    eligible = {v: gains["tune"][v] for v in VARIANTS
                if gains["tune"][v] >= MIN_GAIN and gains["check"][v] >= MAX_LOSS}
    res["eligible"] = eligible
    res["live_choice"] = max(eligible, key=eligible.get) if eligible else "base"
    OUT.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({s: res[s] for s in SETS}, indent=1), "\neligible", eligible, "-> live", res["live_choice"])
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate"])
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    run(a.jobs) if a.step == "run" else evaluate()
