"""Compact slot-level feature view for the quantile MLP (decision 02.12./03.12.: compact only).

One row = one delivery day x canonical MTU. Inputs (D-3: 35, D-2: 37 without and 39 with EXAA):
- weather of the slot: wind 100 m c5 x 5, offshore N1/N2/N3/O, temperature, radiation c5 x 5
- price lags of the same MTU (D-3: d-3, d-7; D-2: d-2, d-3, d-7)
- D-2 only (decided 03.12.2026): EXAA price of D-1 for the same MTU (exaa_lag1) and its daily mean;
  present only if the feature table has exaa_lag columns (pipeline.features.exaa)
- daily context: daily mean of each price lag, daily mean wind land (c5 mean) and offshore,
  3 IFS-ENS spread aggregates (daily mean)
- calendar: weekday one-hot (7), holiday, MTU sin/cos
- level: daily mean price of the last published day (= daily mean of the smallest lag)
  (Config.level="exaa": daily mean EXAA price of D-1 instead; pre-specified D-2 variant, 04.12.2026)
Optional columns (level tuning 03.12.2026, only used when the Config asks for them):
- level_week: mean of the daily mean prices of the 7 last published days (D-lead .. D-lead-6)
- trend_dm<k>: daily mean price of D-k for k = lead+1 .. lead+3; trend_lag14: price of the same MTU on D-14
- gas, gas_chg7 (variable 18, 04.12.2026): THE gas day index of the run date - 1 and its 7-day change;
  only used when Config.gas is "level" (gas) or "level+chg" (both); gas_rel28 = gas / its 28-day mean
  when Config.gas is "rel" (variant P2)
- dwind_land, dwind_off (D-2 round 2, 04.12.2026): daily mean wind (land c5 / offshore) of the delivery day minus that
  of the previous delivery day (= the day the EXAA/price level anchor comes from); only used when Config.dwind.
  The D-1 row carries the weather forecast of its own (older) cut-off run, so no information after the cut-off.
- round 4 (D-2, 05.12.2026, only used when the Config asks for them):
  eve_ws_land, eve_ws_off: mean wind land (c5 mean) / offshore over 17:00-21:00 (MTU 69-84) of the delivery day;
  eve_dws_land, eve_dws_off: their change vs the previous delivery day (Config.evening);
  price_lag<lead>_daymax, exaa_lag1_daymax: daily maximum of the most recent price lag / EXAA D-1 (Config.peak);
  level_workday: for Mon-Fri non-holiday targets, the daily mean price of the most recent published Mon-Fri
  non-holiday day (D-lead or earlier), else the default level (Config.level="workday", point NN, problem P5).
- level_block, level_exaa_block (variant B1, 06.12.2026): mean price of the anchor day (SDAC D-lead / EXAA D-1) over the
  slot's hour block (night 22-6, morning 6-11, midday 11-16, evening 16-22); Config.level="block" / "exaa_block".
- level_nightblock, level_exaa_nightblock (variant B2, 06.12.2026): block anchor in the night block (22-6 h), daily
  anchor in all other slots; Config.level="nightblock" / "exaa_nightblock".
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
    exaa = [c for c in f.columns if c.startswith("exaa_lag")]  # D-2 only
    out = f[SLOT + lags + exaa].copy()
    day = f.groupby(level="delivery_date")
    for c in lags + exaa:
        out[f"{c}_daymean"] = day[c].transform("mean")
    out["ws_land_daymean"] = f[[c for c in SLOT if c.startswith("ws_c5")]].mean(axis=1).groupby(level="delivery_date").transform("mean")
    out["ws_off_daymean"] = f[["ws_N1", "ws_N2", "ws_N3", "ws_O"]].mean(axis=1).groupby(level="delivery_date").transform("mean")
    for c in ENS:
        out[c] = day[c].transform("mean")
    days0 = pd.DatetimeIndex(out.index.get_level_values("delivery_date"))
    for c in ("ws_land_daymean", "ws_off_daymean"):
        dmw = out[c].groupby(level="delivery_date").first()
        dmw.index = pd.DatetimeIndex(dmw.index)
        out[f"dwind_{c[3:-8]}"] = out[c].to_numpy() - dmw.reindex(days0 - pd.Timedelta(days=1)).to_numpy()
    eve = (out.index.get_level_values(1) >= 69) & (out.index.get_level_values(1) <= 84)
    land = f[[c for c in SLOT if c.startswith("ws_c5")]].mean(axis=1)
    off = f[["ws_N1", "ws_N2", "ws_N3", "ws_O"]].mean(axis=1)
    for name, v in (("land", land), ("off", off)):
        e = v[eve].groupby(level="delivery_date").mean()
        e.index = pd.DatetimeIndex(e.index)
        out[f"eve_ws_{name}"] = e.reindex(days0).to_numpy()
        out[f"eve_dws_{name}"] = out[f"eve_ws_{name}"].to_numpy() - e.reindex(days0 - pd.Timedelta(days=1)).to_numpy()
    for d in range(7):
        out[f"dow_{d}"] = (f["dow"] == d).astype(float)
    out["holiday"] = f["holiday"].astype(float)
    out["mtu_sin"], out["mtu_cos"] = f["mtu_sin"], f["mtu_cos"]
    # Price level of the last published day (smallest lag = D-lead), used by target="level".
    out["level"] = out[f"price_lag{min(int(c[9:]) for c in lags)}_daymean"]
    lead = min(int(c[9:]) for c in lags)
    for c in [f"price_lag{lead}"] + exaa:
        out[f"{c}_daymax"] = day[c].transform("max")
    days = pd.DatetimeIndex(out.index.get_level_values("delivery_date"))
    dm = f["price"].groupby(level="delivery_date").mean()
    dm.index = pd.DatetimeIndex(dm.index)

    def daymean_lag(k: int) -> np.ndarray:
        return dm.reindex(days - pd.Timedelta(days=k)).to_numpy()

    week = pd.DataFrame(np.column_stack([daymean_lag(k) for k in range(lead, lead + 7)]))
    out["level_week"] = week.mean(axis=1, skipna=True).where(week.notna().sum(axis=1) >= 5).to_numpy()  # >= 5 of 7 days
    for k in range(lead + 1, lead + 4):
        out[f"trend_dm{k}"] = daymean_lag(k)
    # most recent published working day (Mon-Fri, no holiday) for working-day targets (problem P5)
    hol = f["holiday"].groupby(level="delivery_date").first().astype(bool)
    hol.index = pd.DatetimeIndex(hol.index)
    work_target = (days.dayofweek < 5) & ~hol.reindex(days).fillna(False).astype(bool).to_numpy()
    lw = np.full(len(days), np.nan)
    todo = work_target.copy()
    for k in range(lead, lead + 7):
        prev = days - pd.Timedelta(days=k)
        ok = todo & (prev.dayofweek < 5) & ~hol.reindex(prev).fillna(False).astype(bool).to_numpy() & ~np.isnan(daymean_lag(k))
        lw[ok] = daymean_lag(k)[ok]
        todo &= ~ok
    out["level_workday"] = np.where(work_target, lw, out["level"].to_numpy())
    # block anchor (variant B1, 06.12.2026): mean of the anchor day's price over the slot's hour block
    # (night 22-6 h = MTU 1-24 and 89-96, morning 6-11 = 25-44, midday 11-16 = 45-64, evening 16-22 = 65-88)
    mtu = out.index.get_level_values(1)
    block = np.select([(mtu <= 24) | (mtu >= 89), mtu <= 44, mtu <= 64], [0, 1, 2], 3)
    for name, c in (("level_block", f"price_lag{lead}"), ("level_exaa_block", exaa[0] if exaa else None)):
        if c is not None:
            out[name] = f[c].groupby([days, block]).transform("mean").to_numpy()
    # variant B2 (06.12.2026, post hoc after B1): block anchor only in the night block, daily anchor otherwise
    night = block == 0
    out["level_nightblock"] = np.where(night, out["level_block"], out["level"])
    if exaa:
        out["level_exaa_nightblock"] = np.where(night, out["level_exaa_block"], out[f"{exaa[0]}_daymean"])
    px = f["price"].copy()
    px.index = pd.MultiIndex.from_arrays([pd.DatetimeIndex(px.index.get_level_values(0)), px.index.get_level_values(1)])
    out["trend_lag14"] = px.reindex(pd.MultiIndex.from_arrays([days - pd.Timedelta(days=14),
                                                               out.index.get_level_values(1)])).to_numpy()
    for c in ("gas", "gas_chg7", "gas_rel28"):
        if c in f:
            out[c] = f[c]
    out["price"] = f["price"]
    return out.loc[days >= TRAIN_START]


OPTIONAL = ("level_week", "level_workday", "level_block", "level_exaa_block", "level_nightblock", "level_exaa_nightblock", "trend_", "gas", "dwind_", "eve_")


def feature_columns(frame: pd.DataFrame, cfg=None) -> list[str]:
    """Model inputs; optional columns only if the Config asks for them (default = the 35 D-3 inputs)."""
    cols = [c for c in frame.columns if c != "price" and not c.startswith(OPTIONAL) and not c.endswith("_daymax")]
    if cfg is not None and getattr(cfg, "trend", False):
        cols += [c for c in frame.columns if c.startswith("trend_")]
    if cfg is not None and getattr(cfg, "dwind", False):
        cols += ["dwind_land", "dwind_off"]
    if cfg is not None and getattr(cfg, "evening", False):
        cols += ["eve_ws_land", "eve_ws_off", "eve_dws_land", "eve_dws_off"]
    if cfg is not None and getattr(cfg, "peak", False):
        cols += [c for c in frame.columns if c.endswith("_daymax")]
    gas = getattr(cfg, "gas", "") if cfg is not None else ""
    if gas:
        cols += {"level": ["gas"], "level+chg": ["gas", "gas_chg7"], "rel": ["gas_rel28"]}[gas]
    return cols


def apply_config(frame: pd.DataFrame, cfg) -> tuple[pd.DataFrame, list[str]]:
    """Frame and input columns for a Config: level='week' replaces `level` by the 7-day level,
    level='exaa' by the daily mean EXAA price of D-1 (D-2 only)."""
    if getattr(cfg, "level", "d") in ("block", "exaa_block", "nightblock", "exaa_nightblock"):
        col = f"level_{cfg.level}"
        if col not in frame:
            raise ValueError(f"Config level={cfg.level!r} needs column {col} (exaa_block: cut-off D-2 only)")
        frame = frame.copy()
        frame["level"] = frame[col]
    elif getattr(cfg, "level", "d") == "workday":
        frame = frame.copy()
        frame["level"] = frame["level_workday"]
    elif getattr(cfg, "level", "d") == "week":
        frame = frame.copy()
        frame["level"] = frame["level_week"]
    elif getattr(cfg, "level", "d") == "exaa":
        if "exaa_lag1_daymean" not in frame:
            raise ValueError("Config level='exaa' needs a feature table with exaa_lag1 (cut-off D-2)")
        frame = frame.copy()
        frame["level"] = frame["exaa_lag1_daymean"]
    cols = feature_columns(frame, cfg)
    return frame[frame[cols].notna().all(axis=1)], cols


# Columns that are not rescaled (dummies, sin/cos).
UNSCALED_PREFIX = ("dow_", "holiday", "mtu_sin", "mtu_cos")
PRICE_LIKE = ("price_lag", "trend_", "exaa_lag")


def is_scaled(col: str) -> bool:
    return not col.startswith(UNSCALED_PREFIX)


def is_price(col: str) -> bool:
    return col.startswith(PRICE_LIKE)
