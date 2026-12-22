"""Rolling backtest of the quantile MLP for D-3 / D-2 (decisions 03.12.: compact features,
daily retraining, 5 seeds, forecast = quantile-wise mean over seeds, then sorted).

Training window per forecast day D: the 364 delivery days ending at D-lead (last published
SDAC day at the cut-off), identical to LEAR. Days with missing inputs are dropped.

Outputs in results/nn_backtest/<cutoff>/: mlp.csv (SQRA format: q0.025 ... q0.975, y_true),
mlp_seeds.csv.gz (per seed), fits.csv (best epoch, hold-out loss, runtime), meta.json,
validation_summary.json (04.-31.08.2026 only; test days are not summarised).

Usage: python -m pipeline.nn.backtest --cutoff D-3 [--days 2026-09-01:2026-11-30] [--jobs 4]
"""

from __future__ import annotations

import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ProcessPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pipeline.features import build as fb  # noqa: E402
from pipeline.features import icon_d1  # noqa: E402  (registers the D-1 cut-offs)
from pipeline.lear.cutoff_backtest import validation_summary  # noqa: E402
from pipeline.nn.features import apply_config, compact_frame  # noqa: E402
from pipeline.nn.model import QUANTILES, Config  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "results" / "nn_backtest"
WINDOW = 364
SEEDS = (0, 1, 2, 3, 4)
QCOLS = [f"q{q:.3f}" for q in QUANTILES]
TEST_START = pd.Timestamp("2026-09-01")  # backtest test 01.09.-30.11.2026, evaluated only with LEAR


def training_mask(days: pd.DatetimeIndex, target: pd.Timestamp, lead: int, window: int = WINDOW) -> np.ndarray:
    """Rows of the `window` delivery days ending at D-lead (prices of D-lead+1 .. D-1 unknown)."""
    last = target - pd.Timedelta(days=lead)
    return (days <= last) & (days > last - pd.Timedelta(days=window))


def forecast_day(args):
    """args: (f, cols, target, lead, seeds, cfg[, f_live]); f_live (D-1 run mix) supplies the forecast-day row."""
    import torch

    torch.set_num_threads(1)
    from pipeline.nn.model import QuantileMLP

    f, cols, target, lead, seeds, cfg, *rest = args
    f_live = rest[0] if rest and rest[0] is not None else f
    days = pd.DatetimeIndex(f.index.get_level_values("delivery_date"))
    tr = training_mask(days, target, lead, getattr(cfg, "window", WINDOW)) & f["price"].notna().to_numpy()
    te_idx = f_live.index[f_live.index.get_level_values("delivery_date") == target]
    X, y = f.loc[tr, cols], f.loc[tr, "price"].to_numpy()
    qcols = ["y_pred"] if cfg.loss == "mse" else QCOLS
    per_seed, fits = [], []
    for s in seeds:
        t0 = time.perf_counter()
        m = QuantileMLP(s, cfg).fit(X, y, days[tr])
        q = m.predict_quantiles(f_live.loc[f_live.index.get_level_values("delivery_date") == target, cols])
        per_seed.append(pd.DataFrame(q, index=te_idx, columns=qcols).assign(seed=s))
        fits.append({"delivery_date": target.date(), "seed": s, "best_epoch": m.best_epoch,
                     "holdout_pinball_scaled": round(m.val_loss, 5), "runtime_s": round(time.perf_counter() - t0, 2),
                     "n_train_rows": int(tr.sum()), "shift": round(float(m.shift), 4),
                     "amp": round(float(getattr(m, "amp", 1.0)), 4), "lev": round(float(getattr(m, "lev", 1.0)), 4)})
    seeds_df = pd.concat(per_seed)
    mean = seeds_df.groupby(level=["delivery_date", "mtu"])[qcols].mean()
    mean[qcols] = np.sort(mean[qcols].to_numpy(), axis=1)
    mean["y_true"] = f_live.loc[f_live.index.get_level_values("delivery_date") == target, "price"]
    print(f"  {target.date()}  {sum(x['runtime_s'] for x in fits):.1f}s", flush=True)
    return mean, seeds_df, fits


def point_summary(p: pd.DataFrame, col: str = "y_pred") -> dict:
    """Point metrics; RMSE both as mean of daily RMSEs (unit = day) and pooled over all MTUs."""
    e = p["y_true"] - p[col]
    daily = (e ** 2).groupby(level=0).mean() ** 0.5
    return {"n_days": int(len(daily)), "RMSE_daily_mean": round(float(daily.mean()), 3),
            "RMSE_pooled": round(float(np.sqrt((e ** 2).mean())), 3), "MAE": round(float(e.abs().mean()), 3),
            "bias_true_minus_pred": round(float(e.mean()), 3)}


