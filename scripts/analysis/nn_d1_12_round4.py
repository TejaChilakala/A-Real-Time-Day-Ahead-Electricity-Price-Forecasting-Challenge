"""D-1_12 NN round 4, 22.12.2026 (list and rule fixed before any round-4 result).

Live since 18.12.: point NN P6 (dryButter point), quantile NN V4 = Q0 (dryButter quantiles, B6 member).
Live 18.-21.12. (n = 4): P6 10.75 vs EXAA-naive 10.68; quantile median with weekend level errors (+8.6, +11.9, -11.0).

NN variants (Cloud, 5 seeds, days 01.09.-14.12.2026):
    N1  P6 + exaa_ctx      EXAA price of D at MTU -2..+2 and EXAA daily max/min as extra inputs
    N2  P6 + window=182    training window 182 instead of 364 delivery days
    Q6  Q0 + exaa_ctx
    Q7  Q0 + window=182
Blends (no training):
    N5  dryButter point = (P6 + Q0 median)/2, vs P6
        (post hoc before this list: autumn +3.0 %, December +2.5 %; now tested under the rule)
    B6q6 / B6q7  B6 with Q6 / Q7 median instead of Q0 median, vs B6 (only informative if Q6/Q7 is eligible)
Rule (as rounds 1-3): eligible if autumn gain >= +2 % and December gain >= -2 % vs the reference
(P6 for N1/N2/N5, Q0 for Q6/Q7 with autumn 95 % coverage >= 0.90, B6 for B6q*); larger autumn gain wins.
Point: RMSE per day; quantile: pinball per day; GW two-sided, Holm per comparison family and day set;
days with stale EXAA (auction age >= 2) reported separately. In-sample character (seen days); the live test decides.
No live change without Teja's OK.

Output: reports/nn_tuning/D-1_12_round4.json
Usage (repository root):
    python scripts/analysis/nn_d1_12_round4.py run [--jobs 4]
    python scripts/analysis/nn_d1_12_round4.py evaluate
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))

import nn_d1_12_exaa_age as base  # noqa: E402
import nn_d1_12_night as n1  # noqa: E402
import nn_d1_12_night2 as n2  # noqa: E402
from pipeline.features import exaa as fx  # noqa: E402

P6 = {**n2.P4, **n2.POINT["P6"]}
POINT = {"N1": {"exaa_ctx": True}, "N2": {"window": 182}}
QUANT = {"Q6": {"exaa_ctx": True}, "Q7": {"window": 182}}


def run(jobs: int) -> None:
    for kind, b, variants in (("point", P6, POINT), ("quantile", n1.Q0, QUANT)):
        for v, over in variants.items():
            out = n1.run_dir(kind, v)
            if (out / "meta.json").exists():
                print(f"skip {kind} {v} (done)", flush=True)
                continue
            cfg = {**b, **over}
            tag = str(out.relative_to(REPO / "results" / "nn_backtest" / n1.CUTOFF))
            print(f"=== {kind} {v}: {cfg}", flush=True)
            subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", n1.CUTOFF, "--days",
                                   n1.DAYS, "--jobs", str(jobs), "--config", json.dumps(cfg), "--out-tag", tag],
                                  cwd=REPO)


def evaluate() -> dict:
    point = n1._nn("point", {"P6": {}, **POINT}, "P6")
    quant = n1._nn("quantile", {"Q0": {}, **QUANT}, "Q0")
    p6 = base._read(base._file("point", n1.run_dir("point", "P6")))
    idx, y = p6.index, p6["y_true"]
    days = idx.get_level_values(0)
    m = fx.exaa_canonical()
    pos = {d: i for i, d in enumerate(m.index)}
    r = np.array([pos.get(d, -1) for d in days])
    mtu0 = idx.get_level_values(1).to_numpy().astype(int) - 1
    exaa = pd.Series(np.where(r >= 0, m.to_numpy()[np.maximum(r, 0), mtu0], np.nan), index=idx)
    lear = n1._lear().reindex(idx)
    stale = pd.Series(fx.auction_age(days) >= 2, index=idx)
    qm = {v: base._read(base._file("quantile", n1.run_dir("quantile", v)))["q0.500"].reindex(idx)
          for v in ("Q0", *QUANT)}

    def b6(q):
        return ((q + lear + exaa) / 3).where(~stale, (q + lear) / 2)

    fc = {"P6": p6["y_pred"], "N5": (p6["y_pred"] + qm["Q0"]) / 2, "B6": b6(qm["Q0"]),
          "B6q6": b6(qm["Q6"]), "B6q7": b6(qm["Q7"])}
    daily = pd.DataFrame({k: ((y - v) ** 2).groupby(level=0).mean() ** 0.5 for k, v in fc.items()})
    res = {"rules": __doc__.split("Usage")[0].strip(), "sets": n1.SETS, "point": point, "quantile": quant,
           "dryButter_point_blend": n2._compare(daily, "P6", ["N5"]),
           "ensemble_blend": n2._compare(daily, "B6", ["B6q6", "B6q7"])}
    out = REPO / "reports" / "nn_tuning" / "D-1_12_round4.json"
    out.write_text(json.dumps(res, indent=1, default=str))
    print("wrote", out.relative_to(REPO))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate"])
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args(argv)
    run(a.jobs) if a.step == "run" else evaluate()


if __name__ == "__main__":
    main()
