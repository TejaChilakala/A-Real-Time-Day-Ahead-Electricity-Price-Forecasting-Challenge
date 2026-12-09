"""Feature tables for the D-1 cut-offs 07:00, 08:00 and 09:00 (ICON-D2 from the KIT LSDF; decisions 06.12.2026).

Information set (CLAUDE.md "D-1", Notion "Notizen" 06.12.2026):
    D-1_07   ICON-D2 03 UTC run of D-1, SDAC lags d-1, d-2, d-7, gas, calendar (no week-ahead load)
    D-1_08   as D-1_07 plus the ENTSO-E week-ahead load (E2: feature ablation, the load is public at both cut-offs)
    D-1_09   ICON-D2 06 UTC run of D-1 (03 UTC when 09:00 Berlin is summer time), week-ahead load
    D-1_10   as D-1_09 plus JAO Core MaxBex / max. net positions DE (lastModifiedOn 09:50-09:52, n = 8 delivery days)
    D-1_11   as D-1_10 plus the ENTSO-E day-ahead load forecast of the delivery day (DE-LU; FR + NL + AT summed)
    D-1_12   as D-1_11 plus the EXAA price of the delivery day (auction 10:15 on D-1)
    D-1_10L  reference only (the D-1_10 of 08.12.2026): D-1_09 plus the day-ahead load, no MaxBex
Order of 10 and 11 swapped (decision Teja 09.12.2026, phase 2): MaxBex is out at 09:50-09:52, the day-ahead load
only has to be out by 10:00 (Eiser: typically ~10:30, not measured), so MaxBex belongs to 10:00 and the load to 11:00
(as decided on 02.12.). D-1_11 keeps its inputs (load + MaxBex); the old D-1_10 is kept as D-1_10L.
D-1_10/11/12 (decided 08.12.2026, Teja): one new information per step (ablation for hypothesis A); all three keep
the ICON-D2 06 UTC run (D-1_10 in summer time: 03 UTC, because 06 UTC is complete only at ~10:05 CEST), so in
winter time 09 -> 10 -> 11 -> 12 differ by exactly one data set; in summer time 10 -> 11 also changes 03 -> 06 UTC.
The 09 UTC run at 12:00 (winter only) is left out on purpose: it would add a second change to the EXAA step (B).
Training and live use the same run in winter (no run mix).
Run mix (E1, as Eiser): every cut-off is TRAINED on the 06 UTC history (from 25.10.2025; 03 UTC where 06 is missing,
else the day has no weather), the forecast day uses the run of its cut-off. Two tables per cut-off:
    features_<cutoff>.parquet        training version (06 UTC runs)
    features_<cutoff>_live.parquet   cut-off version (run of the cut-off; 03 UTC exists from 19.06.2026)
Backtests take the training rows from the first and the forecast-day row from the second; live does the same.
Deliberate deviation from "identical in training and live": the training runs are 3 h fresher than the live run.

Weather columns carry the D-3/D-2 names, so LEAR (cutoff_backtest) and the NN (pipeline/nn/features.py) read them
unchanged (E4): ws_<c5_0i|N1|N2|N3|O> wind speed 10 m (|u,v| per cell, regional mean; LSDF has no 100 m), linear
in time between hourly steps; t2m 2 m temperature (deg C, population-weighted c1); rad_c5_0i global irradiance =
direct + diffuse (W/m2), mean over the 15-min slot from DWD's quarter-hourly 'mean since run start' fields (hourly
fields, if a run has no quarter-hour steps, are disaggregated with the clear-sky index as for IFS). No gusts, no
EPS spread (E5: later as a pre-specified ablation).

Usage (repository root, data/training/lsdf_icon_d2 present):
    python -m pipeline.features.icon_d1 --cutoff D-1_07
    python -m pipeline.features.icon_d1 --cutoff all
Importing this module registers the D-1 cut-offs in pipeline.features.build.CUTOFFS (build.py itself is untouched:
it is hashed into the D-3/D-2 weather cache key).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline.features import build as fb
from pipeline.features import wind120
from pipeline.features.solar import disaggregate_block_means

LSDF = fb.DATA / "lsdf_icon_d2"
LAND, OFFSHORE = fb.LAND, fb.OFFSHORE
TRAIN_HOURS = ("06", "03")  # E1: 06 UTC history, 03 UTC if the 06 UTC run is missing
WEATHER = [f"ws_{r}" for r in LAND + OFFSHORE] + ["t2m"] + [f"rad_{r}" for r in LAND]


@dataclass(frozen=True)
class D1Cutoff:
    name: str
    clock: int              # cut-off hour, Berlin
    winter_hour: str        # ICON-D2 run of the cut-off (UTC) in winter time
    summer_hour: str        # ... and in summer time
    week_load: bool
    wind: str = "10m"                   # "10m" | "120m" | "pc" (capacity factor of the 120 m wind)
    train_hours: tuple = TRAIN_HOURS    # training run order (first available run wins)
    day_load: bool = False              # ENTSO-E day-ahead load forecast of D (D-1_11 on; D-1_10L)
    maxbex: bool = False                # JAO Core MaxBex / net positions DE (D-1_10 on)
    exaa_d: bool = False                # EXAA price of D (D-1_12)


D1 = {
    "D-1_07": D1Cutoff("D-1_07", 7, "03", "03", False),
    "D-1_08": D1Cutoff("D-1_08", 8, "03", "03", True),
    "D-1_09": D1Cutoff("D-1_09", 9, "06", "03", True),
}
# Pre-specified wind variants (07.12.2026, Teja; list and rule in reports/d1_backtest/wind120_preregistration.md):
#   <cutoff>a  10 m wind as now, training runs 06 -> 03 -> 09 UTC (adds 05.-25.10.2025 from 09 UTC): reference
#   <cutoff>w  as a, wind at 120 m (Open-Meteo; else 10 m x fixed ratio)
#   <cutoff>p  as w, capacity factor of the power curve instead of the wind speed (columns keep the ws_ names)
VARIANT_HOURS = ("06", "03", "09")
for _b in list(D1):
    for _s, _w in (("a", "10m"), ("w", "120m"), ("p", "pc")):
        D1[_b + _s] = D1Cutoff(_b + _s, D1[_b].clock, D1[_b].winter_hour, D1[_b].summer_hour, D1[_b].week_load,
                               _w, VARIANT_HOURS)

D1.update({
    "D-1_10": D1Cutoff("D-1_10", 10, "06", "03", True, maxbex=True),
    "D-1_11": D1Cutoff("D-1_11", 11, "06", "06", True, day_load=True, maxbex=True),
    "D-1_12": D1Cutoff("D-1_12", 12, "06", "06", True, day_load=True, maxbex=True, exaa_d=True),
    "D-1_10L": D1Cutoff("D-1_10L", 10, "06", "03", True, day_load=True),  # reference: the D-1_10 of 08.12.2026
})
LATE = ("D-1_10", "D-1_11", "D-1_12")
WEEK_LOAD = {k for k, v in D1.items() if v.week_load}
for _k in D1:
    fb.CUTOFFS.setdefault(_k, fb.Cutoff(_k, 1, (1, 2, 7)))


def is_d1(cutoff: str) -> bool:
    return cutoff in D1


def live_hour(cutoff: str, run_day: pd.Timestamp) -> str:
    """ICON-D2 run hour of the cut-off on run day D-1 (summer/winter time of the cut-off clock)."""
    c = D1[cutoff]
    t = pd.Timestamp(run_day.date()).tz_localize(fb.TZ) + pd.Timedelta(hours=c.clock)
    return c.summer_hour if t.dst() != pd.Timedelta(0) else c.winter_hour


# Runs a live table may use: the cut-off run and, if it is missing, the next older runs of the same model. 00 UTC
# (decision Teja 09.12.2026) is fetched from DWD only as a live fallback (07/08 Uhr and every 03 UTC cut-off); the
# training table never uses it (E1: 06 UTC history, 03 UTC where 06 is missing).
LIVE_HOURS = ("00", "03", "06")


def live_hours(cutoff: str, run_day: pd.Timestamp) -> tuple[str, ...]:
    """Cut-off run first, then the older runs of the same day, newest first (e.g. 06 -> 03 -> 00)."""
    h0 = live_hour(cutoff, run_day)
    return (h0,) + tuple(sorted((x for x in LIVE_HOURS if int(x) < int(h0)), reverse=True))


# ----------------------------------------------------------------------------- one run
def run_file(run_day: pd.Timestamp, hour: str) -> Path:
    return LSDF / "det" / f"{run_day:%Y}" / f"{run_day:%Y%m%d}_{hour}.parquet"


@lru_cache(maxsize=1)
def run_status() -> dict:
    """{(kind, run): status} of the last manifest row per run ('ok' / 'incomplete' / ...)."""
    p = LSDF / "manifest_runs.csv"
    if not p.exists():
        return {}
    m = pd.read_csv(p, dtype=str).drop_duplicates(["kind", "run"], keep="last")
    return {(k, r): s for k, r, s in zip(m.kind, m.run, m.status)}


def _irradiance(rows: pd.DataFrame, run_start: pd.Timestamp, region: str, slots: pd.DatetimeIndex) -> np.ndarray:
    """Mean global irradiance per 15-min slot from DWD's 'mean since run start' (direct + diffuse)."""
    a = (rows[f"aswdir_s__{region}"] + rows[f"aswdifd_s__{region}"]).dropna().sort_index()
    tau = (a.index - run_start).total_seconds().to_numpy()
    energy = a.to_numpy() * tau                      # J/m2 since run start
    ends, dt = a.index[1:], np.diff(tau)
    means = np.diff(energy) / dt                     # mean flux over (t_i, t_i+1]
    out = np.full(len(slots), np.nan)
    quarter = dt == 900.0
    pos = {t: i for i, t in enumerate(ends[quarter])}
    q_means = means[quarter]
    for j, s in enumerate(slots):
        i = pos.get(s + pd.Timedelta(minutes=15))
        if i is not None:
            out[j] = q_means[i]
    miss = np.isnan(out)
    if miss.any():  # run without quarter-hour steps: hourly blocks, clear-sky disaggregation
        hourly = a[a.index.minute == 0]
        th = (hourly.index - run_start).total_seconds().to_numpy()
        hm = np.diff(hourly.to_numpy() * th) / np.diff(th)
        lat, lon = fb.region_centroids()[region]
        out[miss] = disaggregate_block_means(hourly.index[1:], hm, slots, lat, lon, block_hours=1)[miss]
    return np.clip(out, 0.0, None)


