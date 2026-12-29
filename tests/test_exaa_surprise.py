"""Forecast change since the EXAA auction (pipeline/features/exaa_surprise.py)."""

import numpy as np
import pandas as pd

from pipeline.features import exaa_surprise as es


def _w(days, wind):
    idx = pd.MultiIndex.from_product([days, range(1, 97)], names=["delivery_date", "mtu"])
    v = np.repeat(np.asarray(wind, float), 96)
    return pd.DataFrame({c: v for c in ("ws_c5_00", "ws_N1", "ws_N2", "ws_N3", "ws_O", "rad_c5_00")}, index=idx)


def _data(n=120):
    rng = np.random.default_rng(0)
    days = pd.date_range("2026-08-01", periods=n)
    old = rng.uniform(3, 12, n)
    return days, _w(days, old), _w(days, 0.6 * old + 0.5 + rng.normal(0, 0.3, n))


def test_surprise_sign_zero_on_fresh_days_and_no_look_ahead():
    days, old, new = _data()
    monday = pd.Timestamp("2026-11-09")
    new.loc[monday] = new.loc[monday].to_numpy() + 3.0  # far more wind than forecast at the auction
    s = es.surprise(new, {2: old, 3: old})
    assert s.at[monday, "sur_land"] > 5 and s.at[monday, "age"] == 3
    assert (s.loc[s.age == 1, es.COLUMNS] == 0).all().all()
    cut = pd.Timestamp("2026-11-09")
    short = es.surprise(new.loc[:cut], {2: old, 3: old})
    pd.testing.assert_frame_equal(short, s.loc[:cut])  # later days change nothing


def test_level_correction_learns_the_wind_effect_without_look_ahead():
    days, old, new = _data()
    s = es.surprise(new, {2: old, 3: old})
    exaa = pd.Series(100.0, index=days)
    sdac = exaa - 10 * s["sur_land"].fillna(0)
    c = es.level_correction(s, sdac, exaa)
    late = (s.age >= 2) & (s.index >= "2026-11-01")
    assert (c[s.age == 1] == 0).all()
    assert (sdac - exaa - c)[late].abs().mean() < 0.5 * (sdac - exaa)[late].abs().mean()
    changed = sdac.copy()
    changed[days[-1]] += 500
    pd.testing.assert_series_equal(es.level_correction(s, changed, exaa), c)  # the day's own price is not used
