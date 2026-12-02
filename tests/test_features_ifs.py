"""Tests for the D-3/D-2 feature construction (pipeline/features)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pipeline.features import build as fb
from pipeline.features.solar import disaggregate_block_means, slot_mean_toa, toa_irradiance

HAS_DATA = fb.ifs_run_dir(pd.Timestamp("2026-06-18")).exists()
needs_data = pytest.mark.skipif(not HAS_DATA, reason="training data not available")


# ----------------------------------------------------------------------------- solar geometry
def test_toa_zero_at_night_and_peak_near_solar_noon():
    day = pd.date_range("2026-06-21 00:00", periods=24 * 60, freq="1min", tz="UTC")
    toa = toa_irradiance(day, 49.0, 12.1)
    assert toa[0] == 0.0  # 02:00 local
    peak = day[int(np.argmax(toa))]
    # solar noon at 12.1 deg E is about 11:12 UTC in June (equation of time ~ -2 min)
    assert abs((peak - pd.Timestamp("2026-06-21 11:12", tz="UTC")).total_seconds()) < 15 * 60
    assert 1100 < toa.max() < 1250


def test_disaggregation_preserves_block_means_and_night_zero():
    ends = pd.date_range("2026-06-21 03:00", periods=8, freq="3h", tz="UTC")
    means = np.array([0.0, 150.0, 600.0, 820.0, 650.0, 260.0, 15.0, 0.0])
    slots = pd.date_range("2026-06-21 00:00", periods=96, freq="15min", tz="UTC")
    out = disaggregate_block_means(ends, means, slots, 49.0, 12.1)
    got = out.reshape(8, 12).mean(axis=1)
    np.testing.assert_allclose(got, means, rtol=1e-6, atol=1e-6)
    toa = slot_mean_toa(slots, 49.0, 12.1)
    assert np.all(out[toa == 0] == 0)
    assert np.all(out >= 0)


def test_linear_interpolation_hits_knots():
    idx = pd.date_range("2026-01-01 00:00", periods=3, freq="3h", tz="UTC")
    s = pd.Series([1.0, 4.0, 7.0], index=idx)
    slots = pd.DatetimeIndex([idx[0] - pd.Timedelta("7.5min"), idx[1] - pd.Timedelta("7.5min")])
    np.testing.assert_allclose(fb._interp_instant(s, slots), [1.0, 4.0])
    far = pd.DatetimeIndex([idx[-1] + pd.Timedelta("1h")])
    assert np.isnan(fb._interp_instant(s, far)[0])
    np.testing.assert_allclose(fb._interp_instant(s, far, max_extrapolate_h=2.0), [7.0])


# ----------------------------------------------------------------------------- real data
@needs_data
def test_radiation_matches_ifs_block_means_on_real_run():
    run = pd.Timestamp("2026-06-18")
    day = pd.Timestamp("2026-06-21")
    slots = fb.physical_slots(day)
    w = fb.weather_slots(run, slots)
    acc = fb.ifs_regional(run)["acc_c5_03"]
    blocks = (acc.diff() / 10800.0).dropna()
    for end, mean in blocks.items():
        m = (slots >= end - pd.Timedelta(hours=3)) & (slots < end)
        if m.sum() == 12:  # full 3-h block inside the delivery day
            assert w.loc[m, "rad_c5_03"].mean() == pytest.approx(max(mean, 0.0), rel=1e-6, abs=1e-6)


@needs_data
@pytest.mark.parametrize("day", ["2026-03-29", "2026-10-25"])
def test_dst_days_have_96_canonical_mtus_without_gaps(day):
    f = fb.build_features("D-3", day, day)
    assert len(f) == 96
    assert f[fb.WEATHER_COLUMNS].notna().all().all()
    assert f["price"].notna().all()


@needs_data
def test_no_leakage_and_cutoff_consistency():
    start, end = "2026-08-03", "2026-08-09"
    d3 = fb.build_features("D-3", start, end)
    d2 = fb.build_features("D-2", start, end)
    prices = fb.sdac_canonical()
    for f, co in ((d3, fb.CUTOFFS["D-3"]), (d2, fb.CUTOFFS["D-2"])):
        days = pd.DatetimeIndex(f.index.get_level_values("delivery_date"))
        # weather from the run of the cut-off day only
        assert (pd.DatetimeIndex(f.run_date) == days - pd.Timedelta(days=co.lead_days)).all()
        # price lags: delivery day of the lag is not after the cut-off day, values match the source
        assert min(co.price_lags) >= co.lead_days
        mtu = f.index.get_level_values("mtu").to_numpy() - 1
        for k in co.price_lags:
            src = prices.reindex(days - pd.Timedelta(days=k)).to_numpy()[np.arange(len(f)), mtu]
            np.testing.assert_allclose(f[f"price_lag{k}"].to_numpy(), src)
    # identical information except weather run and the extra lag
    same = ["price_lag3", "price_lag7", "load_week_min", "load_week_max", "dow", "holiday", "mtu_sin", "mtu_cos", "price"]
    pd.testing.assert_frame_equal(d3[same], d2[same])
    assert not np.allclose(d3["ws_N1"], d2["ws_N1"])
    assert "price_lag2" in d2 and "price_lag2" not in d3
