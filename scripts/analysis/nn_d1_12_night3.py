"""D-1_12 night round 3, 15./16.12.2026 (list and rule fixed after round 2, before any round-3 result).

Round 1: quantile variants with the residual target (Q1 exaa_mtu, Q2 exaa_smooth) had autumn pinball -0.2 / +2.4 %
but December 95-% widths of 544 / 482 EUR/MWh (Q0 121), i.e. the conformal calibration (CQR) blew up.
Round 3 tests one variant against Q0 (= V4 quantile):
    Q5  Q2 (level="exaa_smooth") without conformal calibration (conformal=False)
Rule (as round 1): eligible if autumn pinball gain >= +2 %, December >= -2 % and autumn coverage 95 % >= 0.90.
Blend check (reported only, no decision): B6 with the Q5 median instead of the Q0 median.
In-sample in character (autumn seen); no live change without Teja's OK.

Output: reports/nn_tuning/D-1_12_night3.json
Usage (repository root):
    python scripts/analysis/nn_d1_12_night3.py run [--jobs 4]
    python scripts/analysis/nn_d1_12_night3.py evaluate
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
from pipeline.features import exaa as fx  # noqa: E402

QUANT = {"Q0": {}, "Q5": {"level": "exaa_smooth", "conformal": False}}


def run(jobs: int) -> None:
    out = n1.run_dir("quantile", "Q5")
    if (out / "meta.json").exists():
        print("skip Q5 (done)")
        return
    cfg = {**n1.Q0, **QUANT["Q5"]}
    tag = str(out.relative_to(REPO / "results" / "nn_backtest" / n1.CUTOFF))
    print(f"=== quantile Q5: {cfg}", flush=True)
    subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", n1.CUTOFF, "--days", n1.DAYS,
                           "--jobs", str(jobs), "--config", json.dumps(cfg), "--out-tag", tag], cwd=REPO)


def evaluate() -> dict:
    res = {"rules": __doc__.split("Usage")[0].strip(), "sets": n1.SETS, "quantile": n1._nn("quantile", QUANT, "Q0")}
    p0 = base._read(base._file("point", n1.run_dir("point", "P0")))
    idx, y = p0.index, p0["y_true"]
    days = idx.get_level_values(0)
    m = fx.exaa_canonical()
    pos = {d: i for i, d in enumerate(m.index)}
    r = np.array([pos.get(d, -1) for d in days])
    mtu0 = idx.get_level_values(1).to_numpy().astype(int) - 1
    exaa = pd.Series(np.where(r >= 0, m.to_numpy()[np.maximum(r, 0), mtu0], np.nan), index=idx)
    lear = n1._lear().reindex(idx)
    stale = pd.Series(fx.auction_age(days) >= 2, index=idx)
    out = {}
    for v in QUANT:
        q = base._read(base._file("quantile", n1.run_dir("quantile", v)))["q0.500"].reindex(idx)
        b = ((q + lear + exaa) / 3).where(~stale, (q + lear) / 2)
        d = (((y - b) ** 2).groupby(level=0).mean() ** 0.5).dropna()
        out[f"B6_{v}"] = {s: round(float(d.loc[lo:hi].mean()), 3) for s, (lo, hi) in n1.SETS.items()}
    res["blend_check"] = out
    print("blend check", json.dumps(out))
    path = REPO / "reports" / "nn_tuning" / "D-1_12_night3.json"
    path.write_text(json.dumps(res, indent=1, default=str))
    print("wrote", path.relative_to(REPO))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate"])
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args(argv)
    run(a.jobs) if a.step == "run" else evaluate()


if __name__ == "__main__":
    main()
