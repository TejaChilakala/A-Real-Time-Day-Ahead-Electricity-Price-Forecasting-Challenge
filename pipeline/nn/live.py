"""Live forecast of the quantile MLP for one target day (used by pipeline.operational.live_cutoff).

Identical to the backtest (pipeline.nn.backtest.forecast_day): compact features, training window
of 364 delivery days ending at D-lead, 5 seeds, quantile-wise mean, sorted. The configuration is
the tuned one in reports/nn_tuning/<cutoff>.json ("live_config" if present, else "final_config"); a cut-off without its own
tuning uses the D-3 configuration and says so in the returned info.

Point forecast (Arena point challenge, RMSE): separate point MLP (MSE loss, conditional mean) with
the configuration in reports/nn_tuning/<cutoff>_point.json; used alone (decision 03.12.2026).
"""

from __future__ import annotations

import json
import time
from dataclasses import replace
from pathlib import Path

import pandas as pd

from pipeline.nn.backtest import SEEDS, forecast_day
from pipeline.nn.features import apply_config, compact_frame
from pipeline.nn.model import Config

REPO = Path(__file__).resolve().parents[2]
TUNING = REPO / "reports" / "nn_tuning"


def tuned_config(cutoff: str, kind: str = "quantile") -> tuple[Config, str]:
    suffix = "_point" if kind == "point" else ""
    for c in (cutoff, "D-3"):
        f = TUNING / f"{c}{suffix}.json"
        if f.exists():
            js = json.loads(f.read_text())
            over = dict(js.get("live_config", js["final_config"]))  # live_config: documented override for live
            if "hidden" in over:
                over["hidden"] = tuple(over["hidden"])
            return Config(**over), c
    return (Config(loss="mse") if kind == "point" else Config()), "default"


def without_exaa(cfg: Config, frame: pd.DataFrame) -> Config:
    """EXAA fallback (D-2): a frame without exaa_lag columns cannot use level='exaa'; the level falls back to the
    last published SDAC day (level='d'), i.e. variant V1 of scripts/analysis/nn_d2_variants.py."""
    if cfg.level == "exaa" and not any(c.startswith("exaa_lag") for c in frame.columns):
        return replace(cfg, level="d")
    return cfg


def without_dwind(cfg: Config, compact: pd.DataFrame, target: pd.Timestamp | None) -> Config:
    """dwind fallback (D-2): if the wind change of the target day cannot be computed (weather of the target day or of
    the previous day missing), the model runs without the two dwind inputs (= the round-2 base configuration)."""
    if not cfg.dwind or target is None:
        return cfg
    t = compact[pd.DatetimeIndex(compact.index.get_level_values(0)) == target]
    if len(t) and t[["dwind_land", "dwind_off"]].notna().all().all():
        return cfg
    return replace(cfg, dwind=False)


def without_spread(cfg: Config, compact: pd.DataFrame, target: pd.Timestamp | None) -> Config:
    """EXAA-spread fallback (D-1_12, 16.12.2026): if SDAC(D-1) - EXAA(D-1) of the target day cannot be computed, the
    model runs without the two spread inputs (exaa_age and the EXAA anchor stay)."""
    if not cfg.exaa_spread or target is None:
        return cfg
    t = compact[pd.DatetimeIndex(compact.index.get_level_values(0)) == target]
    if len(t) and t[["exspread1", "exspread1_daymean"]].notna().all().all():
        return cfg
    return replace(cfg, exaa_spread=False)


def forecast(cutoff: str, frame: pd.DataFrame, target: pd.Timestamp, lead: int,
             kind: str = "quantile", frame_live: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    """Forecast for `target` (tz-naive day); info dict for the run log.

    kind="quantile": SQRA format (q0.025 ... q0.975, y_true); kind="point": column y_pred, y_true.
    frame_live (D-1 run mix): table of the cut-off's own weather run; the target row comes from it, training
    from `frame`, as in pipeline.nn.backtest.
    """
    cfg, source = tuned_config(cutoff, kind)
    cfg = without_exaa(cfg, frame)
    f = compact_frame(cutoff, frame=frame)
    f_live = compact_frame(cutoff, frame=frame_live) if frame_live is not None else f
    cfg = without_dwind(cfg, f_live, target)
    cfg = without_spread(cfg, f_live, target)
    f, cols = apply_config(f, cfg)
    f_live = apply_config(f_live, cfg)[0] if frame_live is not None else f
    if (pd.DatetimeIndex(f_live.index.get_level_values(0)) == target).sum() == 0:
        raise ValueError(f"NN: target {target.date()} has incomplete compact features")
    t0 = time.perf_counter()
    q, seeds, fits = forecast_day((f, cols, target, lead, SEEDS, cfg, f_live))
    info = {"config_from": source, "config": cfg.as_dict(), "seeds": list(SEEDS),
            "fit_s": round(time.perf_counter() - t0, 1),
            "best_epochs": [x["best_epoch"] for x in fits], "n_train_rows": fits[0]["n_train_rows"],
            "seed_sd_mean": round(float(seeds.groupby(level=["delivery_date", "mtu"])[
                "y_pred" if kind == "point" else "q0.500"].std().mean()), 2)}
    return q, info
