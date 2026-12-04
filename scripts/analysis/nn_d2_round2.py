"""D-2 NN round 2: variants for the point and quantile MLP, tuned on autumn (list fixed 04.12.2026 before any result,
Teja OK 04.12.2026: tuning on 01.09.-31.10., check on November; the live test 10.12.2026-10.01.2027 is then the only
independent test, all backtest numbers of the chosen models are in-sample).

Motivation (diagnosis 04.12.2026, D-2 autumn, n = 91): 63 % of the point MSE is the daily level error; the level error
correlates with the daily wind change vs the anchor day D-1 (r = -0.38; summer -0.09); the bias changes sign by month
(Sep -8.9, Oct +10.1, Nov -8.7); the quantile width hardly follows the daily difficulty (r = 0.09).

Bases (= current live configurations, runs from scripts/analysis/nn_d2_variants.py, reused):
    point     results/nn_backtest/D-2/point/variants/V0   (reports/nn_tuning/D-2_point.json final_config)
    quantile  results/nn_backtest/D-2/variants/V2         (reports/nn_tuning/D-2.json live_config)
Variants (one change each vs the base):
    point     P1 bias_shift off | P2 weight_decay 1e-4 and dropout 0 | P3 half_life 60 | P4 dwind | P5 10 seeds
    quantile  Q1 conformal off  | Q2 half_life 60 | Q3 dwind | Q4 10 seeds
    (dwind = daily wind change land/offshore vs the previous delivery day, pipeline/nn/features.py)
Rules:
- sets: tune 01.09.-31.10.2026 (n = 61), check 01.11.-30.11.2026 (n = 30); criterion point RMSE per day, quantile
  pinball per day (means over days); gain = 1 - variant / base;
- eligible: tune gain >= 2 % and check gain >= -2 %; the eligible variant with the largest tune gain is chosen;
- if two or more variants are eligible, step "combo" runs all eligible changes together; the combination replaces
  the single choice if its tune gain is larger and its check gain >= -2 %;
- tests vs base on daily losses (point: daily MSE): GW two-sided, Holm over the variants per model and set;
  quantile also coverage and width of the 50/95 % intervals.
Runs: results/nn_backtest/D-2/round2/<V>/ and results/nn_backtest/D-2/point/round2/<V>/.
Output: reports/nn_tuning/D-2_round2.json

Usage (repository root, D-2 feature cache from `python -m pipeline.features.exaa --cutoff D-2`):
    python scripts/analysis/nn_d2_round2.py run [--jobs 8]
    python scripts/analysis/nn_d2_round2.py evaluate        # also prints whether a "combo" run is needed
    python scripts/analysis/nn_d2_round2.py combo [--jobs 8] && python scripts/analysis/nn_d2_round2.py evaluate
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
from nn_d2_variants import _daily, _file, _gw, _holm, _read, run_dir as v1_dir  # noqa: E402
from pipeline.nn.backtest import period_summary  # noqa: E402

SETS = {"tune": ("2026-09-01", "2026-10-31"), "check": ("2026-11-01", "2026-11-30")}
MIN_GAIN, MAX_LOSS = 0.02, -0.02
DAYS = "2026-09-01:2026-11-30"
NNT = REPO / "reports" / "nn_tuning"
# Base configurations = live configurations before round 2 (frozen; D-2.json / D-2_point.json now carry dwind).
BASE_CFG = {"point": {"target": "level", "weight_decay": 0.001, "loss": "mse", "bias_shift": True, "dropout": 0.1},
            "quantile": {"target": "level", "holdout": "last", "half_life": None, "weight_decay": 0.001,
                         "conformal": True, "trend": True, "gas": "level", "level": "exaa"}}
BASE_RUN = {"point": v1_dir("point", "V0"), "quantile": v1_dir("quantile", "V2")}
VARIANTS = {  # name: (config override, seeds)
    "point": {"P1": ({"bias_shift": False}, 5), "P2": ({"weight_decay": 1e-4, "dropout": 0.0}, 5),
              "P3": ({"half_life": 60}, 5), "P4": ({"dwind": True}, 5), "P5": ({}, 10)},
    "quantile": {"Q1": ({"conformal": False}, 5), "Q2": ({"half_life": 60}, 5), "Q3": ({"dwind": True}, 5),
                 "Q4": ({}, 10)},
}
OUT = NNT / "D-2_round2.json"


def run_dir(kind: str, v: str) -> Path:
    if v == "base":
        return BASE_RUN[kind]
    return REPO / "results" / "nn_backtest" / "D-2" / ("point/round2" if kind == "point" else "round2") / v


def _run(kind: str, v: str, over: dict, seeds: int, jobs: int) -> None:
    out = run_dir(kind, v)
    if (out / "meta.json").exists():
        print(f"skip {kind} {v} (done)", flush=True)
        return
    cfg = {**BASE_CFG[kind], **over}
    tag = str(out.relative_to(REPO / "results" / "nn_backtest" / "D-2"))
    print(f"=== {kind} {v}: {cfg} seeds={seeds}", flush=True)
    subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", "D-2", "--days", DAYS,
                           "--jobs", str(jobs), "--seeds", str(seeds), "--config", json.dumps(cfg),
                           "--out-tag", tag], cwd=REPO)


def run(jobs: int) -> None:
    for kind, vs in VARIANTS.items():
        for v, (over, seeds) in vs.items():
            _run(kind, v, over, seeds, jobs)


def _period(d: pd.DataFrame, s: str) -> pd.DataFrame:
    lo, hi = SETS[s]
    days = d.index.get_level_values(0)
    return d[(days >= lo) & (days <= hi)]


def _combo(kind: str, eligible: list[str]) -> tuple[dict, int]:
    over, seeds = {}, 5
    for v in eligible:
        o, s = VARIANTS[kind][v]
        over |= o
        seeds = max(seeds, s)
    return over, seeds


def combo(jobs: int) -> None:
    res = json.loads(OUT.read_text())
    for kind in VARIANTS:
        el = res[kind]["eligible"]
        if len(el) >= 2:
            _run(kind, "combo", *_combo(kind, sorted(el)), jobs)
        else:
            print(f"{kind}: {len(el)} eligible variant(s), no combo run", flush=True)


def evaluate() -> dict:
    res = {"rules": __doc__.split("Usage")[0].strip(), "sets": SETS}
    for kind, vs in VARIANTS.items():
        names = ["base"] + list(vs) + (["combo"] if (run_dir(kind, "combo") / "meta.json").exists() else [])
        data = {v: _read(_file(kind, run_dir(kind, v))) for v in names}
        r = {"base_config": BASE_CFG[kind], "base_run": str(BASE_RUN[kind].relative_to(REPO)),
             "variants": {v: {"override": vs[v][0], "seeds": vs[v][1]} for v in vs}}
        gains = {}
        for s in SETS:
            loss = {v: _daily(kind, _period(d, s)) for v, d in data.items()}
            common = sorted(set.intersection(*(set(x.index) for x in loss.values())))
            loss = {v: x.loc[common] for v, x in loss.items()}
            base = float(loss["base"].mean())
            rows, pvals = {}, {}
            for v in names:
                m = float(loss[v].mean())
                rows[v] = {"n_days": len(common), "loss_mean": round(m, 3), "gain_vs_base": round(1 - m / base, 4),
                           **({} if kind == "point" else {k: x for k, x in period_summary(_period(data[v], s)).items()
                                                          if k.startswith(("coverage", "width"))})}
                if v != "base":
                    pvals[v] = _gw(loss[v], loss["base"], kind)
                    rows[v]["gw_two_sided_p"] = round(pvals[v], 4)
            for v, ph in _holm(pvals).items():
                rows[v]["gw_holm_p"] = ph
            gains[s] = {v: rows[v]["gain_vs_base"] for v in names}
            r[s] = rows
        ok = lambda v: gains["tune"][v] >= MIN_GAIN and gains["check"][v] >= MAX_LOSS  # noqa: E731
        eligible = {v: gains["tune"][v] for v in vs if ok(v)}
        r["eligible"] = {v: round(g, 4) for v, g in eligible.items()}
        choice = max(eligible, key=eligible.get) if eligible else "base"
        if "combo" in names:
            r["combo"] = {"members": sorted(eligible), "override": _combo(kind, sorted(eligible))[0]}
            if eligible and gains["tune"]["combo"] > gains["tune"][choice] and gains["check"]["combo"] >= MAX_LOSS:
                choice = "combo"
        elif len(eligible) >= 2:
            r["combo_pending"] = sorted(eligible)
        r["live_choice"] = choice
        res[kind] = r
        print(kind, "->", choice, json.dumps({s: gains[s] for s in SETS}),
              "| combo run needed:" if "combo_pending" in r else "", r.get("combo_pending", ""), flush=True)
    OUT.write_text(json.dumps(res, indent=1, default=str))
    print("wrote", OUT.relative_to(REPO))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate", "combo"])
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args(argv)
    {"run": lambda: run(a.jobs), "evaluate": evaluate, "combo": lambda: combo(a.jobs)}[a.step]()


if __name__ == "__main__":
    main()
