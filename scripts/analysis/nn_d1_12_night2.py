"""D-1_12 night round 2, 15./16.12.2026 (list and rule fixed 15.12.2026 after round 1, before any round-2 result).

Round 1 (scripts/analysis/nn_d1_12_night.py) selected P4 (point NN, level="exaa_smooth"); no quantile variant was
eligible; best blend B6. Round 2 builds on P4 and on B6. All days are seen (autumn) or partly seen live (December),
so this round is in-sample in character; the live test decides. No live change without Teja's OK.

Point NN (base R0 = P4 = V4 point with level="exaa_smooth"):
    P6  P4 without bias_shift                         (P1 vs P0: autumn +2.0 %, December -0.1 %)
    P7  level="exaa_smooth_fresh": smoothed EXAA per MTU only on days with a one-day-old auction, else SDAC level
        (P4 on stale days: 27.4 vs 28.6 for P0, i.e. little gain where EXAA is old)
Submission blends with P4 (no training; LEAR = mean of 3 windows; EXAA = EXAA-naive; stale = auction age >= 2):
    C1  (P4 + LEAR)/2                C2  (P4 + LEAR + EXAA)/3
    C3  (Q0 median + P4 + LEAR + EXAA)/4
    C4  as C3, but (Q0 median + P4 + LEAR)/3 on stale days
    reference: B6 = (Q0 median + LEAR + EXAA)/3, on stale days (Q0 median + LEAR)/2
Rules (fixed before any result): NN variants vs P4, blends vs B6; eligible if autumn gain >= +2 % and December gain
>= -2 %; larger autumn gain wins; RMSE per day, GW two-sided, Holm over the comparisons per day set.
Days: 01.09.-14.12.2026 (autumn 01.09.-30.11., n = 91; December 01.-14.12., n = 14).

Output: reports/nn_tuning/D-1_12_night2.json
Usage (repository root):
    python scripts/analysis/nn_d1_12_night2.py run [--jobs 4]
    python scripts/analysis/nn_d1_12_night2.py evaluate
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

P4 = {**n1.P0, **n1.POINT["P4"]}
POINT = {"P6": {"bias_shift": False}, "P7": {"level": "exaa_smooth_fresh"}}


def run(jobs: int) -> None:
    for v, over in POINT.items():
        out = n1.run_dir("point", v)
        if (out / "meta.json").exists():
            print(f"skip {v} (done)", flush=True)
            continue
        cfg = {**P4, **over}
        tag = str(out.relative_to(REPO / "results" / "nn_backtest" / n1.CUTOFF))
        print(f"=== point {v}: {cfg}", flush=True)
        subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", n1.CUTOFF, "--days", n1.DAYS,
                               "--jobs", str(jobs), "--config", json.dumps(cfg), "--out-tag", tag], cwd=REPO)


def _compare(daily: pd.DataFrame, ref: str, cands: list[str]) -> dict:
    out, gains = {}, {}
    for s, (lo, hi) in n1.SETS.items():
        d = daily.loc[lo:hi].dropna()
        b = d[ref].mean()
        rows, p = {}, {}
        for k in [ref] + cands:
            rows[k] = {"n_days": len(d), "rmse_mean": round(float(d[k].mean()), 3), "gain": round(1 - d[k].mean() / b, 4)}
            if k != ref:
                p[k] = base._gw(d[k], d[ref], "point")
                rows[k]["gw_two_sided_p"] = round(p[k], 4)
        for k, ph in base._holm(p).items():
            rows[k]["gw_holm_p"] = ph
        st = pd.Series(fx.auction_age(d.index) >= 2, index=d.index).to_numpy()
        rows["stale_vs_fresh"] = {"n_stale": int(st.sum()), "stale": d[st].mean().round(2).to_dict(),
                                  "fresh": d[~st].mean().round(2).to_dict()}
        gains[s] = {k: rows[k]["gain"] for k in cands}
        out[s] = rows
    elig = {k: gains["autumn"][k] for k in cands
            if gains["autumn"][k] >= n1.MIN_GAIN and gains["december"][k] >= n1.MAX_LOSS}
    out["eligible"], out["choice"] = elig, (max(elig, key=elig.get) if elig else ref)
    print(ref, "->", out["choice"], json.dumps(gains), flush=True)
    return out


def evaluate() -> dict:
    f = {v: base._read(base._file("point", n1.run_dir("point", v))) for v in ("P0", "P4", *POINT)}
    q0 = base._read(base._file("quantile", n1.run_dir("quantile", "Q0")))
    idx = f["P4"].index
    y = f["P4"]["y_true"]
    days = idx.get_level_values(0)
    m = fx.exaa_canonical()
    pos = {d: i for i, d in enumerate(m.index)}
    r = np.array([pos.get(d, -1) for d in days])
    mtu0 = idx.get_level_values(1).to_numpy().astype(int) - 1
    exaa = pd.Series(np.where(r >= 0, m.to_numpy()[np.maximum(r, 0), mtu0], np.nan), index=idx)
    lear = n1._lear().reindex(idx)
    stale = pd.Series(fx.auction_age(days) >= 2, index=idx)
    P, Q = f["P4"]["y_pred"], q0["q0.500"].reindex(idx)
    fc = {v: f[v]["y_pred"].reindex(idx) for v in f}
    fc.update({"B6": ((Q + lear + exaa) / 3).where(~stale, (Q + lear) / 2),
               "C1": (P + lear) / 2, "C2": (P + lear + exaa) / 3, "C3": (Q + P + lear + exaa) / 4,
               "C4": ((Q + P + lear + exaa) / 4).where(~stale, (Q + P + lear) / 3)})
    daily = pd.DataFrame({k: ((y - v) ** 2).groupby(level=0).mean() ** 0.5 for k, v in fc.items()})
    res = {"rules": __doc__.split("Usage")[0].strip(), "sets": n1.SETS,
           "point": _compare(daily, "P4", list(POINT)), "blends": _compare(daily, "B6", ["C1", "C2", "C3", "C4"])}
    out = REPO / "reports" / "nn_tuning" / "D-1_12_night2.json"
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
