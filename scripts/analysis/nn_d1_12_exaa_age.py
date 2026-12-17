"""D-1_12 NN variants V0-V4: EXAA age, EXAA level anchor, previous-day spread (list and rule fixed 15.12.2026
before any result; Teja: "EXAA Alter als Merkmal umsetzen, level exaa").

Motivation (live 10.-15.12.2026, n = 6; backtest autumn n = 91): our D-1_12 models fail on days whose EXAA price is
stale (Monday 14.12.: EXAA from the Friday auction, daily mean 256 vs SDAC 200; RMSE BigG 60.2, dryButter 78.2).
Backtest autumn, point NN RMSE per day Monday 37.8 vs 12.9-14.7 Tue-Fri; level="exaa" alone barely changes Mondays
(36.8). The EXAA age tells the network when the EXAA price is old; the previous-day spread SDAC - EXAA of D-1 gives the
direction (Monday spread vs Sunday spread: r = 0.48, slope 0.84, n = 63).

    V0  current live configuration (reports/nn_tuning/D-1_12[_point].json final_config)    base
    V1  V0 + level = daily mean EXAA price of D (Config level="exaa")                       candidate
    V2  V1 + EXAA age (exaa_age = days between auction and delivery day, exaa_stale = age >= 2)
    V3  V2 + previous-day spread (exspread1 per MTU = SDAC(D-1) - EXAA(D-1), plus its daily mean)
    V4  V3, but level = EXAA of D only if age == 1, else SDAC daily mean of D-1 (level="exaa_fresh")

Auction calendar (pipeline/features/exaa.auction_age): auction on Austrian working days (Mon-Fri, not a public holiday
in holidays.Austria); the auction of the last working day <= D-1 covers D. ASSUMPTION, not verified (exaa.at not
reachable from the cloud): the working day before a holiday clears all days up to the next working day; 24.12. and
31.12. count as working days.

Runs: delivery days 05.06.-14.12.2026, rolling 364-day window ending at D-1 (shorter before 26.10.2026 because the
ICON-D2 06 UTC history starts 26.10.2025), 5 seeds, results/nn_backtest/D-1_12/[point/]exaa_age/<V>/.

Evaluation rules, fixed 15.12.2026 before any result:
- day sets: summer 05.06.-31.08.2026 (n = 88; not used before for any D-1_12 decision), autumn 01.09.-30.11.2026
  (n = 91; seen: D-1_12 configuration and the level="exaa" run were looked at), December 01.-14.12.2026 (n = 14;
  control, partly seen live);
- criterion: point RMSE per day, quantile pinball per day (mean over days); gain = 1 - variant / V0;
- a variant is eligible for LIVE if (summer gain >= 2 % and autumn gain >= -2 %) or (autumn gain >= 2 % and
  summer gain >= -2 %), and December gain >= -2 %; quantile additionally autumn 95 % coverage >= 0.90;
  among eligible variants the larger mean of summer and autumn gain wins; at most one change per model;
- tests on daily losses vs V0 (point: daily MSE): GW two-sided (evaluation.evaluation_core.GW_loss), Holm over the
  4 comparisons per model and day set; quantile also coverage and width of the 50/95 % intervals;
- reported separately (descriptive, no decision): days with stale EXAA (age >= 2: Sunday, Monday, after holidays)
  vs fresh days, per day set and pooled over summer + autumn + December.
- LEAR gets the same information afterwards (fairness rule), only if an NN variant is adopted.
Output: reports/nn_tuning/D-1_12_exaa_age.json

Usage (repository root, feature cache from `python -m pipeline.features.icon_d1 --cutoff D-1_12`):
    python scripts/analysis/nn_d1_12_exaa_age.py run [--jobs 4] [--only point|quantile]
    python scripts/analysis/nn_d1_12_exaa_age.py evaluate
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
from pipeline.features.exaa import auction_age  # noqa: E402
from pipeline.nn.backtest import QCOLS, period_summary  # noqa: E402
from pipeline.nn.model import QUANTILES  # noqa: E402

CUTOFF = "D-1_12"
SETS = {"summer": ("2026-06-05", "2026-08-31"), "autumn": ("2026-09-01", "2026-11-30"),
        "december": ("2026-12-01", "2026-12-14")}
DAYS = "2026-06-05:2026-12-14"
MIN_GAIN, MAX_LOSS, MIN_COV95 = 0.02, -0.02, 0.90
# Base configurations frozen 15.12.2026 (= final_config in reports/nn_tuning/D-1_12.json / D-1_12_point.json).
QUANTILE = {"target": "level", "holdout": "last", "weight_decay": 0.001, "conformal": True, "trend": True,
            "gas": "level", "dwind": True}
POINT = {"target": "level", "weight_decay": 0.001, "loss": "mse", "bias_shift": True, "dropout": 0.1,
         "dwind": True, "gas": "level"}
VARIANTS = {
    "V0": {},
    "V1": {"level": "exaa"},
    "V2": {"level": "exaa", "exaa_age": True},
    "V3": {"level": "exaa", "exaa_age": True, "exaa_spread": True},
    "V4": {"level": "exaa_fresh", "exaa_age": True, "exaa_spread": True},
}
CANDIDATES = ("V1", "V2", "V3", "V4")


def run_dir(kind: str, v: str) -> Path:
    return REPO / "results" / "nn_backtest" / CUTOFF / ("point/exaa_age" if kind == "point" else "exaa_age") / v


def run(jobs: int, only: str | None) -> None:
    for kind, base in (("point", POINT), ("quantile", QUANTILE)):
        if only and kind != only:
            continue
        for v, over in VARIANTS.items():
            out = run_dir(kind, v)
            if (out / "meta.json").exists():
                print(f"skip {kind} {v} (done)", flush=True)
                continue
            cfg = {**base, **over}
            tag = str(out.relative_to(REPO / "results" / "nn_backtest" / CUTOFF))
            print(f"=== {kind} {v}: {cfg}", flush=True)
            subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", CUTOFF, "--days", DAYS,
                                   "--jobs", str(jobs), "--config", json.dumps(cfg), "--out-tag", tag], cwd=REPO)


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
    """Two-sided GW p on daily losses; point: daily MSE (= squared daily RMSE)."""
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


def _stale_split(loss: dict) -> dict:
    """Mean daily loss on stale (EXAA age >= 2) vs fresh days, per variant."""
    days = pd.DatetimeIndex(next(iter(loss.values())).index)
    stale = pd.Series(auction_age(days) >= 2, index=days)
    out = {}
    for name, mask in (("stale", stale), ("fresh", ~stale)):
        out[name] = {"n_days": int(mask.sum())}
        for v, x in loss.items():
            out[name][v] = round(float(x[mask.to_numpy()].mean()), 3) if mask.any() else None
    return out


def evaluate() -> dict:
    res = {"rules": __doc__.split("Usage")[0].strip(), "sets": SETS}
    for kind in ("point", "quantile"):
        data = {v: _read(_file(kind, run_dir(kind, v))) for v in VARIANTS}
        r = {"configs": {v: json.loads((run_dir(kind, v) / "meta.json").read_text())["config"] for v in VARIANTS}}
        gains, cov95, pooled = {}, {}, {v: [] for v in VARIANTS}
        for s in SETS:
            loss = {v: _daily(kind, _period(d, s)) for v, d in data.items()}
            common = sorted(set.intersection(*(set(x.index) for x in loss.values())))
            loss = {v: x.loc[common] for v, x in loss.items()}
            for v in VARIANTS:
                pooled[v].append(loss[v])
            base = float(loss["V0"].mean())
            rows, pvals = {}, {}
            for v in VARIANTS:
                m = float(loss[v].mean())
                rows[v] = {"n_days": len(common), "loss_mean": round(m, 3), "gain_vs_V0": round(1 - m / base, 4)}
                if kind == "quantile":
                    rows[v].update({k: x for k, x in period_summary(_period(data[v], s)).items()
                                    if k.startswith(("coverage", "width"))})
                if v != "V0":
                    pvals[v] = _gw(loss[v], loss["V0"], kind)
                    rows[v]["gw_two_sided_p"] = round(pvals[v], 4)
            for v, ph in _holm(pvals).items():
                rows[v]["gw_holm_p"] = ph
            rows["stale_vs_fresh"] = _stale_split(loss)
            gains[s] = {v: rows[v]["gain_vs_V0"] for v in VARIANTS}
            if kind == "quantile":
                cov95[s] = {v: next((x for k, x in rows[v].items() if k.startswith("coverage") and "95" in k), None)
                            for v in VARIANTS}
            r[s] = rows
        r["pooled_stale_vs_fresh"] = _stale_split({v: pd.concat(x) for v, x in pooled.items()})

        def ok(v: str) -> bool:
            g = gains
            core = ((g["summer"][v] >= MIN_GAIN and g["autumn"][v] >= MAX_LOSS)
                    or (g["autumn"][v] >= MIN_GAIN and g["summer"][v] >= MAX_LOSS))
            cov = kind == "point" or (cov95["autumn"][v] is not None and cov95["autumn"][v] >= MIN_COV95)
            return core and g["december"][v] >= MAX_LOSS and cov

        eligible = {v: (gains["summer"][v] + gains["autumn"][v]) / 2 for v in CANDIDATES if ok(v)}
        r["eligible"] = {v: round(g, 4) for v, g in eligible.items()}
        r["live_choice"] = max(eligible, key=eligible.get) if eligible else "V0"
        res[kind] = r
        print(kind, "->", r["live_choice"], json.dumps(gains), flush=True)
    out = REPO / "reports" / "nn_tuning" / "D-1_12_exaa_age.json"
    out.write_text(json.dumps(res, indent=1, default=str))
    print("wrote", out.relative_to(REPO))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["run", "evaluate"])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", choices=["point", "quantile"])
    a = ap.parse_args(argv)
    run(a.jobs, a.only) if a.step == "run" else evaluate()


if __name__ == "__main__":
    main()
