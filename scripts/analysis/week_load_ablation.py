"""Ablation of the week-ahead load per D-1 cut-off (question Teja 27.12.2026): NN refitted without load_week_min/max.

Both arms (with / without) are refitted on the same machine: configuration of the stored backtest, seeds 0-4, test days
01.09.-30.11.2026; for D-1_12 the live configurations (quantile V4, point P6). The stored backtests are not used as the
baseline because `--check` (refit of a few days) differs by up to 35 EUR/MWh in single quantiles (machine dependence).
D-1_08 without week load is D-1_07 by construction (stored backtests of one machine).
Descriptive: the test days are already seen. Unit = day; loss = RMSE (point) / pinball (quantile) per day.

Usage: python -m scripts.analysis.week_load_ablation [--check] [--cutoffs D-1_12 ...]   then --eval
  -> results/nn_backtest/<cutoff>/[point/]{with,no}_week_load/, reports/d1_backtest/week_load_ablation.json
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline.features import build as fb
from pipeline.features import icon_d1
from pipeline.nn.backtest import OUT, QCOLS, forecast_day
from pipeline.nn.features import apply_config, compact_frame
from pipeline.nn.model import QUANTILES, Config

BASE = {"D-1_12": {"quantile": "exaa_age/V4", "point": "point/night/P6"}}
DEFAULT = {"quantile": "final", "point": "point/final"}
WEEK = ["load_week_min", "load_week_max"]
CUTOFFS = ["D-1_12", "D-1_11", "D-1_10", "D-1_09"]
FIRST, LAST = pd.Timestamp("2026-09-01"), pd.Timestamp("2026-11-30")
REPORT = Path(__file__).resolve().parents[2] / "reports" / "d1_backtest" / "week_load_ablation.json"
FILE = {"quantile": "mlp.csv", "point": "mlp_point.csv"}


def base_dir(c: str, kind: str) -> Path:
    return OUT / c / BASE.get(c, DEFAULT)[kind]


def out_dir(c: str, kind: str, arm: str) -> Path:
    return OUT / c / ("point" if kind == "point" else "") / f"{arm}_week_load"


def read(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def run(cutoff: str, kind: str, jobs: int, arm: str) -> None:
    check = arm == "check"
    meta = json.loads((base_dir(cutoff, kind) / "meta.json").read_text())
    over = {k: tuple(v) if isinstance(v, list) else v for k, v in meta["config"].items()}
    cfg = Config(**over)
    f, cols = apply_config(compact_frame(cutoff, frame=icon_d1.load_cache(cutoff)), cfg)
    f_live, _ = apply_config(compact_frame(cutoff, frame=icon_d1.load_cache(cutoff, live=True)), cfg)
    assert cols == meta["features"], "features differ from the stored baseline"
    base = read(base_dir(cutoff, kind) / FILE[kind])
    days = [d for d in base.index.get_level_values(0).unique() if FIRST <= d <= LAST]
    if check:
        days = days[::25]
    elif arm == "no":
        cols = [c for c in cols if c not in WEEK]
    with ProcessPoolExecutor(jobs) as ex:
        res = list(ex.map(forecast_day, [(f, cols, d, fb.CUTOFFS[cutoff].lead_days, tuple(range(5)), cfg, f_live) for d in days]))
    q = pd.concat([r[0] for r in res]).sort_index()
    c = [x for x in q.columns if x != "y_true"]
    if check:
        print("CHECK", cutoff, kind, "max abs diff to stored baseline",
              round(float((q[c] - base.loc[q.index, c]).abs().to_numpy().max()), 3), "days", len(days), flush=True)
        return
    out_dir(cutoff, kind, arm).mkdir(parents=True, exist_ok=True)
    q.round(4).to_csv(out_dir(cutoff, kind, arm) / FILE[kind])
    print("DONE", cutoff, kind, arm, len(days), flush=True)


def daily_loss(q: pd.DataFrame, y: pd.Series, kind: str) -> pd.Series:
    if kind == "point":
        return ((y - q["y_pred"]) ** 2).groupby(level=0).mean() ** 0.5
    pin = np.mean([np.maximum(t * (y - q[c]), (t - 1) * (y - q[c])) for c, t in zip(QCOLS, QUANTILES)], axis=0)
    return pd.Series(pin, index=q.index).groupby(level=0).mean()


def evaluate() -> None:
    from scipy import stats

    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from nn_d2_variants import _gw
    prices = pd.read_csv(fb.DATA / "entsoe" / "day_ahead_prices_DE_LU_sdac.csv")
    prices = prices[prices.resolution_min == 15]
    p = prices.groupby(pd.to_datetime(prices.timestamp_berlin.str[:10])).price_eur_mwh.mean()
    week = fb.week_load().dropna()
    res = {}
    for c in ["D-1_08", *reversed(CUTOFFS)]:
        res[c] = {}
        for kind in ("point", "quantile"):
            a = read((OUT / "D-1_07" / DEFAULT[kind] if c == "D-1_08" else out_dir(c, kind, "no")) / FILE[kind])
            b = read((base_dir(c, kind) if c == "D-1_08" else out_dir(c, kind, "with")) / FILE[kind])
            i = a.index.intersection(b.index)
            y = b.loc[i, "y_true"]
            la, lb = daily_loss(a.loc[i], y, kind), daily_loss(b.loc[i], y, kind)
            gain = la - lb
            half = float(stats.t.ppf(0.975, len(gain) - 1) * gain.std() / len(gain) ** 0.5)
            med = "y_pred" if kind == "point" else "q0.500"
            err = (y - a.loc[i, med]).groupby(level=0).mean()  # level error of the model without week load
            dl = week["load_week_max"].diff().reindex(err.index)
            ok = err.notna() & dl.notna()
            r, rp = stats.pearsonr(dl[ok], err[ok])
            res[c][kind] = {"n": len(la), "without": round(float(la.mean()), 2), "with": round(float(lb.mean()), 2),
                            "gain_pct": round(100 * float((la.mean() - lb.mean()) / la.mean()), 2),
                            "gain_ci95_pct": [round(100 * float((gain.mean() + z * half) / la.mean()), 2) for z in (-1, 1)],
                            "gw_p": round(float(_gw(la, lb, kind)), 4), "t_p": round(float(stats.ttest_rel(la, lb).pvalue), 4),
                            "corr_dload_max_error_without": round(float(r), 2), "corr_p": round(float(rp), 4)}
    x = week.join(p.rename("price"), how="inner").dropna()
    wd = x.index.dayofweek < 5
    res["corr_daily_mean_price"] = {col: {"n": len(x), "pearson_all": round(float(x[col].corr(x.price)), 2),
                                          "n_mo_fr": int(wd.sum()), "pearson_mo_fr": round(float(x[col][wd].corr(x.price[wd])), 2),
                                          "pearson_daily_changes": round(float(x[col].diff().corr(x.price.diff())), 2)} for col in WEEK}
    REPORT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoffs", nargs="+", default=CUTOFFS)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--eval", action="store_true")
    a = ap.parse_args()
    if a.eval:
        evaluate()
        return
    for c in a.cutoffs:
        for kind in ("quantile", "point"):
            for arm in ("check",) if a.check else ("with", "no"):
                run(c, kind, a.jobs, arm)


if __name__ == "__main__":
    main()