def weather_slots(run_day: pd.Timestamp, hour: str, slots: pd.DatetimeIndex,
                  wind: str = "10m") -> pd.DataFrame | None:
    """Weather features of one ICON-D2 run on the physical 15-min slots (UTC); None if the run is unusable.

    wind '120m' / 'pc': ws_* hold the 120 m wind / its capacity factor (wind120.py); attrs['wind_src'] says
    whether it came from Open-Meteo ('om') or from the converted 10 m wind ('conv')."""
    p = run_file(run_day, hour)
    if not p.exists() or run_status().get(("det", f"{run_day:%Y%m%d}_{hour}"), "ok") != "ok":
        return None
    d = pd.read_parquet(p).set_index("valid_time_utc").sort_index()
    d.index = pd.DatetimeIndex(d.index).tz_convert("UTC")
    full = d[d.step_min % 60 == 0]
    out = pd.DataFrame(index=slots)
    src = "10m"
    if wind == "10m":
        for r in LAND + OFFSHORE:
            out[f"ws_{r}"] = fb._interp_instant(full[f"ws10__{r}"], slots)
    else:
        ws10 = pd.DataFrame({r: full[f"ws10__{r}"] for r in LAND + OFFSHORE})
        hub, src = wind120.hub_wind(run_day, hour, ws10)
        for r in LAND + OFFSHORE:
            v = fb._interp_instant(hub[r], slots)
            out[f"ws_{r}"] = wind120.capacity_factor(v) if wind == "pc" else v
    out["t2m"] = fb._interp_instant(full["t_2m__pop_c1_00"] - 273.15, slots)
    start = pd.Timestamp(run_day.date()).tz_localize("UTC") + pd.Timedelta(hours=int(hour))
    for r in LAND:
        out[f"rad_{r}"] = _irradiance(d, start, r, slots)
    if not out.notna().all().all():
        return None
    out.attrs["wind_src"] = src
    return out


