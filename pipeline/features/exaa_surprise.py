"""Forecast change since the EXAA auction (D-1_12, idea and OK Teja 29.12.2026).

On days with an old EXAA price (auction age >= 2: Sundays, Mondays, after holidays) the price reflects the weather
forecast of the auction morning. surprise = current forecast (ICON-D2 of the cut-off table) minus the IFS 00 UTC forecast
of the auction day (lead 2 for age 2, lead 3 for age >= 3), as daily means of wind on land, wind offshore and radiation.
For age >= 4 the lead-3 run is newer than the auction (older runs do not reach the delivery day), so the change is
understated. IFS (wind 100 m) and ICON-D2 (wind 10 m) differ systematically: the IFS value is mapped by a linear
regression fitted only on earlier delivery days (expanding, >= MIN_DAYS), and the difference is divided by the standard
deviation of that fit. Days with a fresh EXAA price have the value 0. No look-ahead: values of past days never change.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pipeline.features import build as fb
from pipeline.features.exaa import auction_age

NAMES = ["land", "off", "rad"]
COLUMNS = [f"sur_{n}" for n in NAMES]
MIN_DAYS = 20
RIDGE = 5.0
CLIP = 100.0       # EUR/MWh, training values of the correction (price spikes)
MIN_STALE = 15


def daily_weather(f: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({"land": f[[c for c in f if c.startswith("ws_c5")]].mean(axis=1),
                        "off": f[["ws_N1", "ws_N2", "ws_N3", "ws_O"]].mean(axis=1),
                        "rad": f[[c for c in f if c.startswith("rad_c5")]].mean(axis=1)}).groupby(level=0).mean()
    out.index = pd.DatetimeIndex(out.index)
    return out


def surprise(current: pd.DataFrame, leads: dict[int, pd.DataFrame] | None = None) -> pd.DataFrame:
    """Daily table (COLUMNS, age) for the delivery days of `current` (feature table of the cut-off); NaN where the
    old forecast or enough history is missing. leads: weather tables of leads 2 and 3 (default: weather caches)."""
    new = daily_weather(current)
    if leads is None:
        leads = {k: fb.to_canonical(fb.load_weather_cache(k)[0].drop(columns="_run")) for k in (2, 3)}
    old = {k: daily_weather(v).reindex(new.index) for k, v in leads.items()}
    age = pd.Series(auction_age(new.index), index=new.index)
    out = pd.DataFrame(0.0, index=new.index, columns=COLUMNS)
    for d in new.index[age >= 2]:
        o = old[2 if age[d] == 2 else 3]
        for n in NAMES:
            past = pd.concat([o[n], new[n]], axis=1, keys=["o", "n"]).loc[:d - pd.Timedelta(days=1)].dropna()
            if len(past) < MIN_DAYS:
                out.loc[d, f"sur_{n}"] = np.nan
                continue
            b, a = np.polyfit(past.o, past.n, 1)
            sd = float((past.n - a - b * past.o).std())
            out.loc[d, f"sur_{n}"] = (new.at[d, n] - a - b * o.at[d, n]) / sd
    return out.assign(age=age)


def level_correction(sur: pd.DataFrame, sdac: pd.Series, exaa: pd.Series) -> pd.Series:
    """Expected SDAC - EXAA (daily mean) on days with an old EXAA price, 0 on fresh days: ridge regression on the
    surprises and the SDAC - EXAA spread of the day before, fitted on the earlier such days only."""
    e = (sdac - exaa).reindex(sur.index).clip(-CLIP, CLIP)
    X = sur[COLUMNS].assign(sp1=(sdac - exaa).clip(-CLIP, CLIP).reindex(sur.index - pd.Timedelta(days=1)).to_numpy())
    stale = X.notna().all(axis=1) & (sur.age >= 2)
    out = pd.Series(0.0, index=sur.index)
    for d in sur.index[stale]:
        tr = X.index[stale & (X.index < d) & e.notna()]
        if len(tr) < MIN_STALE:
            continue
        mu, sd = X.loc[tr].mean(), X.loc[tr].std()
        Z, y = ((X.loc[tr] - mu) / sd).to_numpy(), e.loc[tr].to_numpy()
        b = np.linalg.solve(Z.T @ Z + RIDGE * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
        out[d] = y.mean() + float(((X.loc[d] - mu) / sd).to_numpy() @ b)
    return out
