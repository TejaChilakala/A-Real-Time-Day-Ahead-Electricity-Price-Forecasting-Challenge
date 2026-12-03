"""Live forecast of the quantile MLP for one target day (used by pipeline.operational.live_cutoff).

Identical to the backtest (pipeline.nn.backtest.forecast_day): compact features, training window
of 364 delivery days ending at D-lead, 5 seeds, quantile-wise mean, sorted. The configuration is
the tuned one in reports/nn_tuning/<cutoff>.json ("final_config"); a cut-off without its own
tuning uses the D-3 configuration and says so in the returned info.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from pipeline.nn.backtest import SEEDS, forecast_day
from pipeline.nn.features import compact_frame, feature_columns
from pipeline.nn.model import Config

REPO = Path(__file__).resolve().parents[2]
TUNING = REPO / "reports" / "nn_tuning"


def tuned_config(cutoff: str) -> tuple[Config, str]:
    for c in (cutoff, "D-3"):
        f = TUNING / f"{c}.json"
        if f.exists():
            over = dict(json.loads(f.read_text())["final_config"])
            if "hidden" in over:
                over["hidden"] = tuple(over["hidden"])
            return Config(**over), c
    return Config(), "default"


def forecast(cutoff: str, frame: pd.DataFrame, target: pd.Timestamp, lead: int) -> tuple[pd.DataFrame, dict]:
    """Quantile forecast for `target` (tz-naive day) in SQRA format; info dict for the run log."""
    cfg, source = tuned_config(cutoff)
    f = compact_frame(cutoff, frame=frame)
    cols = feature_columns(f)
    f = f[f[cols].notna().all(axis=1)]
    if (pd.DatetimeIndex(f.index.get_level_values(0)) == target).sum() == 0:
        raise ValueError(f"NN: target {target.date()} has incomplete compact features")
    t0 = time.perf_counter()
    q, seeds, fits = forecast_day((f, cols, target, lead, SEEDS, cfg))
    info = {"config_from": source, "config": cfg.as_dict(), "seeds": list(SEEDS),
            "fit_s": round(time.perf_counter() - t0, 1),
            "best_epochs": [x["best_epoch"] for x in fits], "n_train_rows": fits[0]["n_train_rows"],
            "seed_sd_q50_mean": round(float(seeds.groupby(level=["delivery_date", "mtu"])["q0.500"].std().mean()), 2)}
    return q, info
