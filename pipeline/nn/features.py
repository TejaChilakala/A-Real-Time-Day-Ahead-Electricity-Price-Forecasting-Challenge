"""Compact slot-level feature view for the quantile MLP (decision 02.12./03.12.: compact only).

One row = one delivery day x canonical MTU. Inputs (D-3: 33, D-2: 36 columns):
- weather of the slot: wind 100 m c5 x 5, offshore N1/N2/N3/O, temperature, radiation c5 x 5
- price lags of the same MTU (D-3: d-3, d-7; D-2: d-2, d-3, d-7)
- daily context: daily mean of each price lag, daily mean wind land (c5 mean) and offshore,
  3 IFS-ENS spread aggregates (daily mean)
- calendar: weekday one-hot (7), holiday, MTU sin/cos
- level: daily mean price of the last published day (= daily mean of the smallest lag)
Same information as LEAR (fairness rule: same inputs), different representation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pipeline.features import build as fb

SLOT = ["ws_c5_00", "ws_c5_01", "ws_c5_02", "ws_c5_03", "ws_c5_04", "ws_N1", "ws_N2", "ws_N3", "ws_O",
        "t2m", "rad_c5_00", "rad_c5_01", "rad_c5_02", "rad_c5_03", "rad_c5_04"]
ENS = ["ens_sd_ws_land", "ens_sd_ws_off", "ens_rel_sd_rad"]
TRAIN_START = pd.Timestamp("2025-10-04")


def compact_frame(cutoff: str, frame: pd.DataFrame | None = None) -> pd.DataFrame:
    """Long frame indexed (delivery_date, mtu) with feature columns and target `price` (NaN if unknown)."""
    f = fb.load_cache(cutoff) if frame is None else frame
    lags = [c for c in f.columns if c.startswith("price_lag")]
    out = f[SLOT + lags].copy()
    day = f.groupby(level="delivery_date")
    for c in lags:
        out[f"{c}_daymean"] = day[c].transform("mean")
    out["ws_land_daymean"] = f[[c for c in SLOT if c.startswith("ws_c5")]].mean(axis=1).groupby(level="delivery_date").transform("mean")
    out["ws_off_daymean"] = f[["ws_N1", "ws_N2", "ws_N3", "ws_O"]].mean(axis=1).groupby(level="delivery_date").transform("mean")
    for c in ENS:
        out[c] = day[c].transform("mean")
    for d in range(7):
        out[f"dow_{d}"] = (f["dow"] == d).astype(float)
    out["holiday"] = f["holiday"].astype(float)
    out["mtu_sin"], out["mtu_cos"] = f["mtu_sin"], f["mtu_cos"]
    # Price level of the last published day (smallest lag = D-lead), used by target="level".
    out["level"] = out[f"price_lag{min(int(c[9:]) for c in lags)}_daymean"]
    out["price"] = f["price"]
    d = pd.DatetimeIndex(out.index.get_level_values("delivery_date"))
    return out.loc[d >= TRAIN_START]


def feature_columns(frame: pd.DataFrame) -> list[str]:
    return [c for c in frame.columns if c != "price"]


# Columns that are not rescaled (dummies, sin/cos).
UNSCALED_PREFIX = ("dow_", "holiday", "mtu_sin", "mtu_cos")
PRICE_LIKE = ("price_lag",)


def is_scaled(col: str) -> bool:
    return not col.startswith(UNSCALED_PREFIX)


def is_price(col: str) -> bool:
    return col.startswith(PRICE_LIKE)