# ----------------------------------------------------------------------------- load, MaxBex, EXAA (10/11/12)
LOAD_AREAS = ("DE_LU", "FR", "NL", "AT")
JAO = fb.DATA / "jao"
# MaxBex aggregates (pre-specified 08.12.2026, not tuned): physical Core neighbours of DE-LU
CORE_NEIGHBOURS = ("AT", "BE", "CZ", "FR", "NL", "PL")


def _canonical(series: pd.Series, name: str) -> pd.DataFrame:
    from pipeline.lear.lear_model import build_daily_mtu_matrix
    m = build_daily_mtu_matrix(series, name)
    m.index = pd.DatetimeIndex(m.index).tz_localize(None).normalize()
    return m


@lru_cache(maxsize=1)
def day_load_canonical() -> dict:
    """ENTSO-E day-ahead total load forecast (A04, 15 min) per area as (date x 96) canonical matrices, MW."""
    out = {}
    for a in LOAD_AREAS:
        d = pd.read_csv(fb.DATA / "entsoe" / f"load_day_{a}.csv", parse_dates=["timestamp_utc"])
        d = d[d.resolution_min == 15]
        s = pd.Series(d.load_mw.to_numpy(float), index=pd.DatetimeIndex(d.timestamp_utc).tz_convert(fb.TZ))
        out[a] = _canonical(s[~s.index.duplicated(keep="last")].sort_index(), a)
    return out


