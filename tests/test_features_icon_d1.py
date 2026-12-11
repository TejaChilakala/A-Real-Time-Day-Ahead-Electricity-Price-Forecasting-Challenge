"""D-1 feature tables from the LSDF ICON-D2 extraction (pipeline/features/icon_d1.py, decisions 06.12.2026)."""

import numpy as np
import pandas as pd
import pytest

from pipeline.features import build as fb
from pipeline.features import icon_d1 as I


def test_cutoffs_registered_with_lead_one():
    for c in ("D-1_07", "D-1_08", "D-1_09"):
        assert fb.CUTOFFS[c].lead_days == 1 and fb.CUTOFFS[c].price_lags == (1, 2, 7)
    assert {c for c in I.WEEK_LOAD if len(c) == 6} == {"D-1_08", "D-1_09", *I.LATE}  # E2: 07 without, 08 on with
    for b in ("D-1_07", "D-1_08", "D-1_09"):            # wind variants (07.12.2026) copy everything but wind/runs
        for s, w in (("a", "10m"), ("w", "120m"), ("p", "pc")):
            v = I.D1[b + s]
            assert (v.wind, v.train_hours, v.week_load, v.clock) == (w, ("06", "03", "09"), I.D1[b].week_load,
                                                                     I.D1[b].clock)
    assert fb.CUTOFFS["D-3"].lead_days == 3              # D-3/D-2 untouched


def test_live_run_hour_by_cutoff_and_season():
    winter, summer = pd.Timestamp("2026-11-10"), pd.Timestamp("2026-07-10")
    assert I.live_hour("D-1_07", winter) == I.live_hour("D-1_07", summer) == "03"
    assert I.live_hour("D-1_09", winter) == "06" and I.live_hour("D-1_09", summer) == "03"
    assert I.live_hour("D-1_09", pd.Timestamp("2026-10-24")) == "03"   # last day of summer time at 09:00
    assert I.live_hour("D-1_09", pd.Timestamp("2026-10-25")) == "06"


def _avg_since_start(flux: np.ndarray, step_s: float) -> np.ndarray:
    """DWD convention: mean flux since run start at the end of each step."""
    energy = np.concatenate([[0.0], np.cumsum(flux * step_s)])
    tau = np.arange(len(energy)) * step_s
    out = np.zeros(len(energy))
    out[1:] = energy[1:] / tau[1:]
    return out


def test_irradiance_deaccumulation_quarter_hours():
    start = pd.Timestamp("2026-11-10 06:00", tz="UTC")
    times = start + pd.to_timedelta(np.arange(0, 41 * 4 + 1) * 15, unit="min")
    flux = np.abs(np.sin(np.arange(len(times) - 1) / 7.0)) * 300          # known 15-min means
    avg = _avg_since_start(flux, 900.0)
    rows = pd.DataFrame({"aswdir_s__c5_00": avg * 0.6, "aswdifd_s__c5_00": avg * 0.4}, index=times)
    slots = pd.date_range("2026-11-10 23:00", periods=96, freq="15min", tz="UTC")
    got = I._irradiance(rows, start, "c5_00", slots)
    k = ((slots - start) / pd.Timedelta(minutes=15)).astype(int)
    np.testing.assert_allclose(got, flux[k], atol=1e-6)


def test_irradiance_hourly_fallback_preserves_hourly_means():
    start = pd.Timestamp("2026-06-10 06:00", tz="UTC")
    times = start + pd.to_timedelta(np.arange(0, 42) * 60, unit="min")
    from pipeline.features.solar import slot_mean_toa
    lat, lon = fb.region_centroids()["c5_00"]
    hours = start + pd.to_timedelta(np.arange(41), unit="h")                       # hourly blocks [t, t+1h)
    toa = np.array([slot_mean_toa(pd.date_range(h, periods=4, freq="15min"), lat, lon).mean() for h in hours])
    flux = toa * np.linspace(0.3, 0.7, 41)                                         # varying clear-sky index
    avg = _avg_since_start(flux, 3600.0)
    rows = pd.DataFrame({"aswdir_s__c5_00": avg, "aswdifd_s__c5_00": 0 * avg}, index=times)
    slots = pd.date_range("2026-06-10 22:00", periods=96, freq="15min", tz="UTC")
    got = I._irradiance(rows, start, "c5_00", slots)
    assert np.isfinite(got).all() and (got >= 0).all()
    # each hour of the day keeps the DWD hourly mean (block-mean preserving disaggregation)
    k = ((slots[::4] - start) / pd.Timedelta(hours=1)).astype(int)
    np.testing.assert_allclose(got.reshape(-1, 4).mean(axis=1), np.clip(flux[k], 0, None), atol=1e-6)


@pytest.mark.skipif(not (fb.OUT_DIR / "features_D-1_08.parquet").exists(), reason="D-1 feature cache not built")
def test_train_and_live_tables_differ_only_in_weather():
    t = I.load_cache("D-1_08", check_inputs=False)
    lv = I.load_cache("D-1_08", check_inputs=False, live=True)
    common = t.index.intersection(lv.index)
    same = [c for c in t.columns if c not in I.WEATHER + ["weather_run"]]
    pd.testing.assert_frame_equal(t.loc[common, same], lv.loc[common, same])
    assert (t.loc[common, "weather_run"].str[-2:] == "06").mean() > 0.95   # E1: 06 UTC history
    assert set(lv["weather_run"].str[-2:]) == {"03"}                       # 08:00 cut-off: 03 UTC run
    assert not t.loc[common, "ws_c5_00"].equals(lv.loc[common, "ws_c5_00"])


