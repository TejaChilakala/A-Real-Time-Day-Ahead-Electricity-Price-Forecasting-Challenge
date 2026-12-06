"""D-2 point NN: day-level architectures vs the slot MLP (experiment, list and rule fixed 06.12.2026 before any run;
Teja: "erst ein Tages-MLP, dann ein BiLSTM, erstmal nur Punkt D-2, Merkmale alles gleich").

Question: the slot MLP forecasts each of the 96 quarter-hours separately (it sees only its own slot plus daily
aggregates). Does a network that sees and forecasts the whole delivery day jointly reduce the error, in particular
the profile errors (NN amplitude 0.78, shape 18-26 % of the MSE, reports/d2_error_anatomy/)?

Base (frozen) = live point configuration of D-2 (reports/nn_tuning/D-2_point.json live_config: round-2 P4 + gas).
Variants (only Config.arch changes; same 42 input columns, scaling, MSE loss, 28-day hold-out with early stopping,
refit, bias shift, dropout 0.1, weight decay 1e-3, Adam 1e-3, 5 seeds; pipeline/nn/model.py):
  DM  arch="day"     day MLP: shared slot encoder 42 -> 16 (ReLU), concatenated 96 x 16 -> 128 (ReLU, dropout) -> 96
  BL  arch="bilstm"  BiLSTM over MTU 1..96, 64 units per direction, linear head 128 -> 1 per slot
  Sizes (DAY_ENC 16, DAY_HIDDEN 128, LSTM_HIDDEN 64, DAY_BATCH 16 days) fixed before any run, not tuned.

Sets (as round 4): tune 01.09.-31.10.2026 (n = 61), check November (n = 30), summer 05.06.-31.08.2026 (n = 88).
All three were used for earlier D-2 decisions: every number is in-sample; the live test from 10.12.2026 is the only
independent test.
Criterion: RMSE per day (mean over days).
Rule (as round 4, point): eligible if tune gain >= 2 %, check gain >= -2 % and summer gain >= -2 %.
If both are eligible, the one with the larger tune gain. Eligible does not mean live: a switch of the live model needs
Teja's explicit decision (deviates from the decision of 02.12.2026: MLP, LSTM only as fallback).
Tests vs base on daily MSE: GW two-sided, Holm over the 2 variants per set.
Diagnostics (descriptive, d2_error_anatomy.day_frame): MSE shares level / amplitude / shape, median ratio of the
intraday standard deviation forecast / actual (amplitude, 1 = right), median daily correlation (shape).
Base: re-run on the current feature cache with `run --only base,DM,BL` (results/nn_backtest/D-2/point/arch/base);
if that run is absent for a period, the round-4 base is used (results/nn_backtest/D-2/point/round4/base, identical
config and 42 inputs, slot-MLP code path unchanged, but possibly an older feature cache). evaluate checks that base and
variants have identical actual prices and warns otherwise (a changed feature cache is not detected beyond that).
Variant runs: results/nn_backtest/D-2/point/arch/<V>/{autumn,summer}. Output: reports/nn_tuning/D-2_point_arch.json
The decision needs both periods; with autumn only (tune + check) it is reported as pending.

Usage (repository root, D-2 feature cache present):
    python scripts/analysis/nn_d2_arch.py run [--jobs 8] [--only DM,BL] [--periods autumn,summer]
    python scripts/analysis/nn_d2_arch.py evaluate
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
from d2_error_anatomy import day_frame  # noqa: E402
from nn_d2_variants import _daily, _gw, _holm, _read  # noqa: E402

NB = REPO / "results" / "nn_backtest" / "D-2"
OUT = REPO / "reports" / "nn_tuning" / "D-2_point_arch.json"
SETS = {"tune": ("2026-09-01", "2026-10-31"), "check": ("2026-11-01", "2026-11-30"),
        "summer": ("2026-06-05", "2026-08-31")}
PERIOD_DAYS = {"autumn": "2026-09-01:2026-11-30", "summer": "2026-06-05:2026-08-31"}
MIN_GAIN, MAX_LOSS = 0.02, -0.02
BASE_CFG = {"target": "level", "weight_decay": 0.001, "loss": "mse", "bias_shift": True, "dropout": 0.1,
            "dwind": True, "gas": "level"}
VARIANTS = {"base": {}, "DM": {"arch": "day"}, "BL": {"arch": "bilstm"}}
PERIOD_SETS = {"autumn": ("tune", "check"), "summer": ("summer",)}


def run_dir(v: str, period: str, fresh: bool = False) -> Path:
    d = NB / "point" / "arch" / v / period
    if v == "base" and not fresh and not (d / "meta.json").exists():
        return NB / "point" / "round4" / "base" / period  # fallback: round-4 base
    return d


def run(jobs: int, only: list[str], periods: list[str]) -> None:
    for v in only:
        for period in periods:
            days = PERIOD_DAYS[period]
            out = run_dir(v, period, fresh=True)
            if (out / "meta.json").exists():
                print(f"skip {v} {period} (done)", flush=True)
                continue
            cfg = {**BASE_CFG, **VARIANTS[v]}
            print(f"=== {v} {period}: {cfg}", flush=True)
            subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", "D-2", "--days", days,
                                   "--jobs", str(jobs), "--seeds", "5", "--config", json.dumps(cfg),
                                   "--out-tag", str(out.relative_to(NB))], cwd=REPO)


def _data(v: str, periods: list[str]) -> pd.DataFrame:
    return pd.concat([_read(run_dir(v, p) / "mlp_point.csv") for p in periods]).sort_index()


def _period(d: pd.DataFrame, s: str) -> pd.DataFrame:
    lo, hi = SETS[s]
    days = d.index.get_level_values(0)
    return d[(days >= lo) & (days <= hi)]


def _profile(d: pd.DataFrame) -> dict:
    f = day_frame(d["y_true"], d["y_pred"])
    tot = f["mse"].sum()
    return {"share_level": round(float(f["c_level"].sum() / tot), 3), "share_amplitude": round(float(f["c_amp"].sum() / tot), 3),
            "share_shape": round(float(f["c_shape"].sum() / tot), 3),
            "amplitude_ratio_median": round(float((f["sp"] / f["sy"]).median()), 3),
            "shape_corr_median": round(float(f["rho"].median()), 3)}


def evaluate() -> dict:
    periods = [p for p in PERIOD_DAYS if all((run_dir(v, p) / "meta.json").exists() for v in ("base", "DM", "BL"))]
    if not periods:
        sys.exit("no period with base, DM and BL runs: python scripts/analysis/nn_d2_arch.py run --periods autumn")
    names = list(VARIANTS)
    data = {v: _data(v, periods) for v in names}
    res_base = {p: str(run_dir("base", p).relative_to(NB)) for p in periods}
    print("base runs:", res_base)
    for v in names[1:]:
        common = data["base"].index.intersection(data[v].index)
        dy = (data["base"].loc[common, "y_true"] - data[v].loc[common, "y_true"]).abs().max()
        if dy > 1e-6:
            print(f"WARNING: actual prices of base and {v} differ (max {dy:.3f} EUR/MWh): feature cache changed")
    res = {"rules": __doc__.split("Usage")[0].strip(), "base_config": BASE_CFG, "variants": VARIANTS,
           "fit_s_median": {v: json.loads((run_dir(v, periods[0]) / "meta.json").read_text())["fit_s_median"]
                            for v in names}}
    sets = [s for p in periods for s in PERIOD_SETS[p]]
    res["periods"], res["base_runs"] = periods, res_base
    for s in sets:
        loss = {v: _daily("point", _period(d, s)) for v, d in data.items()}
        common = sorted(set.intersection(*(set(x.index) for x in loss.values())))
        if not common:
            sys.exit(f"set {s}: no day with forecasts of all models")
        loss = {v: x.loc[common] for v, x in loss.items()}
        base = float(loss["base"].mean())
        rows, pv = {}, {}
        for v in names:
            m = float(loss[v].mean())
            rows[v] = {"n_days": len(common), "rmse_daily_mean": round(m, 3), "gain_vs_base": round(1 - m / base, 4),
                       **_profile(_period(data[v], s).loc[common])}
            if v != "base":
                pv[v] = _gw(loss[v], loss["base"], "point")
                rows[v]["gw_two_sided_p"] = round(pv[v], 4)
        for v, ph in _holm(pv).items():
            rows[v]["gw_holm_p"] = ph
        res[s] = rows

    def ok(v):
        return res["tune"][v]["gain_vs_base"] >= MIN_GAIN and all(res[s][v]["gain_vs_base"] >= MAX_LOSS
                                                                   for s in ("check", "summer"))
    if len(sets) < len(SETS):
        res["decision"] = {"status": "pending: rule needs tune, check and summer", "sets_done": sets}
        OUT.write_text(json.dumps(res, indent=1, default=str))
        for s in sets:
            print(s, {v: (r["rmse_daily_mean"], r["gain_vs_base"], r.get("gw_holm_p")) for v, r in res[s].items()})
        print("->", res["decision"])
        return res
    eligible = [v for v in names if v != "base" and ok(v)]
    res["decision"] = {"eligible": eligible,
                       "best": max(eligible, key=lambda v: res["tune"][v]["gain_vs_base"]) if eligible else "base",
                       "note": "eligible != live: a switch needs Teja's explicit decision"}
    OUT.write_text(json.dumps(res, indent=1, default=str))
    for s in SETS:
        print(s, {v: (r["rmse_daily_mean"], r["gain_vs_base"], r.get("gw_holm_p")) for v, r in res[s].items()})
    print("->", res["decision"])
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate"])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", default="DM,BL")
    ap.add_argument("--periods", default="autumn", help="autumn and/or summer, comma-separated")
    a = ap.parse_args()
    run(a.jobs, a.only.split(","), a.periods.split(",")) if a.step == "run" else evaluate()
