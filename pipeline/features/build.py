"""Feature table for the cut-offs D-3 and D-2 (one row per delivery date and canonical MTU).

Information set per cut-off (decided 02.12.2026, see Notion "Umsetzung D-3/D-2"):
    D-3: IFS + IFS-ENS 00 UTC run of D-3, SDAC price lags d-3 and d-7, week-ahead load, calendar
    D-2: IFS + IFS-ENS 00 UTC run of D-2, SDAC price lags d-2, d-3 and d-7, week-ahead load, calendar

Weather features (15-min, then mapped to the 96 canonical local-clock MTUs like LEAR):
    ws_<region>      wind speed 100 m, 5 land clusters c5 and 4 offshore regions; |(u, v)| per grid
                     cell, then weighted regional mean; linear in time between 3-h steps
    rad_<region>     surface solar irradiance (W/m2), 5 land clusters c5; clear-sky-index
                     disaggregation of the 3-h block means (pipeline/features/solar.py)
    t2m              2 m temperature (deg C), population-weighted Germany; linear in time
    ens_sd_ws_land   IFS-ENS spread (std over 50 members) of wind 100 m, Germany (c1); linear in time
    ens_sd_ws_off    spread of the capacity-weighted offshore aggregate (aggregate per member first)
    ens_rel_sd_rad   relative spread std/mean of 6-h mean irradiance, Germany; 0 if mean <= 20 W/m2;
                     constant within each 6-h block

Gas (variable 18, decided 04.12.2026): THE gas day index (scripts/data/fetch_the_gas.py), one value per
delivery day, gas day G = run date - 1 (variant ii). Gas day G ends at 06:00 on the run date, i.e. 6 h
before the 12:00 cut-off; training uses the final value, live the final or else the last preliminary value.
    gas              index of gas day G (EUR/MWh)
    gas_chg7         gas(G) - gas(G-7)
    gas_rel28        gas(G) / mean gas(G-27 .. G); relative, so the MLP does not extrapolate beyond the
                     training range of absolute gas prices (variant P2, 04.12.2026)

Canonical MTUs: the autumn duplicate hour is averaged, the four absent spring MTUs are linearly
interpolated (pipeline.lear.lear_model.build_daily_mtu_matrix), identical to targets and price lags.

Usage (repository root):
    python -m pipeline.features.build --cutoff D-3
    python -m pipeline.features.build --cutoff D-2 --start 2026-08-01 --end 2026-08-31
Output: data/features/features_<cutoff>.parquet and features_<cutoff>.manifest.json (not in git).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import holidays
import numpy as np
import pandas as pd
import xarray as xr

from pipeline.features.solar import disaggregate_block_means
from pipeline.lear.lear_model import build_daily_mtu_matrix

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "data" / "training"
OUT_DIR = REPO / "data" / "features"
TZ = "Europe/Berlin"

LAND = [f"c5_0{i}" for i in range(5)]
OFFSHORE = ["N1", "N2", "N3", "O"]
RAD_NIGHT_THRESHOLD = 20.0  # W/m2, below: relative ENS spread set to 0


def _ns(t) -> np.ndarray:
    """Nanosecond integers of a datetime index (pandas may store us or ns)."""
    idx = pd.DatetimeIndex(t)
    # pandas >= 2 may store us; pandas 1.x (Python 3.9 setup) is always ns and has no as_unit.
    return idx.as_unit("ns").asi8 if hasattr(idx, "as_unit") else idx.asi8


@dataclass(frozen=True)
class Cutoff:
    name: str
    lead_days: int        # run date = delivery date - lead_days
    price_lags: tuple     # SDAC lags in days


CUTOFFS = {
    "D-3": Cutoff("D-3", 3, (3, 7)),
    "D-2": Cutoff("D-2", 2, (2, 3, 7)),
}


# ----------------------------------------------------------------------------- regions
@lru_cache(maxsize=1)
def _weights_table() -> pd.DataFrame:
    return pd.read_csv(DATA / "ifs_enfo_regions" / "region_weights.csv")


@lru_cache(maxsize=4)
def region_weight_arrays(lat: tuple, lon: tuple) -> dict:
    lat_a, lon_a = np.array(lat), np.array(lon)
    out = {}
    for name, g in _weights_table().groupby("region"):
        a = np.zeros((len(lat_a), len(lon_a)))
        i = np.abs(g.latitude.to_numpy()[:, None] - lat_a).argmin(1)
        j = np.abs(g.longitude.to_numpy()[:, None] - lon_a).argmin(1)
        np.add.at(a, (i, j), g.weight.to_numpy())
        out[name] = a
    return out


@lru_cache(maxsize=1)
def region_centroids() -> dict:
    """Weighted centroid (lat, lon) per region, used for the solar geometry."""
    out = {}
    for name, g in _weights_table().groupby("region"):
        w = g.weight.to_numpy()
        out[name] = (float((g.latitude * w).sum() / w.sum()), float((g.longitude * w).sum() / w.sum()))
    return out


@lru_cache(maxsize=1)
def offshore_capacity_weights() -> pd.Series:
    sys.path.insert(0, str(REPO / "scripts" / "data"))
    from regions import OFFSHORE_FARMS  # noqa: E402

    farms = pd.DataFrame(OFFSHORE_FARMS, columns=["name", "region", "mw", "lat", "lon"])
    w = farms.groupby("region").mw.sum()
    return w / w.sum()


# ----------------------------------------------------------------------------- IFS runs
def ifs_run_dir(run_date: pd.Timestamp) -> Path:
    return DATA / "ifs_oper" / "0p25" / f"{run_date:%Y}" / f"{run_date:%Y%m%d}00"


def ens_run_file(run_date: pd.Timestamp) -> Path:
    return DATA / "ifs_enfo_regions" / f"{run_date:%Y}" / f"{run_date:%Y%m%d}00.nc"


def _steps_hours(ds: xr.Dataset) -> np.ndarray:
    s = ds["step"].values
    if np.issubdtype(s.dtype, np.timedelta64):
        return (s / np.timedelta64(1, "h")).astype(int)
    return s.astype(int)


def ifs_regional(run_date: pd.Timestamp) -> pd.DataFrame:
    """Regional means of one IFS 00 UTC run, indexed by valid time (UTC), 3-hourly.

    Columns ws_*, t2m (instantaneous) and acc_* (accumulated radiation, J/m2).
    """
    d = ifs_run_dir(run_date)
    get = lambda v: xr.open_dataset(d / f"{v}.nc")  # noqa: E731
    u = get("u100")
    steps = _steps_hours(u)
    W = region_weight_arrays(tuple(u.latitude.values), tuple(u.longitude.values))
    mean = lambda a, reg: np.nansum(a * W[reg], axis=(1, 2))  # noqa: E731
    ws = np.hypot(u["u100"].values, get("v100")["v100"].values)
    acc = get("ssrd")["ssrd"].values
    t2m = get("t2m")["t2m"].values
    cols = {f"ws_{r}": mean(ws, r) for r in LAND + OFFSHORE}
    cols.update({f"acc_{r}": mean(acc, r) for r in LAND})
    cols["t2m"] = mean(t2m, "pop_c1_00") - 273.15
    run0 = pd.Timestamp(run_date.date(), tz="UTC")
    return pd.DataFrame(cols, index=run0 + pd.to_timedelta(steps, unit="h"))


def ens_regional(run_date: pd.Timestamp) -> pd.DataFrame:
    """IFS-ENS spread aggregates of one 00 UTC run, indexed by valid time (UTC), 6-hourly."""
    ds = xr.open_dataset(ens_run_file(run_date))
    steps = _steps_hours(ds)
    run0 = pd.Timestamp(run_date.date(), tz="UTC")
    wind = ds.wind100
    wo = offshore_capacity_weights()
    off_member = sum(wind.sel(region=r) * float(wo[r]) for r in OFFSHORE)
    rad_acc = ds.ssrd.sel(region="c1_00")
    rad = rad_acc.diff("step") / (6 * 3600.0)  # mean W/m2 over the preceding 6 h, per member
    m = rad.mean("member")
    rel = (rad.std("member") / m).where(m > RAD_NIGHT_THRESHOLD, 0.0)
    out = pd.DataFrame({
        "ens_sd_ws_land": wind.sel(region="c1_00").std("member").values,
        "ens_sd_ws_off": off_member.std("member").values,
    }, index=run0 + pd.to_timedelta(steps, unit="h"))
    out["ens_rel_sd_rad"] = np.nan
    out.loc[run0 + pd.to_timedelta(_steps_hours(rel.to_dataset(name="x")), unit="h"), "ens_rel_sd_rad"] = rel.values
    return out


# ----------------------------------------------------------------------------- 15-min weather
def physical_slots(delivery_date: pd.Timestamp) -> pd.DatetimeIndex:
    """Physical 15-min slot starts (UTC) of a local delivery day: 92, 96 or 100 slots."""
    start = pd.Timestamp(delivery_date.date()).tz_localize(TZ)
    end = (pd.Timestamp(delivery_date.date()) + pd.Timedelta(days=1)).tz_localize(TZ)
    return pd.date_range(start, end, freq="15min", inclusive="left").tz_convert("UTC")


def _interp_instant(series: pd.Series, slots: pd.DatetimeIndex, max_extrapolate_h: float = 0.0) -> np.ndarray:
    """Linear interpolation of instantaneous values at the slot midpoints.

    Slots up to max_extrapolate_h outside the available steps take the nearest value (constant
    extrapolation); further out they are NaN.
    """
    s = series.dropna()
    x = _ns(slots + pd.Timedelta("7.5min")).astype(float)
    xp = _ns(s.index).astype(float)
    out = np.interp(x, xp, s.to_numpy())
    tol = max_extrapolate_h * 3600 * 1e9
    out[(x < xp.min() - tol) | (x > xp.max() + tol)] = np.nan
    return out


def weather_slots(run_date: pd.Timestamp, slots: pd.DatetimeIndex) -> pd.DataFrame:
    """All weather features of one run on the given physical 15-min slots (UTC)."""
    ifs = ifs_regional(run_date)
    out = pd.DataFrame(index=slots)
    for c in [f"ws_{r}" for r in LAND + OFFSHORE] + ["t2m"]:
        out[c] = _interp_instant(ifs[c], slots)
    cen = region_centroids()
    for r in LAND:
        acc = ifs[f"acc_{r}"]
        block_mean = acc.diff().iloc[1:] / 10800.0
        out[f"rad_{r}"] = disaggregate_block_means(block_mean.index, block_mean.to_numpy(), slots, *cen[r])
    ens = ens_regional(run_date)
    # ENS steps start at 48 h; for D-2 the delivery day starts at step 46 h (summer) or 47 h (winter).
    # The first <= 2 h take the 48-h value (constant extrapolation).
    for c in ["ens_sd_ws_land", "ens_sd_ws_off"]:
        out[c] = _interp_instant(ens[c], slots, max_extrapolate_h=2.0)
    rel = ens["ens_rel_sd_rad"].dropna()
    bid = np.searchsorted(_ns(rel.index), _ns(slots), side="right")  # block (end - 6 h, end]
    ok = (bid < len(rel)) & (_ns(slots) >= _ns(rel.index - pd.Timedelta(hours=6))[np.minimum(bid, len(rel) - 1)])
    out["ens_rel_sd_rad"] = np.where(ok, rel.to_numpy()[np.minimum(bid, len(rel) - 1)], np.nan)
    # Slots before the first 6-h block (D-2: 22-24 UTC of the previous day) are always night in Germany.
    before = _ns(slots) < _ns(rel.index - pd.Timedelta(hours=6)).min()
    out.loc[before, "ens_rel_sd_rad"] = 0.0
    return out


WEATHER_COLUMNS = ([f"ws_{r}" for r in LAND + OFFSHORE] + ["t2m"] + [f"rad_{r}" for r in LAND]
                   + ["ens_sd_ws_land", "ens_sd_ws_off", "ens_rel_sd_rad"])


def _stack_keep_nan(m: pd.DataFrame) -> pd.Series:
    """stack() that keeps NaN rows on pandas 1.x (dropna) and >= 2.1 (future_stack)."""
    try:
        return m.stack(future_stack=True)
    except TypeError:
        return m.stack(dropna=False)


def to_canonical(frame_utc: pd.DataFrame) -> pd.DataFrame:
    """Physical 15-min frame -> long frame (delivery_date, mtu 1..96) per column."""
    local = frame_utc.copy()
    local.index = local.index.tz_convert(TZ)
    parts = []
    for c in local.columns:
        m = build_daily_mtu_matrix(local[c], c)
        parts.append(_stack_keep_nan(m).rename(c))
    long = pd.concat(parts, axis=1)
    long.index = pd.MultiIndex.from_arrays(
        [pd.DatetimeIndex(long.index.get_level_values(0)).tz_localize(None).normalize(),
         long.index.get_level_values(1).astype(int) + 1],
        names=["delivery_date", "mtu"])
    return long


# ----------------------------------------------------------------------------- other inputs
@lru_cache(maxsize=1)
def sdac_canonical() -> pd.DataFrame:
    """SDAC 15-min prices as a (date x 96) matrix of canonical MTUs (only 15-min resolution)."""
    p = pd.read_csv(DATA / "entsoe" / "day_ahead_prices_DE_LU_sdac.csv", parse_dates=["timestamp_utc"])
    p = p[p.resolution_min == 15]
    s = pd.Series(p.price_eur_mwh.to_numpy(), index=pd.DatetimeIndex(p.timestamp_utc).tz_convert(TZ))
    m = build_daily_mtu_matrix(s, "price")
    m.index = pd.DatetimeIndex(m.index).tz_localize(None).normalize()
    return m


@lru_cache(maxsize=1)
def week_load() -> pd.DataFrame:
    """Week-ahead load forecast DE-LU per delivery day: daily minimum (A60) and maximum (A61), MW."""
    w = pd.read_csv(DATA / "entsoe" / "load_week_DE_LU.csv")
    w["delivery_date"] = pd.to_datetime(w.delivery_day)
    t = w.pivot_table(index="delivery_date", columns="business_type", values="load_mw", aggfunc="mean")
    return t.rename(columns={"A60": "load_week_min", "A61": "load_week_max"})


GAS_LAG = 1  # gas day = run date - GAS_LAG (variant ii, 04.12.2026)


def gas_series(log=print) -> pd.Series:
    """Gas day index per gas day: final values, completed by the last preliminary value of a gas day.

    A preliminary row stamped t (Berlin) belongs to gas day (t - 6 h).date(); its index is the running
    value of that gas day, so the last row of a gas day is the closest preliminary value to the final one.
    """
    d = pd.read_csv(DATA / "gas_the" / "the_gas_day_index.csv", parse_dates=["gas_day"])
    s = pd.Series(d.index_eur_mwh.to_numpy(float), index=pd.DatetimeIndex(d.gas_day))
    p = DATA / "gas_the" / "preliminary_log.csv"
    if p.exists():
        q = pd.read_csv(p).dropna(subset=["index_eur_mwh"])
        t = pd.to_datetime(q.row_time_berlin.str[:19])
        q = q.assign(gas_day=(t - pd.Timedelta(hours=6)).dt.normalize(), t=t).sort_values(["t", "retrieved_utc"])
        last = q.groupby("gas_day").index_eur_mwh.last()
        new = last[~last.index.isin(s.index)]
        if len(new):
            log(f"gas: preliminary values used for gas days {[str(x.date()) for x in new.index]}")
        s = pd.concat([s, new]).sort_index()
    return s


def gas_features(days: pd.DatetimeIndex, lead: int, log=print) -> pd.DataFrame:
    """gas and gas_chg7 per delivery day; a missing gas day takes the latest earlier one (max. 3 days)."""
    s = gas_series(log)
    full = s.reindex(pd.date_range(s.index.min(), max(s.index.max(), days.max()))).ffill(limit=3)
    g = days - pd.Timedelta(days=lead + GAS_LAG)
    miss = sorted({str(x.date()) for x in g if x not in s.index and x >= s.index.min()})
    if miss:
        log(f"gas: fallback to an earlier gas day for {miss}")
    gas = full.reindex(g).to_numpy()
    m28 = full.rolling(28, min_periods=20).mean()
    return pd.DataFrame({"gas": gas, "gas_chg7": gas - full.reindex(g - pd.Timedelta(days=7)).to_numpy(),
                         "gas_rel28": gas / m28.reindex(g).to_numpy()})


def calendar_features(index: pd.MultiIndex) -> pd.DataFrame:
    dates = pd.DatetimeIndex(index.get_level_values("delivery_date"))
    mtu = index.get_level_values("mtu").to_numpy()
    de = holidays.Germany(years=sorted(set(dates.year)))
    angle = 2 * np.pi * (mtu - 1) / 96
    return pd.DataFrame({
        "dow": dates.day_of_week,
        "holiday": np.array([d.date() in de for d in dates], dtype=int),
        "mtu_sin": np.sin(angle),
        "mtu_cos": np.cos(angle),
    }, index=index)


# ----------------------------------------------------------------------------- weather cache
# IFS runs never change after download, so the per-run weather blocks (the expensive NetCDF part) are cached in
# data/features/weather_lead<L>.parquet. A block is reused only if its run files are unchanged (run_key) and the
# feature code is unchanged (code hash); price lags, load, gas and calendar are always recomputed (cheap).
WEATHER_CODE_FILES = [Path(__file__), Path(__file__).with_name("solar.py"),
                      DATA / "ifs_enfo_regions" / "region_weights.csv"]


def weather_code_hash() -> str:
    h = hashlib.sha256()
    for f in WEATHER_CODE_FILES:
        h.update(f.read_bytes())
    return h.hexdigest()


def run_key(run: pd.Timestamp) -> str:
    """Content key of one run: oper manifest bytes + ENS file size."""
    man = ifs_run_dir(run) / "manifest.json"
    ens = ens_run_file(run)
    h = hashlib.sha256(man.read_bytes() if man.exists() else b"")
    h.update(str(ens.stat().st_size if ens.exists() else -1).encode())
    return h.hexdigest()[:16]


def _weather_cache_paths(lead: int) -> tuple[Path, Path]:
    return OUT_DIR / f"weather_lead{lead}.parquet", OUT_DIR / f"weather_lead{lead}.keys.json"


def load_weather_cache(lead: int) -> tuple[pd.DataFrame | None, dict]:
    data, meta = _weather_cache_paths(lead)
    if not (data.exists() and meta.exists()):
        return None, {}
    m = json.loads(meta.read_text())
    if m.get("code_hash") != weather_code_hash():
        return None, {}
    return pd.read_parquet(data), m.get("runs", {})


def save_weather_cache(lead: int, frame: pd.DataFrame, keys: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data, meta = _weather_cache_paths(lead)
    frame.to_parquet(data)
    meta.write_text(json.dumps({"code_hash": weather_code_hash(), "runs": keys}, indent=0))


# ----------------------------------------------------------------------------- assembly
def build_features(cutoff: str, start: str | None = None, end: str | None = None,
                   include_week_load: bool = True, log=print, use_weather_cache: bool = True) -> pd.DataFrame:
    """Long feature table for all delivery dates whose cut-off run exists in data/training."""
    co = CUTOFFS[cutoff]
    prices = sdac_canonical()
    first = prices.index.min() + pd.Timedelta(days=max(co.price_lags))
    runs = sorted(p.name[:8] for p in (DATA / "ifs_oper" / "0p25").glob("20*/*") if (p / "manifest.json").exists())
    dates = [pd.Timestamp(r) + pd.Timedelta(days=co.lead_days) for r in runs]
    dates = [d for d in dates if d >= first]
    if start:
        dates = [d for d in dates if d >= pd.Timestamp(start)]
    if end:
        dates = [d for d in dates if d <= pd.Timestamp(end)]
    use_weather_cache = use_weather_cache and not (start or end)  # cache always holds the full run set
    cache, keys = load_weather_cache(co.lead_days) if use_weather_cache else (None, {})
    cached = dict(tuple(cache.groupby("_run"))) if cache is not None else {}
    blocks, new_keys, n_new = [], {}, 0
    for d in dates:
        run = d - pd.Timedelta(days=co.lead_days)
        if not ens_run_file(run).exists():
            log(f"skip {d.date()}: ENS run {run.date()} missing")
            continue
        rk, key = run.strftime("%Y%m%d"), run_key(run)
        if rk in cached and keys.get(rk) == key:
            blk = cached[rk].drop(columns="_run")
        else:  # new or changed run: read the NetCDF files (the expensive part)
            blk = weather_slots(run, physical_slots(d))
            n_new += 1
        blocks.append(blk.assign(_run=rk))
        new_keys[rk] = key
    weather_utc = pd.concat(blocks).sort_index()
    if use_weather_cache and (n_new or set(new_keys) != set(keys)):
        save_weather_cache(co.lead_days, weather_utc, new_keys)
    log(f"weather: {len(new_keys)} runs, {n_new} read from NetCDF, {len(new_keys) - n_new} from cache")
    weather = to_canonical(weather_utc.drop(columns="_run"))
    idx = weather.index
    days = pd.DatetimeIndex(idx.get_level_values("delivery_date"))
    mtu0 = idx.get_level_values("mtu").to_numpy().astype(int) - 1
    out = weather.copy()
    out.insert(0, "run_date", days - pd.Timedelta(days=co.lead_days))
    pm = prices.to_numpy()
    pos = {d: i for i, d in enumerate(prices.index)}

    def lookup(day_index: pd.DatetimeIndex) -> np.ndarray:
        rows = np.array([pos.get(x, -1) for x in day_index])
        vals = np.where(rows >= 0, pm[np.maximum(rows, 0), mtu0], np.nan)
        return vals

    for k in co.price_lags:
        out[f"price_lag{k}"] = lookup(days - pd.Timedelta(days=k))
    if include_week_load:
        wl = week_load().reindex(days)
        out["load_week_min"] = wl["load_week_min"].to_numpy()
        out["load_week_max"] = wl["load_week_max"].to_numpy()
    gf = gas_features(days, co.lead_days, log)
    for c in ("gas", "gas_chg7", "gas_rel28"):
        out[c] = gf[c].to_numpy()
    out = out.join(calendar_features(idx))
    out["price"] = lookup(days)
    out.insert(0, "cutoff", co.name)
    return out


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    except Exception:  # pragma: no cover
        return "unknown"


def _input_fingerprint() -> str:
    """sha256 over the IFS/ENS run manifests list and the ENTSO-E CSVs (cheap, content-based)."""
    h = hashlib.sha256()
    for p in sorted((DATA / "ifs_oper" / "0p25").glob("20*/*/manifest.json")):
        h.update(p.read_bytes())
    for p in sorted((DATA / "ifs_enfo_regions").glob("20*/*.nc")):
        h.update(f"{p.name}:{p.stat().st_size}".encode())
    for name in ["day_ahead_prices_DE_LU_sdac.csv", "load_week_DE_LU.csv"]:
        h.update((DATA / "entsoe" / name).read_bytes())
    for p in sorted((DATA / "gas_the").glob("*.csv")):
        h.update(p.read_bytes())
    h.update((DATA / "ifs_enfo_regions" / "region_weights.csv").read_bytes())
    return h.hexdigest()


def write_cache(cutoff: str, frame: pd.DataFrame) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"features_{cutoff}.parquet"
    frame.to_parquet(path)
    manifest = {
        "cutoff": cutoff,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "code_commit": _git_commit(),
        "input_fingerprint": _input_fingerprint(),
        "rows": len(frame),
        "delivery_dates": [str(frame.index.get_level_values(0).min().date()), str(frame.index.get_level_values(0).max().date())],
        "n_days": int(frame.index.get_level_values(0).nunique()),
        "columns": list(frame.columns),
        "missing_share": {c: round(float(frame[c].isna().mean()), 4) for c in frame.columns if frame[c].isna().any()},
    }
    (OUT_DIR / f"features_{cutoff}.manifest.json").write_text(json.dumps(manifest, indent=1))
    return path


def load_cache(cutoff: str, check_inputs: bool = True) -> pd.DataFrame:
    """Read the cached table; raise if it was built from different input data."""
    man = json.loads((OUT_DIR / f"features_{cutoff}.manifest.json").read_text())
    if check_inputs and man["input_fingerprint"] != _input_fingerprint():
        raise RuntimeError(f"Feature cache {cutoff} is stale (input data changed); rebuild it.")
    return pd.read_parquet(OUT_DIR / f"features_{cutoff}.parquet")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", choices=sorted(CUTOFFS), required=True)
    ap.add_argument("--start")
    ap.add_argument("--end")
    args = ap.parse_args(argv)
    frame = build_features(args.cutoff, args.start, args.end)
    path = write_cache(args.cutoff, frame)
    print(f"wrote {path} ({len(frame)} rows, {frame.index.get_level_values(0).nunique()} days)")


if __name__ == "__main__":
    main()