def test_power_curve():
    from pipeline.features import wind120 as W
    import numpy as np
    cf = W.capacity_factor(np.array([0.0, 2.9, 3.0, 7.5, 12.0, 20.0, 25.0, np.nan]))
    assert cf[:3].tolist() == [0.0, 0.0, 0.0] and cf[4] == cf[5] == 1.0 and cf[6] == 0.0 and np.isnan(cf[7])
    assert abs(cf[3] - (7.5 ** 3 - 27) / (1728 - 27)) < 1e-12


def test_late_cutoffs_add_one_information_each():
    """D-1_10/11/12: MaxBex, then the day-ahead load (order swapped 09.12.2026), then EXAA of D; same weather runs
    as 09 in winter. D-1_10L (reference) = the D-1_10 of 08.12.: 09 plus the load."""
    for c, flags in (("D-1_10", (False, True, False)), ("D-1_11", (True, True, False)),
                     ("D-1_12", (True, True, True)), ("D-1_10L", (True, False, False))):
        v = I.D1[c]
        assert (v.day_load, v.maxbex, v.exaa_d, v.week_load, v.wind) == (*flags, True, "10m")
        assert fb.CUTOFFS[c].lead_days == 1 and fb.CUTOFFS[c].price_lags == (1, 2, 7)
    winter, summer = pd.Timestamp("2026-11-10"), pd.Timestamp("2026-07-10")
    assert I.live_hour("D-1_10", winter) == I.live_hour("D-1_11", winter) == I.live_hour("D-1_12", winter) == "06"
    assert I.live_hour("D-1_10", summer) == "03"   # 06 UTC complete only at ~10:05 CEST
    assert I.live_hour("D-1_11", summer) == I.live_hour("D-1_12", summer) == "06"
    assert not any(c.startswith("D-1_1") and len(c) > 6 and c != "D-1_10L" for c in I.D1)  # no late wind variants


def test_late_feature_columns_nested():
    """Each later table = previous table + the new columns; shared columns identical on common rows.

    The live caches on the VM are rebuilt by each run at its own time, and ENTSO-E revises the newest load forecasts
    in between (10.12.2026: neighbour load for 11.12. -321 MW between the 10:30 and the 11:00 run). Only delivery
    days at least two days older than the newest day in all four tables are compared, so a revision is no failure."""
    if not all((fb.OUT_DIR / f"features_{c}_live.parquet").exists() for c in ("D-1_09", *I.LATE)):
        pytest.skip("feature caches of D-1_09..12 not built on this machine (e.g. the VM health check)")
    t = {c: I.load_cache(c, check_inputs=False, live=True) for c in ("D-1_09", "D-1_10", "D-1_11", "D-1_12")}
    new = {"D-1_10": {"maxbex_imp", "maxbex_exp", "netpos_min", "netpos_max"},
           "D-1_11": {"load_de", "load_nb"}, "D-1_12": {"exaa_lag0"}}
    winter = pd.Timestamp("2026-11-01")
    newest = min(pd.DatetimeIndex(x.index.get_level_values(0)).max() for x in t.values())
    settled = newest - pd.Timedelta(days=2)
    for prev, cur in (("D-1_09", "D-1_10"), ("D-1_10", "D-1_11"), ("D-1_11", "D-1_12")):
        a, b = t[prev], t[cur]
        assert set(b.columns) - set(a.columns) == new[cur] and not set(a.columns) - set(b.columns)
        common = a.index.intersection(b.index)
        days = pd.DatetimeIndex(common.get_level_values(0))
        common = common[(days >= winter) & (days <= settled)]
        same = [c for c in a.columns if c != "cutoff"]
        pd.testing.assert_frame_equal(a.loc[common, same], b.loc[common, same])


def test_load_and_maxbex_values_match_raw():
    """Spot check 15.11.2026: load_de equals the ENTSO-E CSV, MaxBex is the hourly value on all 4 quarter-hours."""
    if not all((fb.OUT_DIR / f"features_{c}_live.parquet").exists() for c in ("D-1_09", *I.LATE)):
        pytest.skip("feature caches of D-1_09..12 not built on this machine (e.g. the VM health check)")
    f = I.load_cache("D-1_12", check_inputs=False, live=True)
    day = f.xs(pd.Timestamp("2026-11-15"), level="delivery_date")
    raw = pd.read_csv(fb.DATA / "entsoe" / "load_day_DE_LU.csv")
    raw = raw[raw.delivery_day == "2026-11-15"].load_mw.to_numpy()
    np.testing.assert_allclose(day["load_de"].to_numpy(), raw)
    mb = day["maxbex_imp"].to_numpy().reshape(24, 4)
    assert (mb == mb[:, :1]).all() and np.isfinite(mb).all()
    assert (day["netpos_min"] < 0).all() and (day["netpos_max"] > 0).all()
    ex = pd.read_csv(fb.DATA / "entsoe" / "day_ahead_prices_DE_LU_exaa.csv")
    ex = ex[(ex.resolution_min == 15) & ex.timestamp_berlin.str.startswith("2026-11-15")].price_eur_mwh.to_numpy()
    np.testing.assert_allclose(day["exaa_lag0"].to_numpy(), ex)
