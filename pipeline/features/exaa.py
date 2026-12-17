"""EXAA price lag for the D-2 cut-off (decided 03.12.2026, Teja).

The EXAA auction at 10:15 on day D-2 clears the delivery day D-1; its result is public before the D-2 cut-off
(12:00 on D-2), so the D-2 information set contains the EXAA price of D-1 per MTU:
    exaa_lag1    EXAA price of the same canonical MTU on delivery day D-1 (EUR/MWh)
(The EXAA price of the delivery day D itself only arrives at the D-1 12:00 cut-off.)
The ENTSO-E publication time of the EXAA result was not measured; the live run logs it.

Kept outside pipeline/features/build.py on purpose (decision 04.12.2026): build.py is hashed into the key of the
weather cache (weather_code_hash), so any edit there would invalidate the D-3 weather cache. This module is
applied on top of build.build_features and only for cut-offs listed in EXAA_LAGS; D-3 is untouched.

Usage (repository root):
    python -m pipeline.features.exaa --cutoff D-2              # features with EXAA -> data/features/features_D-2.parquet
Live and backtest code call build(cutoff) instead of build.build_features(cutoff).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from functools import lru_cache

import numpy as np
import pandas as pd

from pipeline.features import build as fb
from pipeline.lear.lear_model import build_daily_mtu_matrix

EXAA_CSV = fb.DATA / "entsoe" / "day_ahead_prices_DE_LU_exaa.csv"
# EXAA lags (days before the delivery day) per cut-off; a cut-off not listed gets no EXAA column.
EXAA_LAGS = {"D-2": (1,)}


def exaa_lags(cutoff: str) -> tuple:
    return EXAA_LAGS.get(cutoff, ())


@lru_cache(maxsize=1)
def exaa_canonical() -> pd.DataFrame:
    """EXAA 15-min prices as a (date x 96) matrix of canonical MTUs, like build.sdac_canonical."""
    p = pd.read_csv(EXAA_CSV, parse_dates=["timestamp_utc"])
    p = p[p.resolution_min == 15]
    s = pd.Series(p.price_eur_mwh.to_numpy(), index=pd.DatetimeIndex(p.timestamp_utc).tz_convert(fb.TZ))
    s = s[~s.index.duplicated(keep="last")].sort_index()
    m = build_daily_mtu_matrix(s, "exaa")
    m.index = pd.DatetimeIndex(m.index).tz_localize(None).normalize()
    return m


def auction_age(days) -> np.ndarray:
    """Days between the EXAA auction that cleared each delivery day and the delivery day itself (D-1_12, 15.12.2026).

    EXAA auctions on working days only (docs/notion/datenquellen.md: "werktags", Friday clears Saturday to Monday);
    Austrian public holidays as non-working days follow datenquellen.md section 14 (holidays AT for EXAA gaps). Rule used here (ASSUMPTION, not checked against the EXAA
    trading calendar): delivery day D is cleared by the latest Austrian working day <= D-1, i.e. the working day
    before a holiday also clears every day up to the next working day. 24.12. and 31.12. count as working days.
    Typical values: Tue-Sat 1, Sun 2, Mon 3; e.g. Sun 27.12.2026 4 (auction Thu 24.12.).
    """
    import holidays

    days = pd.DatetimeIndex(days).normalize()
    if len(days) == 0:
        return np.zeros(0, dtype=float)
    years = range(days.min().year - 1, days.max().year + 1)
    at = holidays.Austria(years=years)
    out = np.empty(len(days), dtype=float)
    cache: dict = {}
    for i, d in enumerate(days):
        if d not in cache:
            a = d - pd.Timedelta(days=1)
            while a.dayofweek >= 5 or a.date() in at:
                a -= pd.Timedelta(days=1)
            cache[d] = float((d - a).days)
        out[i] = cache[d]
    return out


def exaa_previous_day(days, mtu0: np.ndarray) -> np.ndarray:
    """EXAA price of the same canonical MTU on the day before each delivery day (NaN where missing)."""
    m = exaa_canonical()
    pm = m.to_numpy()
    pos = {d: i for i, d in enumerate(m.index)}
    rows = np.array([pos.get(x, -1) for x in pd.DatetimeIndex(days) - pd.Timedelta(days=1)])
    return np.where(rows >= 0, pm[np.maximum(rows, 0), mtu0], np.nan)


def add_exaa(frame: pd.DataFrame, cutoff: str) -> pd.DataFrame:
    """Insert exaa_lag<k> columns (before `price`) for the cut-off's EXAA lags; unchanged frame otherwise."""
    lags = exaa_lags(cutoff)
    if not lags:
        return frame
    m = exaa_canonical()
    pm = m.to_numpy()
    pos = {d: i for i, d in enumerate(m.index)}
    days = pd.DatetimeIndex(frame.index.get_level_values("delivery_date"))
    mtu0 = frame.index.get_level_values("mtu").to_numpy().astype(int) - 1
    out = frame.copy()
    for k in lags:
        rows = np.array([pos.get(x, -1) for x in days - pd.Timedelta(days=k)])
        vals = np.where(rows >= 0, pm[np.maximum(rows, 0), mtu0], np.nan)
        out.insert(out.columns.get_loc("price"), f"exaa_lag{k}", vals)
    return out


def build(cutoff: str, start: str | None = None, end: str | None = None, log=print, **kw) -> pd.DataFrame:
    """build.build_features plus the EXAA lags of the cut-off."""
    return add_exaa(fb.build_features(cutoff, start, end, log=log, **kw), cutoff)


def exaa_fingerprint() -> str:
    return hashlib.sha256(EXAA_CSV.read_bytes()).hexdigest()


def write_cache(cutoff: str, frame: pd.DataFrame):
    """build.write_cache plus the EXAA file hash in the manifest (only for cut-offs with EXAA)."""
    path = fb.write_cache(cutoff, frame)
    if exaa_lags(cutoff):
        man_path = fb.OUT_DIR / f"features_{cutoff}.manifest.json"
        man = json.loads(man_path.read_text())
        man["exaa_fingerprint"] = exaa_fingerprint()
        man_path.write_text(json.dumps(man, indent=1))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", choices=sorted(fb.CUTOFFS), required=True)
    ap.add_argument("--start")
    ap.add_argument("--end")
    a = ap.parse_args(argv)
    frame = build(a.cutoff, a.start, a.end)
    path = write_cache(a.cutoff, frame)
    print(f"wrote {path} ({len(frame)} rows, {frame.index.get_level_values(0).nunique()} days, "
          f"EXAA lags {exaa_lags(a.cutoff) or 'none'})")


if __name__ == "__main__":
    main()
