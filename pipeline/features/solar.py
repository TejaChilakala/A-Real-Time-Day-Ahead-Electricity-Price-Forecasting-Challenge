"""Extraterrestrial (top-of-atmosphere, TOA) irradiance and clear-sky-index interpolation.

IFS provides surface solar radiation only as an accumulation since the run start. The difference of
two 3-hourly steps gives the mean irradiance over the preceding 3 h. To obtain 15-min values without
smearing sunrise and sunset, the 3-h mean is divided by the mean TOA irradiance of the same block
(clear-sky index k), k is interpolated linearly in time, multiplied by the 15-min TOA irradiance and
finally rescaled so that every 3-h block mean equals the IFS value exactly.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SOLAR_CONSTANT = 1361.0  # W/m2
SUBSAMPLES = 5  # evaluation points per 15-min slot for the slot-mean TOA


def _ns(t) -> np.ndarray:
    """Nanosecond integers of a datetime index (pandas may store us or ns)."""
    idx = pd.DatetimeIndex(t)
    # pandas >= 2 may store us; pandas 1.x (Python 3.9 setup) is always ns and has no as_unit.
    return idx.as_unit("ns").asi8 if hasattr(idx, "as_unit") else idx.asi8


def toa_irradiance(times_utc: pd.DatetimeIndex, lat: float, lon: float) -> np.ndarray:
    """Instantaneous TOA irradiance on a horizontal plane (W/m2), Spencer (1971) approximations."""
    t = pd.DatetimeIndex(times_utc).tz_convert("UTC")
    doy = t.day_of_year.to_numpy()
    hour = t.hour.to_numpy() + t.minute.to_numpy() / 60 + t.second.to_numpy() / 3600
    g = 2 * np.pi * (doy - 1) / 365
    decl = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
            + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    eot_min = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
                        - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
    hour_angle = np.radians((hour * 60 + eot_min + 4 * lon) / 4 - 180)
    phi = np.radians(lat)
    cos_zenith = np.sin(phi) * np.sin(decl) + np.cos(phi) * np.cos(decl) * np.cos(hour_angle)
    eccentricity = 1.000110 + 0.034221 * np.cos(g) + 0.001280 * np.sin(g) + 0.000719 * np.cos(2 * g) + 0.000077 * np.sin(2 * g)
    return np.clip(SOLAR_CONSTANT * eccentricity * cos_zenith, 0.0, None)


def slot_mean_toa(slot_starts: pd.DatetimeIndex, lat: float, lon: float) -> np.ndarray:
    """Mean TOA irradiance over each 15-min slot (midpoint rule with SUBSAMPLES points)."""
    offsets = (np.arange(SUBSAMPLES) + 0.5) * (15 * 60 / SUBSAMPLES)
    pts = np.concatenate([slot_starts + pd.to_timedelta(o, unit="s") for o in offsets])
    vals = toa_irradiance(pd.DatetimeIndex(pts), lat, lon).reshape(SUBSAMPLES, len(slot_starts))
    return vals.mean(axis=0)


def disaggregate_block_means(
    block_ends: pd.DatetimeIndex,
    block_means: np.ndarray,
    slot_starts: pd.DatetimeIndex,
    lat: float,
    lon: float,
    block_hours: int = 3,
) -> np.ndarray:
    """15-min irradiance from block means via clear-sky-index interpolation, block means preserved.

    block_ends: end of each block (IFS valid time); a block covers [end - block_hours, end).
    slot_starts: 15-min slots; all slots must lie inside the covered blocks.
    Returns NaN for slots outside every block.
    """
    block_ends = pd.DatetimeIndex(block_ends)
    block_means = np.clip(np.asarray(block_means, dtype=float), 0.0, None)
    toa = slot_mean_toa(slot_starts, lat, lon)
    # block id per slot
    ends = _ns(block_ends)
    starts = _ns(block_ends - pd.Timedelta(hours=block_hours))
    s = _ns(pd.DatetimeIndex(slot_starts))
    bid = np.searchsorted(ends, s, side="right")
    inside = (bid < len(ends)) & (s >= starts[np.minimum(bid, len(ends) - 1)])
    # mean TOA per block, evaluated on the full 15-min grid of each block
    n_per_block = block_hours * 4
    block_toa = np.empty(len(ends))
    for i, st in enumerate(block_ends - pd.Timedelta(hours=block_hours)):
        grid = pd.date_range(st, periods=n_per_block, freq="15min")
        block_toa[i] = slot_mean_toa(grid, lat, lon).mean()
    with np.errstate(invalid="ignore", divide="ignore"):
        k = np.where(block_toa > 1.0, block_means / block_toa, np.nan)
    mid_blocks = _ns(block_ends - pd.Timedelta(hours=block_hours / 2)).astype(float)
    valid = ~np.isnan(k)
    mid_slots = s.astype(float) + 7.5 * 60 * 1e9
    k_slot = np.interp(mid_slots, mid_blocks[valid], k[valid]) if valid.any() else np.zeros(len(s))
    out = k_slot * toa
    # rescale each block so that its mean equals the IFS block mean (slots of the block present here)
    for i in np.unique(bid[inside]):
        m = inside & (bid == i)
        grid = pd.date_range(pd.Timestamp(starts[i], tz="UTC"), periods=n_per_block, freq="15min")
        k_grid = np.interp(_ns(grid).astype(float) + 7.5 * 60 * 1e9, mid_blocks[valid], k[valid]) if valid.any() else 0
        full = k_grid * slot_mean_toa(grid, lat, lon)
        mean_full = full.mean()
        factor = block_means[i] / mean_full if mean_full > 0 else 0.0
        out[m] = out[m] * factor
    out[~inside] = np.nan
    return out
