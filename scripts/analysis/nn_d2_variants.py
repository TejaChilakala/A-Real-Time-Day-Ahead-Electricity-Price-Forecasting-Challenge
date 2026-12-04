"""D-2 NN variants V0-V3, point and quantile MLP (list fixed 04.12.2026 before any result, Teja OK).

    V0  D-3 live configuration + EXAA (exaa_lag1 per MTU + daily mean)      base, runs live
    V1  V0 without EXAA                                                     ablation (hypothesis A), never adopted
    V2  V0 with level = daily mean EXAA price of D-1 (Config level="exaa")   candidate
    V3  V0 with EXAA per MTU only (no daily mean)                            candidate

Quantile base: reports/nn_tuning/D-2.json live_config (level target, CQR, trend + gas);
point base: reports/nn_tuning/D-2_point.json final_config.
All runs cover the delivery days 05.06.-30.11.2026 (rolling, 364-day window ending at D-2, 5 seeds).
Runs: results/nn_backtest/D-2/variants/<V>/ and results/nn_backtest/D-2/point/variants/<V>/.

Evaluation rules, fixed 04.12.2026 before any result (Teja: same split and rule as the D-3 gas variants):
- day sets: tuning 05.06.-31.08.2026 (n = 88) and autumn 01.09.-30.11.2026 (n = 91; seen, exploratory);
- criterion: point RMSE per day, quantile pinball per day (mean over days); gain = 1 - variant / V0;
- V2 or V3 replaces V0 for LIVE if (tuning gain >= 2 % and autumn gain >= -2 %) or (autumn gain >= 2 % and
  tuning gain >= -2 %); among eligible variants the larger mean of both gains wins; at most one change per model;
- V1 (without EXAA) is the ablation for hypothesis A and is never adopted;
- tests on daily losses vs V0 (point: daily MSE): GW (evaluation.evaluation_core.GW_loss, two-sided), Holm over the 3 comparisons
  per model and day set; quantile also coverage and width of the 50/95 % intervals;
- descriptive: D-2 V0 vs D-3 with the same configuration (point: results/nn_backtest/D-3/point/gas_{tune,test}/start,
  quantile: results/nn_backtest/D-3/gas_{tune,test}/G1_gas = D-3 live), paired on common days; not a one-information
  ablation (weather run, lag d-2 and EXAA differ).
Output: reports/nn_tuning/D-2_variants.json

Usage (repository root, feature cache from `python -m pipeline.features.exaa --cutoff D-2`):
    python scripts/analysis/nn_d2_variants.py run [--jobs 4]
    python scripts/analysis/nn_d2_variants.py evaluate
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
from evaluation.evaluation_core import GW_loss  # noqa: E402
from pipeline.nn.backtest import QCOLS, period_summary  # noqa: E402
from pipeline.nn.model import QUANTILES  # noqa: E402

SETS = {"tune": ("2026-06-05", "2026-08-31"), "autumn": ("2026-09-01", "2026-11-30")}
MIN_GAIN, MAX_LOSS = 0.02, -0.02
D3_REF = {"point": {"tune": "point/gas_tune/start", "autumn": "point/gas_test/start"},
          "quantile": {"tune": "gas_tune/G1_gas", "autumn": "gas_test/G1_gas"}}
DAYS = "2026-06-05:2026-11-30"
# Base configurations as used for the runs (04.12.2026), frozen: D-2.json / D-2_point.json changed later (round 2).
QUANTILE = {"target": "level", "holdout": "last", "half_life": None, "weight_decay": 0.001, "conformal": True,
            "trend": True, "gas": "level"}
POINT = {"target": "level", "weight_decay": 0.001, "loss": "mse", "bias_shift": True, "dropout": 0.1}
VARIANTS = {  # name: (config override, --exaa)
    "V0": ({}, "full"),
    "V1": ({}, "none"),
    "V2": ({"level": "exaa"}, "full"),
    "V3": ({}, "mtu"),
}


def run_dir(kind: str, v: str) -> Path:
    return REPO / "results" / "nn_backtest" / "D-2" / ("point/variants" if kind == "point" else "variants") / v


def run(jobs: int) -> None:
    for kind, base in (("point", POINT), ("quantile", QUANTILE)):
        for v, (over, exaa) in VARIANTS.items():
            out = run_dir(kind, v)
            if (out / "meta.json").exists():
                print(f"skip {kind} {v} (done)", flush=True)
                continue
            cfg = {**base, **over}
            tag = str(out.relative_to(REPO / "results" / "nn_backtest" / "D-2"))
            print(f"=== {kind} {v}: {cfg} exaa={exaa}", flush=True)
            subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", "D-2", "--days", DAYS,
                                   "--jobs", str(jobs), "--config", json.dumps(cfg), "--exaa", exaa,
                                   "--out-tag", tag], cwd=REPO)


def _read(f: Path) -> pd.DataFrame:
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def _file(kind: str, d: Path) -> Path:
    return d / ("mlp_point.csv" if kind == "point" else "mlp.csv")


def _daily(kind: str, d: pd.DataFrame) -> pd.Series:
    if kind == "point":
        return ((d["y_true"] - d["y_pred"]) ** 2).groupby(level=0).mean() ** 0.5  # RMSE per day
    y = d["y_true"].to_numpy()
    pin = np.mean([np.maximum(t * (y - d[c]), (t - 1) * (y - d[c])) for c, t in zip(QCOLS, QUANTILES)], axis=0)
    return pd.Series(pin, index=d.index).groupby(level=0).mean()


def _gw(a: pd.Series, b: pd.Series, kind: str) -> float:
    """Two-sided GW p on daily losses; point: daily MSE (= squared daily RMSE), as in nn_gas_tuning.py."""
    e = 2 if kind == "point" else 1
    a, b = a.to_numpy()[:, None] ** e, b.to_numpy()[:, None] ** e
    return float(min(1.0, 2 * min(GW_loss(a, b), GW_loss(b, a))))


def _holm(p: dict) -> dict:
    order = sorted(p, key=p.get)
    out, run_max = {}, 0.0
    for i, k in enumerate(order):
        run_max = max(run_max, min(1.0, (len(order) - i) * p[k]))
        out[k] = round(run_max, 4)
    return out


def _period(d: pd.DataFrame, s: str) -> pd.DataFrame:
    lo, hi = SETS[s]
    days = d.index.get_level_values(0)
    return d[(days >= lo) & (days <= hi)]


def evaluate() -> dict:
    res = {"rules": __doc__.split("Usage")[0].strip(), "sets": SETS}
    for kind in ("point", "quantile"):
        data = {v: _read(_file(kind, run_dir(kind, v))) for v in VARIANTS}
        r = {"configs": {v: json.loads((run_dir(kind, v) / "meta.json").read_text())["config"] | {"exaa": VARIANTS[v][1]}
                         for v in VARIANTS}}
        gains = {}
        for s in SETS:
            loss = {v: _daily(kind, _period(d, s)) for v, d in data.items()}
            common = sorted(set.intersection(*(set(x.index) for x in loss.values())))
            loss = {v: x.loc[common] for v, x in loss.items()}
            base = float(loss["V0"].mean())
            rows, pvals = {}, {}
            for v in VARIANTS:
                m = float(loss[v].mean())
                rows[v] = {"n_days": len(common), "loss_mean": round(m, 3), "gain_vs_V0": round(1 - m / base, 4),
                           **({} if kind == "point" else {k: x for k, x in period_summary(_period(data[v], s)).items()
                                                          if k.startswith(("coverage", "width"))})}
                if v != "V0":
                    pvals[v] = _gw(loss[v], loss["V0"], kind)
                    rows[v]["gw_two_sided_p"] = round(pvals[v], 4)
            for v, ph in _holm(pvals).items():
                rows[v]["gw_holm_p"] = ph
            gains[s] = {v: rows[v]["gain_vs_V0"] for v in VARIANTS}
            # descriptive: D-3 with the same configuration, paired on common days
            f3 = _file(kind, REPO / "results" / "nn_backtest" / "D-3" / D3_REF[kind][s])
            if f3.exists():
                l3 = _daily(kind, _period(_read(f3), s))
                c = sorted(set(l3.index) & set(loss["V0"].index))
                rows["D-3_same_config"] = {"n_days": len(c), "loss_mean": round(float(l3.loc[c].mean()), 3),
                                           "D-2_V0_loss_mean": round(float(loss["V0"].loc[c].mean()), 3),
                                           "gain_D-2_vs_D-3": round(1 - float(loss["V0"].loc[c].mean())
                                                                    / float(l3.loc[c].mean()), 4),
                                           "gw_two_sided_p": round(_gw(loss["V0"].loc[c], l3.loc[c], kind), 4),
                                           "source": str(f3.relative_to(REPO))}
            r[s] = rows
        eligible = {v: (gains["tune"][v] + gains["autumn"][v]) / 2 for v in ("V2", "V3")
                    if (gains["tune"][v] >= MIN_GAIN and gains["autumn"][v] >= MAX_LOSS)
                    or (gains["autumn"][v] >= MIN_GAIN and gains["tune"][v] >= MAX_LOSS)}
        r["eligible"] = {v: round(g, 4) for v, g in eligible.items()}
        r["live_choice"] = max(eligible, key=eligible.get) if eligible else "V0"
        res[kind] = r
        print(kind, "->", r["live_choice"], json.dumps({s: gains[s] for s in SETS}), flush=True)
    out = REPO / "reports" / "nn_tuning" / "D-2_variants.json"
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
