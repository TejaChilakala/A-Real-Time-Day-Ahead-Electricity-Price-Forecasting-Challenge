"""EXAA price lag for D-2 (pipeline.features.exaa): alignment, no leakage, D-3 untouched."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("holidays")
from pipeline.features import build as fb  # noqa: E402
from pipeline.features import exaa as fx  # noqa: E402

DAYS = pd.to_datetime(["2026-03-29", "2026-07-01", "2026-10-25", "2026-11-15"])  # incl. both DST days


def _frame(days=DAYS) -> pd.DataFrame:
    idx = pd.MultiIndex.from_product([days, range(1, 97)], names=["delivery_date", "mtu"])
    return pd.DataFrame({"x": 1.0, "price": np.nan}, index=idx)


def test_exaa_lags_are_published_before_the_cutoff():
    # EXAA of delivery day D-k is auctioned at 10:15 on D-k-1; the cut-off is 12:00 on D-lead.
    for cutoff, lags in fx.EXAA_LAGS.items():
        lead = fb.CUTOFFS[cutoff].lead_days
        assert all(k + 1 >= lead for k in lags), (cutoff, lags)


def test_d3_has_no_exaa_and_frame_is_unchanged():
    f = _frame()
    assert fx.exaa_lags("D-3") == ()
    assert fx.add_exaa(f, "D-3") is f


def test_exaa_lag1_equals_raw_exaa_of_previous_day():
    out = fx.add_exaa(_frame(), "D-2")
    assert list(out.columns) == ["x", "exaa_lag1", "price"]
    raw = pd.read_csv(fx.EXAA_CSV)
    raw["t"] = pd.to_datetime(raw.timestamp_utc, utc=True).dt.tz_convert(fb.TZ)
    raw = raw[raw.resolution_min == 15].set_index("t").price_eur_mwh
    d = pd.Timestamp("2026-11-15")
    for mtu in (1, 37, 96):
        t = (d - pd.Timedelta(days=1)).tz_localize(fb.TZ) + pd.Timedelta(minutes=15 * (mtu - 1))
        assert out.loc[(d, mtu), "exaa_lag1"] == pytest.approx(raw.loc[t])
    assert out["exaa_lag1"].notna().all()  # incl. the lags of the DST days (canonical 96 MTUs)


def test_exaa_lag1_missing_day_is_nan():
    out = fx.add_exaa(_frame(pd.to_datetime(["2030-01-02"])), "D-2")
    assert out["exaa_lag1"].isna().all()


def test_lear_and_nn_treat_exaa_like_a_price_lag():
    from pipeline.lear import cutoff_backtest as cb
    from pipeline.nn.features import is_price

    assert cb._rename("exaa_lag1") == "exaa_d1"  # scale_fold_point: price_d*/exaa_d* -> robust + asinh
    assert is_price("exaa_lag1") and is_price("exaa_lag1_daymean")


def test_live_level_exaa_falls_back_without_exaa_columns():
    from pipeline.nn.live import tuned_config, without_exaa

    cfg, _ = tuned_config("D-2", "quantile")
    with_exaa = fx.add_exaa(_frame(), "D-2")
    assert without_exaa(cfg, with_exaa) == cfg
    if cfg.level == "exaa":
        assert without_exaa(cfg, _frame()).level == "d"
