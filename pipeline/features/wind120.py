"""Wind at hub height (120 m) for the D-1 cut-offs and the wind power curve (variant decided 07.12.2026, Teja).

Source order per ICON-D2 run (run day R, run hour H; hourly values, interpolated to 15 min afterwards):
    1. Open-Meteo single runs, wind_speed_120m of run R_H (data/training/open_meteo/icon_d2_wind120), if complete
    2. LSDF/DWD 10 m wind of the same run x fixed ratio 120 m / 10 m per region and UTC hour of day
    3. (caller) the same for another run: 06 -> 03 -> 09 UTC in training, next older run live
Regions: land c5_00..04 = mean of the 25 Open-Meteo c25 points weighted by the share of c5 grid points that
fall into each c25 cluster (the clusterings are not nested); offshore N1, N2, N3, O = Open-Meteo point of the
park centroid. The LSDF columns are area means (c5) and park-cell means (offshore), so the ratio also absorbs the
point-vs-area difference.

Ratio (fixed, pre-specified 07.12.2026): sum(120 m) / sum(10 m) per region and UTC hour over the overlap of
06 UTC runs with delivery days 03.04.-31.08.2026 (before the autumn test period, weather only, no prices).
Stored in RATIO_FILE so backtests and live use the same numbers; refit only by an explicit decision.

Power curve (fixed, generic, not fitted): capacity factor 0 below 3 m/s, (v^3 - 3^3) / (12^3 - 3^3) from 3 to
12 m/s, 1 from 12 to 25 m/s, 0 from 25 m/s (cut-out). Applied per region and 15-min slot to the regional 120 m
wind; that is not the regional mean of per-turbine output (convexity), a limitation to report.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline.features import build as fb

OM_DIR = fb.DATA / "open_meteo" / "icon_d2_wind120"
OM_FILE = OM_DIR / "wind120_runs.parquet"
RATIO_FILE = OM_DIR / "ratio_120m_10m.csv"
CLUSTERS = fb.REPO / "data" / "clustering"
RATIO_DAYS = (pd.Timestamp("2026-04-03"), pd.Timestamp("2026-08-31"))  # delivery days used for the ratio
REGIONS = list(fb.LAND) + list(fb.OFFSHORE)
CUT_IN, RATED, CUT_OUT = 3.0, 12.0, 25.0


def capacity_factor(v: np.ndarray | pd.Series) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    cf = np.clip((v ** 3 - CUT_IN ** 3) / (RATED ** 3 - CUT_IN ** 3), 0.0, 1.0)
    cf = np.where(v >= CUT_OUT, 0.0, cf)
    return np.where(np.isnan(v), np.nan, cf)


@lru_cache(maxsize=1)
def c25_to_c5() -> pd.DataFrame:
    """Weights (c25 point x c5 region): share of a c5 cluster's grid points inside each c25 cluster."""
    a = pd.read_parquet(CLUSTERS / "icon_d2_clustering_c5.parquet")
    b = pd.read_parquet(CLUSTERS / "icon_d2_clustering_c25.parquet")
    assert (a[["lon", "lat"]].to_numpy() == b[["lon", "lat"]].to_numpy()).all(), "cluster grids differ"
    m = pd.crosstab(b["cluster_id"], a["cluster_id"]).astype(float)
    m = m / m.sum(axis=0)
    m.index = [f"c25_{int(i):02d}" for i in m.index]
    m.columns = [f"c5_{int(i):02d}" for i in m.columns]
    return m


@lru_cache(maxsize=1)
def om_runs() -> dict:
    """{(run_day, 'HH'): DataFrame(valid_time_utc hourly x regions)} for complete Open-Meteo runs."""
    if not OM_FILE.exists():
        return {}
    w = pd.read_parquet(OM_FILE)
    out, W = {}, c25_to_c5()
    for run, g in w.groupby("run_utc"):
        p = g.pivot_table(index="timestamp_utc", columns="point", values="wind_speed_120m", dropna=False)
        if p.isna().any().any() or len(p) < 47 or p.shape[1] < 29:
            continue
        land = p[W.index].to_numpy() @ W.to_numpy()
        df = pd.DataFrame(land, index=p.index, columns=W.columns)
        for r in fb.OFFSHORE:
            df[r] = p[r]
        df.index = pd.DatetimeIndex(df.index).tz_convert("UTC")
        run = pd.Timestamp(run)
        out[(pd.Timestamp(run.date()), f"{run.hour:02d}")] = df[REGIONS]
    return out


@lru_cache(maxsize=1)
def ratio() -> pd.DataFrame:
    """Fixed ratio table (24 UTC hours x regions) from RATIO_FILE."""
    r = pd.read_csv(RATIO_FILE, index_col="hour_utc")
    return r[REGIONS]


def convert(ws10_hourly: pd.DataFrame) -> pd.DataFrame:
    """10 m hourly wind (valid time UTC x regions) -> 120 m with the fixed ratio."""
    r = ratio().reindex(ws10_hourly.index.hour).to_numpy()
    return pd.DataFrame(ws10_hourly[REGIONS].to_numpy() * r, index=ws10_hourly.index, columns=REGIONS)


def fit_ratio(lsdf_hourly: dict, write: bool = True) -> pd.DataFrame:
    """Estimate the ratio from {(run_day, '06'): 10 m hourly frame} and the Open-Meteo 06 UTC runs."""
    om, num, den = om_runs(), [], []
    for (day, h), ws10 in lsdf_hourly.items():
        d = day + pd.Timedelta(days=1)
        if h != "06" or not (RATIO_DAYS[0] <= d <= RATIO_DAYS[1]) or (day, h) not in om:
            continue
        o = om[(day, h)]
        t = o.index.intersection(ws10.index)
        t = t[pd.DatetimeIndex(t).tz_convert(fb.TZ).normalize().tz_localize(None) == d]
        num.append(o.loc[t])
        den.append(ws10.loc[t, REGIONS])
    a, b = pd.concat(num), pd.concat(den)
    r = a.groupby(a.index.hour).sum() / b.groupby(b.index.hour).sum()
    r.index.name = "hour_utc"
    r = r.round(4)
    if write:
        r.to_csv(RATIO_FILE)
        ratio.cache_clear()
    return r


def hub_wind(run_day: pd.Timestamp, hour: str, ws10_hourly: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """120 m hourly wind of one run and its source ('om' or 'conv')."""
    o = om_runs().get((pd.Timestamp(run_day), hour))
    if o is not None:
        return o, "om"
    return convert(ws10_hourly), "conv"