@lru_cache(maxsize=1)
def maxbex_canonical() -> dict:
    """Hourly JAO Core values held over the 4 quarter-hours: import capacity into DE-LU (sum of MaxBex X>DE over
    the physical neighbours), export capacity (DE>X), and the min/max net position of DE (flow-based domain)."""
    mb = pd.read_csv(JAO / "maxbex_core.csv", parse_dates=["timestamp_utc"]).set_index("timestamp_utc")
    npos = pd.read_csv(JAO / "maxnetpos_core.csv", parse_dates=["timestamp_utc"]).set_index("timestamp_utc")
    h = pd.DataFrame({
        "maxbex_imp": mb[[f"{n}>DE" for n in CORE_NEIGHBOURS]].sum(axis=1, min_count=len(CORE_NEIGHBOURS)),
        "maxbex_exp": mb[[f"DE>{n}" for n in CORE_NEIGHBOURS]].sum(axis=1, min_count=len(CORE_NEIGHBOURS)),
    }).join(npos.rename(columns={"minDE": "netpos_min", "maxDE": "netpos_max"})[["netpos_min", "netpos_max"]],
            how="outer")
    h.index = pd.DatetimeIndex(h.index).tz_convert("UTC")
    q = h.reindex(pd.date_range(h.index.min(), h.index.max() + pd.Timedelta(minutes=45), freq="15min")).ffill(limit=3)
    q.index = q.index.tz_convert(fb.TZ)
    return {c: _canonical(q[c], c) for c in q.columns}


def _lookup(m: pd.DataFrame, days: pd.DatetimeIndex, mtu0: np.ndarray) -> np.ndarray:
    pos = {d: i for i, d in enumerate(m.index)}
    r = np.array([pos.get(x, -1) for x in days])
    return np.where(r >= 0, m.to_numpy()[np.maximum(r, 0), mtu0], np.nan)


# ----------------------------------------------------------------------------- tables
def _run_days(hours: tuple) -> list[pd.Timestamp]:
    days = set()
    for h in hours:
        days |= {pd.Timestamp(p.name[:8]) for p in (LSDF / "det").glob(f"20*/*_{h}.parquet")}
    return sorted(days)


