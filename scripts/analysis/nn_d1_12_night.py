"""D-1_12 night round 15./16.12.2026: NN variants on top of V4 and submission blends (list and rule fixed
15.12.2026 before any result; Teja: test overnight, autumn to December only to save time).

Base = V4 of scripts/analysis/nn_d1_12_exaa_age.py (level="exaa_fresh", exaa_age, exaa_spread), rerun here on the
same days so that every comparison uses identical days and code.

Point NN (base P0 = V4 point):
    P1  without bias_shift                              (bias shift +1.40 on average, November bias -3.57)
    P2  without bias_shift and without dropout          (= the quantile-NN training setup, whose median beat the point NN)
    P3  level="exaa_mtu": residual target y - EXAA price of the same MTU
    P4  level="exaa_smooth": as P3 with a centred 3-MTU mean of the EXAA price
    P5  half_life=90 (exponential sample weights, recent days count more)
Quantile NN (base Q0 = V4 quantile):
    Q1  level="exaa_mtu"     Q2  level="exaa_smooth"     Q3  half_life=90

Submission blends (no training; point forecast = mean of the members; LEAR = mean of the 3 LEAR windows,
results/cutoff_backtest/D-1_12 plus the December run in .../dec; EXAA = EXAA-naive):
    B0  point NN V4 (P0)                       B1  quantile-NN median V4 (Q0)
    B2  (P0 + LEAR)/2   (structure of the live ensemble, with LEAR instead of the SQRA median)
    B3  (Q0 median + LEAR)/2                   B4  (Q0 median + LEAR + EXAA)/3
    B5  (P0 + LEAR + EXAA)/3                   B6  as B4, but (Q0 median + LEAR)/2 on stale-EXAA days (age >= 2)
    B7  (LEAR + EXAA)/2

Days: 01.09.-14.12.2026 (n = 105): autumn 01.09.-30.11. (n = 91, seen) and December 01.-14.12. (n = 14, partly seen live).
Rules (fixed before any result):
- NN variant eligible if autumn gain >= +2 % and December gain >= -2 % vs P0/Q0; quantile also autumn coverage 95 %
  >= 0.90; among eligible the larger autumn gain wins. Point: RMSE per day; quantile: pinball per day.
  GW two-sided, Holm over the 5 (point) / 3 (quantile) comparisons per day set.
- Blends: RMSE per day vs B0 (point NN) and vs B2 (live ensemble structure); same 2 % rule vs B2, reported with GW
  (Holm over B3-B7). Blend days = days with all members (autumn n = 91; December only where LEAR exists).
- Everything here is in-sample in character (autumn seen, configuration chosen on it); the live test decides.
  No live change without Teja's OK.
Output: reports/nn_tuning/D-1_12_night.json

Usage (repository root):
    python scripts/analysis/nn_d1_12_night.py run [--jobs 4]
    python scripts/analysis/nn_d1_12_night.py evaluate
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
from pipeline.features import exaa as fx  # noqa: E402
from pipeline.nn.backtest import period_summary  # noqa: E402

CUTOFF = "D-1_12"
DAYS = "2026-09-01:2026-12-14"
SETS = {"autumn": ("2026-09-01", "2026-11-30"), "december": ("2026-12-01", "2026-12-14")}
MIN_GAIN, MAX_LOSS, MIN_COV95 = 0.02, -0.02, 0.90
P0 = {**base.POINT, **base.VARIANTS["V4"]}
Q0 = {**base.QUANTILE, **base.VARIANTS["V4"]}
POINT = {"P0": {}, "P1": {"bias_shift": False}, "P2": {"bias_shift": False, "dropout": 0.0},
         "P3": {"level": "exaa_mtu"}, "P4": {"level": "exaa_smooth"}, "P5": {"half_life": 90}}
QUANT = {"Q0": {}, "Q1": {"level": "exaa_mtu"}, "Q2": {"level": "exaa_smooth"}, "Q3": {"half_life": 90}}
LEAR_DIRS = [REPO / "results" / "cutoff_backtest" / CUTOFF, REPO / "results" / "cutoff_backtest" / CUTOFF / "dec"]


def run_dir(kind: str, v: str) -> Path:
    return REPO / "results" / "nn_backtest" / CUTOFF / ("point/night" if kind == "point" else "night") / v


def run(jobs: int, only: list[str] | None = None) -> None:
    for kind, b, variants in (("point", P0, POINT), ("quantile", Q0, QUANT)):
        for v, over in variants.items():
            if only and v not in only:
                continue
            out = run_dir(kind, v)
            if (out / "meta.json").exists():
                print(f"skip {kind} {v} (done)", flush=True)
                continue
            cfg = {**b, **over}
            tag = str(out.relative_to(REPO / "results" / "nn_backtest" / CUTOFF))
            print(f"=== {kind} {v}: {cfg}", flush=True)
            subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", CUTOFF, "--days", DAYS,
                                   "--jobs", str(jobs), "--config", json.dumps(cfg), "--out-tag", tag], cwd=REPO)


def _period(d, s):
    lo, hi = SETS[s]
    days = d.index.get_level_values(0)
    return d[(days >= lo) & (days <= hi)]


def _nn(kind: str, variants: dict, ref: str) -> dict:
    data = {v: base._read(base._file(kind, run_dir(kind, v))) for v in variants}
    out, gains, cov = {}, {}, {}
    for s in SETS:
        loss = {v: base._daily(kind, _period(d, s)) for v, d in data.items()}
        common = sorted(set.intersection(*(set(x.index) for x in loss.values())))
        loss = {v: x.loc[common] for v, x in loss.items()}
        b = float(loss[ref].mean())
        rows, p = {}, {}
        for v in variants:
            m = float(loss[v].mean())
            rows[v] = {"n_days": len(common), "loss_mean": round(m, 3), "gain": round(1 - m / b, 4)}
            if kind == "quantile":
                rows[v].update({k: x for k, x in period_summary(_period(data[v], s)).items()
                                if k.startswith(("coverage", "width"))})
            if v != ref:
                p[v] = base._gw(loss[v], loss[ref], kind)
                rows[v]["gw_two_sided_p"] = round(p[v], 4)
        for v, ph in base._holm(p).items():
            rows[v]["gw_holm_p"] = ph
        rows["stale_vs_fresh"] = base._stale_split(loss)
        gains[s] = {v: rows[v]["gain"] for v in variants}
        cov[s] = {v: rows[v].get("coverage_95") for v in variants}
        out[s] = rows
    elig = {v: gains["autumn"][v] for v in variants if v != ref and gains["autumn"][v] >= MIN_GAIN
            and gains["december"][v] >= MAX_LOSS and (kind == "point" or (cov["autumn"][v] or 0) >= MIN_COV95)}
    out["eligible"] = elig
    out["choice"] = max(elig, key=elig.get) if elig else ref
    print(kind, "->", out["choice"], json.dumps(gains), flush=True)
    return out


def _lear() -> pd.Series:
    parts = []
    for d in LEAR_DIRS:
        if not (d / "lear_d56.csv").exists():
            continue
        f = [base._read(d / f"lear_d{w}.csv")["y_pred"] for w in (56, 112, 364)]
        parts.append(pd.concat(f, axis=1).dropna().mean(axis=1))
    s = pd.concat(parts)
    return s[~s.index.duplicated(keep="first")].sort_index()


def _blends() -> dict:
    p0 = base._read(base._file("point", run_dir("point", "P0")))
    q0 = base._read(base._file("quantile", run_dir("quantile", "Q0")))
    y = p0["y_true"]
    days = p0.index.get_level_values(0)
    m = fx.exaa_canonical()
    pos = {d: i for i, d in enumerate(m.index)}
    r = np.array([pos.get(d, -1) for d in days])
    mtu0 = p0.index.get_level_values(1).to_numpy().astype(int) - 1
    exaa = pd.Series(np.where(r >= 0, m.to_numpy()[np.maximum(r, 0), mtu0], np.nan), index=p0.index)
    lear = _lear().reindex(p0.index)
    stale = pd.Series(fx.auction_age(days) >= 2, index=p0.index)
    P, Q = p0["y_pred"], q0["q0.500"].reindex(p0.index)
    B = {"B0": P, "B1": Q, "B2": (P + lear) / 2, "B3": (Q + lear) / 2, "B4": (Q + lear + exaa) / 3,
         "B5": (P + lear + exaa) / 3, "B6": ((Q + lear + exaa) / 3).where(~stale, (Q + lear) / 2),
         "B7": (lear + exaa) / 2}
    daily = pd.DataFrame({k: ((y - f) ** 2).groupby(level=0).mean() ** 0.5 for k, f in B.items()}).dropna()
    out = {}
    for s, (lo, hi) in SETS.items():
        d = daily.loc[lo:hi]
        rows, p = {}, {}
        for k in B:
            rows[k] = {"n_days": len(d), "rmse_mean": round(float(d[k].mean()), 3),
                       "gain_vs_B0": round(1 - d[k].mean() / d["B0"].mean(), 4),
                       "gain_vs_B2": round(1 - d[k].mean() / d["B2"].mean(), 4)}
            if k not in ("B0", "B1", "B2") and len(d) > 5:
                p[k] = base._gw(d[k], d["B2"], "point")
                rows[k]["gw_vs_B2_p"] = round(p[k], 4)
        for k, ph in base._holm(p).items():
            rows[k]["gw_vs_B2_holm_p"] = ph
        st = pd.Series(fx.auction_age(d.index) >= 2, index=d.index)
        rows["stale_vs_fresh"] = {"n_stale": int(st.sum()), "stale": d[st.to_numpy()].mean().round(2).to_dict(),
                                  "fresh": d[~st.to_numpy()].mean().round(2).to_dict()}
        out[s] = rows
    print("blends", json.dumps({s: {k: out[s][k]["rmse_mean"] for k in B} for s in SETS}), flush=True)
    return out


def evaluate() -> dict:
    res = {"rules": __doc__.split("Usage")[0].strip(), "sets": SETS,
           "point": _nn("point", POINT, "P0"), "quantile": _nn("quantile", QUANT, "Q0"), "blends": _blends()}
    out = REPO / "reports" / "nn_tuning" / "D-1_12_night.json"
    out.write_text(json.dumps(res, indent=1, default=str))
    print("wrote", out.relative_to(REPO))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate"])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--variants", nargs="*", help="run only these variants, e.g. P0 Q0")
    a = ap.parse_args(argv)
    run(a.jobs, a.variants) if a.step == "run" else evaluate()


if __name__ == "__main__":
    main()
