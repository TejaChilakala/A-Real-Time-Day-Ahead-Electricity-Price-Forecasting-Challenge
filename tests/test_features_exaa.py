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


# --- EXAA age and previous-day spread (D-1_12 optimisation, 15.12.2026) ---

def test_auction_age_follows_the_exaa_trading_calendar():
    days = pd.date_range("2026-12-07", "2027-01-11")
    age = dict(zip(days.strftime("%m-%d"), fx.auction_age(days)))
    assert age["12-08"] == age["12-09"] == age["12-12"] == 1  # 08.12. is a trading day at EXAA
    assert age["12-13"] == 2 and age["12-14"] == 3  # Sunday, Monday from the Friday auction
    assert [age[f"12-{d}"] for d in (24, 25, 26, 27, 28, 29)] == [1, 2, 3, 4, 5, 1]  # no auction on 24. and 25.12.
    assert [age[f"01-0{d}"] for d in range(1, 8)] == [2, 3, 4, 5, 1, 1, 1]  # none on 31.12./01.01., auction on 06.01.
    with pytest.raises(ValueError):
        fx.auction_age([pd.Timestamp("2030-01-01")])
    assert fx.auction_age([]).shape == (0,)


def test_exaa_previous_day_matches_canonical_table():
    m = fx.exaa_canonical()
    d = m.index[10:12]
    days = pd.DatetimeIndex([d[1], d[1]])
    got = fx.exaa_previous_day(days, np.array([0, 50]))
    assert np.allclose(got, m.loc[d[0]].to_numpy()[[0, 50]], equal_nan=True)
    assert np.isnan(fx.exaa_previous_day(pd.DatetimeIndex(["1990-01-02"]), np.array([0])))[0]


def test_new_nn_options_are_off_by_default_and_omitted_in_as_dict():
    from pipeline.nn.model import Config

    d = Config().as_dict()
    assert "exaa_age" not in d and "exaa_spread" not in d  # stored prefit configs keep matching
    assert Config(exaa_age=True).as_dict()["exaa_age"] is True