def weather_table(cutoff: str, version: str, start=None, end=None, log=print) -> pd.DataFrame:
    """Physical-slot weather of all delivery days D = run day + 1 (version 'train' or 'live')."""
    rows, used = [], {}
    c = D1[cutoff]
    days = _run_days(c.train_hours if version == "train" else LIVE_HOURS)
    for run in days:
        d = run + pd.Timedelta(days=1)
        if (start and d < pd.Timestamp(start)) or (end and d > pd.Timestamp(end)):
            continue
        if version == "train":
            hours = c.train_hours
        else:  # cut-off run; if it is missing, the next older run of the same model (CLAUDE.md fallback rule)
            hours = live_hours(cutoff, run)
        slots = fb.physical_slots(d)
        for h in hours:
            w = weather_slots(run, h, slots, c.wind)
            if w is not None:
                key = f"{h}/{w.attrs['wind_src']}"
                rows.append(w.assign(weather_run=f"{run:%Y%m%d}_{h}_{w.attrs['wind_src']}"))
                used[key] = used.get(key, 0) + 1
                break
    log(f"{cutoff} {version}: {sum(used.values())} delivery days, runs used per hour/wind source {used}")
    return pd.concat(rows).sort_index()


def build(cutoff: str, version: str = "train", start=None, end=None, log=print) -> pd.DataFrame:
    """Long table (delivery_date, mtu) like build.build_features, for a D-1 cut-off."""
    co = fb.CUTOFFS[cutoff]
    w = weather_table(cutoff, version, start, end, log)
    runs = w.pop("weather_run")
    weather = fb.to_canonical(w)
    runs = runs.str.replace("_10m", "", regex=False)  # base cut-offs keep the old run labels
    run_of_day = runs.groupby(pd.DatetimeIndex(runs.index.tz_convert(fb.TZ).date)).first()
    idx = weather.index
    days = pd.DatetimeIndex(idx.get_level_values("delivery_date"))
    out = weather.copy()
    out.insert(0, "weather_run", run_of_day.reindex(days).to_numpy())
    out.insert(0, "run_date", days - pd.Timedelta(days=co.lead_days))
    prices = fb.sdac_canonical()
    pm, pos = prices.to_numpy(), {d: i for i, d in enumerate(prices.index)}
    mtu0 = idx.get_level_values("mtu").to_numpy().astype(int) - 1

    def lookup(day_index: pd.DatetimeIndex) -> np.ndarray:
        r = np.array([pos.get(x, -1) for x in day_index])
        return np.where(r >= 0, pm[np.maximum(r, 0), mtu0], np.nan)

    for k in co.price_lags:
        out[f"price_lag{k}"] = lookup(days - pd.Timedelta(days=k))
    if D1[cutoff].week_load:
        wl = fb.week_load().reindex(days)
        out["load_week_min"] = wl["load_week_min"].to_numpy()
        out["load_week_max"] = wl["load_week_max"].to_numpy()
    c1 = D1[cutoff]
    if c1.day_load:
        dl = day_load_canonical()
        out["load_de"] = _lookup(dl["DE_LU"], days, mtu0)
        out["load_nb"] = sum(_lookup(dl[a], days, mtu0) for a in ("FR", "NL", "AT"))
    if c1.maxbex:
        for k, m in maxbex_canonical().items():
            out[k] = _lookup(m, days, mtu0)
    if c1.exaa_d:  # EXAA of the delivery day itself (named like the D-2 lag, so LEAR/NN treat it as a price)
        from pipeline.features import exaa as fx
        out["exaa_lag0"] = _lookup(fx.exaa_canonical(), days, mtu0)
    gf = fb.gas_features(days, co.lead_days, log)
    for c in ("gas", "gas_chg7", "gas_rel28"):
        out[c] = gf[c].to_numpy()
    out = out.join(fb.calendar_features(idx))
    out["price"] = lookup(days)
    out.insert(0, "cutoff", cutoff)
    return out