def period_summary(q: pd.DataFrame) -> dict:
    """Metrics over all forecast days in q (unit = day for the pinball mean)."""
    if "y_pred" in q.columns:
        return point_summary(q)
    y = q["y_true"].to_numpy()
    pin = np.mean([np.maximum(t * (y - q[c]), (t - 1) * (y - q[c])) for c, t in zip(QCOLS, QUANTILES)], axis=0)
    daily = pd.Series(pin, index=q.index).groupby(level=0).mean()
    return {"n_days": int(len(daily)), "pinball_mean": round(float(daily.mean()), 3),
            "MAE_median": round(float(np.abs(y - q["q0.500"]).mean()), 2),
            "coverage_50": round(float(((y >= q["q0.250"]) & (y <= q["q0.750"])).mean()), 3),
            "coverage_95": round(float(((y >= q["q0.025"]) & (y <= q["q0.975"])).mean()), 3),
            "width_50": round(float((q["q0.750"] - q["q0.250"]).mean()), 2),
            "width_95": round(float((q["q0.975"] - q["q0.025"]).mean()), 2)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", required=True, choices=sorted(fb.CUTOFFS))
    ap.add_argument("--days", default="2026-09-01:2026-11-30")  # test period; tuning days run via scripts/analysis/nn_*tuning.py
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--seeds", type=int, default=len(SEEDS), help="seeds 0..n-1 (live uses SEEDS)")
    ap.add_argument("--config", default="{}", help='JSON overrides of model.Config, e.g. \'{"target": "level"}\'')
    ap.add_argument("--out-tag", default="", help="write into results/nn_backtest/<cutoff>/<tag>")
    ap.add_argument("--exaa", choices=("full", "none", "mtu"), default="full",
                    help="D-2 EXAA inputs (variants 04.12.2026): full = per MTU + daily mean, none = without EXAA "
                         "(ablation, also the live fallback), mtu = per MTU only")
    a = ap.parse_args(argv)
    lead = fb.CUTOFFS[a.cutoff].lead_days
    over = json.loads(a.config)
    if "hidden" in over:
        over["hidden"] = tuple(over["hidden"])
    cfg = Config(**over)
    raw = icon_d1.load_cache(a.cutoff)
    if a.exaa == "none":
        raw = raw.drop(columns=[c for c in raw.columns if c.startswith("exaa_lag")])
    f = compact_frame(a.cutoff, frame=raw)
    f, cols = apply_config(f, cfg)
    f_live = None
    if icon_d1.is_d1(a.cutoff):  # run mix (E1): train on the 06 UTC table, forecast from the cut-off's run
        f_live, _ = apply_config(compact_frame(a.cutoff, frame=icon_d1.load_cache(a.cutoff, live=True)), cfg)
    if a.exaa == "mtu":
        cols = [c for c in cols if not (c.startswith("exaa_lag") and c.endswith("_daymean"))]
    start, end = a.days.split(":")
    have = set(pd.DatetimeIndex(f.index.get_level_values(0)).unique())
    if f_live is not None:
        have &= set(pd.DatetimeIndex(f_live.index.get_level_values(0)).unique())
    days = [d for d in pd.date_range(start, end, freq="D") if d in have]
    t0 = time.perf_counter()
    with ProcessPoolExecutor(a.jobs) as ex:
        res = list(ex.map(forecast_day, [(f, cols, d, lead, tuple(range(a.seeds)), cfg, f_live) for d in days]))
    default = "point" if cfg.loss == "mse" else ""
    tag = a.out_tag or default
    out = OUT / a.cutoff / tag if tag else OUT / a.cutoff
    out.mkdir(parents=True, exist_ok=True)
    q = pd.concat([r[0] for r in res]).sort_index()
    q.to_csv(out / ("mlp_point.csv" if cfg.loss == "mse" else "mlp.csv"))
    pd.concat([r[1] for r in res]).to_csv(out / "mlp_seeds.csv.gz")
    fits = pd.DataFrame([x for r in res for x in r[2]])
    fits.to_csv(out / "fits.csv", index=False)
    meta = {"cutoff": a.cutoff, "days": [start, end], "n_days": len(days), "n_features": len(cols),
            "features": cols, "seeds": list(tuple(range(a.seeds))), "window": getattr(cfg, "window", WINDOW),
            "wall_s": round(time.perf_counter() - t0, 1),
            "fit_s_median": float(fits.runtime_s.median()), "best_epoch_median": float(fits.best_epoch.median()),
            "config": cfg.as_dict(), "exaa": a.exaa, "feature_commit": fb._git_commit()}
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str))
    summary = {} if cfg.loss == "mse" else validation_summary({}, q)
    pre_test = q[q.index.get_level_values(0) < TEST_START]
    summary["all_run_days"] = period_summary(pre_test) if len(pre_test) else None  # test days never summarised
    (out / "validation_summary.json").write_text(json.dumps(summary, indent=1))
    print("META", json.dumps({k: v for k, v in meta.items() if k != "features"}))
    print("VALIDATION SUMMARY", json.dumps(summary))


if __name__ == "__main__":
    main()