# ----------------------------------------------------------------------------- cache
def input_fingerprint(cutoff: str | None = None) -> str:
    """Hash of the inputs; the wind variants also hash the Open-Meteo runs and the ratio table."""
    h = hashlib.sha256()
    if cutoff is not None and D1[cutoff].wind != "10m":
        for p in (wind120.OM_FILE, wind120.RATIO_FILE):
            h.update(p.read_bytes() if p.exists() else b"-")
    for p in sorted((LSDF / "det").glob("20*/*.parquet")):
        h.update(f"{p.name}:{p.stat().st_size}".encode())
    extra = []
    if cutoff is not None and D1[cutoff].day_load:
        extra += [fb.DATA / "entsoe" / f"load_day_{a}.csv" for a in LOAD_AREAS]
    if cutoff is not None and D1[cutoff].maxbex:
        extra += [JAO / "maxbex_core.csv", JAO / "maxnetpos_core.csv"]
    if cutoff is not None and D1[cutoff].exaa_d:
        extra += [fb.DATA / "entsoe" / "day_ahead_prices_DE_LU_exaa.csv"]
    for p in [LSDF / "manifest_runs.csv", fb.DATA / "entsoe" / "day_ahead_prices_DE_LU_sdac.csv",
              fb.DATA / "entsoe" / "load_week_DE_LU.csv", *sorted((fb.DATA / "gas_the").glob("*.csv")), *extra]:
        if p.exists():
            h.update(p.read_bytes())
    return h.hexdigest()


def _paths(cutoff: str, live: bool) -> tuple[Path, Path]:
    stem = f"features_{cutoff}{'_live' if live else ''}"
    return fb.OUT_DIR / f"{stem}.parquet", fb.OUT_DIR / f"{stem}.manifest.json"


def write_cache(cutoff: str, frame: pd.DataFrame, live: bool) -> Path:
    data, meta = _paths(cutoff, live)
    fb.OUT_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(data)
    runs = frame["weather_run"].groupby(level=0).first()
    meta.write_text(json.dumps({
        "cutoff": cutoff, "version": "live" if live else "train",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "code_commit": fb._git_commit(),
        "input_fingerprint": input_fingerprint(cutoff), "rows": len(frame),
        "delivery_dates": [str(frame.index.get_level_values(0).min().date()),
                           str(frame.index.get_level_values(0).max().date())],
        "n_days": int(frame.index.get_level_values(0).nunique()),
        "run_hours": runs.str[9:].value_counts().to_dict(), "columns": list(frame.columns),
        "missing_share": {c: round(float(frame[c].isna().mean()), 4) for c in frame.columns if frame[c].isna().any()},
    }, indent=1))
    return data


def load_cache(cutoff: str, check_inputs: bool = True, live: bool = False) -> pd.DataFrame:
    """D-1: training (or live) version from data/features; other cut-offs: build.load_cache."""
    if not is_d1(cutoff):
        return fb.load_cache(cutoff, check_inputs)
    data, meta = _paths(cutoff, live)
    if check_inputs and json.loads(meta.read_text())["input_fingerprint"] != input_fingerprint(cutoff):
        raise RuntimeError(f"Feature cache {cutoff}{' live' if live else ''} is stale (input data changed); "
                           f"rebuild: python -m pipeline.features.icon_d1 --cutoff {cutoff}")
    return pd.read_parquet(data)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", choices=sorted(D1) + ["all", "variants", "late"], required=True,
                    help="all = the three live cut-offs 07/08/09, variants = the 9 pre-specified wind variants, "
                         "late = D-1_10/11/12")
    ap.add_argument("--start")
    ap.add_argument("--end")
    a = ap.parse_args(argv)
    base = ["D-1_07", "D-1_08", "D-1_09"]
    sel = {"all": base, "late": list(LATE),
           "variants": [c for c in sorted(D1) if c not in base and c not in LATE]}.get(a.cutoff, [a.cutoff])
    for c in sel:
        for version in ("train", "live"):
            f = build(c, version, a.start, a.end)
            p = write_cache(c, f, version == "live")
            print(f"wrote {p} ({len(f)} rows, {f.index.get_level_values(0).nunique()} days)")


if __name__ == "__main__":
    main()
