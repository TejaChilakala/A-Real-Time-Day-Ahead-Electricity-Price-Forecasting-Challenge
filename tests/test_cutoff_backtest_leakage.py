"""The D-3/D-2 backtest must train and calibrate only on prices published before the cut-off."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")
from pipeline.lear import cutoff_backtest as cb  # noqa: E402

TZ = cb.TZ


def _frames(n_days=120):
    idx = pd.date_range("2026-01-01", periods=n_days, freq="D", tz=TZ)
    X = pd.DataFrame(np.ones((n_days, 2)), index=idx, columns=["a", "b"])
    Y = pd.DataFrame(np.ones((n_days, 96)), index=idx, columns=range(96))
    return X, Y


@pytest.mark.parametrize("lead", [3, 2, 1])
def test_lear_training_window_ends_at_cutoff_day(monkeypatch, lead):
    X, Y = _frames()
    seen = {}

    def fake(Xd, Yd, days, train_days, **kw):
        day = days[0]
        start = day - pd.DateOffset(days=train_days)
        used = Xd.index[(Xd.index >= start) & (Xd.index < day)]
        seen["used"] = used
        empty = pd.DataFrame(columns=["forecast_day", "mtu", "n_nonzero", "alpha", "nonzero_cols", "nonzero_vals"])
        return pd.DataFrame(), pd.DataFrame(), empty

    monkeypatch.setattr(cb, "rolling_point_forecast", fake)
    day = X.index[100]
    cb._run_chunk((X, Y, [day], 56, lead))
    used = seen["used"]
    assert len(used) == 56
    assert used.max() == day - pd.DateOffset(days=lead)


def test_sqra_calibration_uses_only_published_days():
    days = pd.date_range("2026-01-01", periods=80, freq="D")
    idx = pd.MultiIndex.from_product([days, range(1, 97)], names=["delivery_date", "mtu"])
    rng = np.random.default_rng(1)
    y = 100 + 10 * rng.standard_normal(len(idx))
    m = [pd.DataFrame({"y_pred": y + rng.standard_normal(len(idx)), "y_true": y}, index=idx) for _ in range(3)]
    target = days[-1]
    # Corrupt the two unpublished days before the target: result must not change.
    m2 = [f.copy() for f in m]
    for f in m2:
        f.loc[[days[-2], days[-3]], "y_true"] = 1e6
    a = cb.run_sqra(m, pd.DatetimeIndex([target]).tz_localize(TZ), lead=3)
    b = cb.run_sqra(m2, pd.DatetimeIndex([target]).tz_localize(TZ), lead=3)
    cols = [c for c in a.columns if c.startswith("q")]
    np.testing.assert_allclose(a[cols].to_numpy(), b[cols].to_numpy())


def test_clip_uses_training_range_only():
    import numpy as np
    import pandas as pd
    from pipeline.lear import cutoff_backtest as cb

    days = pd.date_range("2026-01-01", periods=20, freq="D", tz=cb.TZ)
    Y = pd.DataFrame(np.arange(20)[:, None] * np.ones((1, 4)), index=days)
    lo, hi = cb.train_range(Y, days[-1], window=5, lead=3)
    assert (lo, hi) == (12.0, 16.0)  # days 12..16, never the unknown days 17..19
    fc = pd.DataFrame({"y_pred": [1e15, 14.0, -5.0]})
    c, n = cb.clip_forecast(fc, lo, hi)
    assert n == 2 and list(c.y_pred) == [16.0, 14.0, 12.0]


def test_estimator_per_window(monkeypatch):
    """All windows use LassoLarsCV (decision 03.12.2026, deviation from Eiser's LassoCV for 364 days)."""
    import pandas as pd
    from pipeline.lear import cutoff_backtest as cb

    seen = {}

    def fake(Xd, Yd, days, train_days, lars_start_date, **kw):
        seen[train_days] = days[0] >= lars_start_date  # True = LARS
        empty = pd.DataFrame(columns=["forecast_day", "mtu", "n_nonzero", "alpha", "nonzero_cols", "nonzero_vals"])
        return pd.DataFrame(), pd.DataFrame(), empty

    monkeypatch.setattr(cb, "rolling_point_forecast", fake)
    days = pd.date_range("2026-01-01", periods=30, freq="D", tz=cb.TZ)
    X = pd.DataFrame(0.0, index=days, columns=["a"])
    Y = pd.DataFrame(0.0, index=days, columns=range(96))
    for w in cb.MEMBERS:
        try:
            cb._run_chunk((X, Y, [days[-1]], w, 3))
        except ValueError:
            pass  # empty concat after the fake call
    assert seen == {56 + 2: True, 112 + 2: True, 364 + 2: True}


def test_lear_wind_is_hourly_mean():
    import numpy as np
    from pipeline.features import build as fb
    from pipeline.lear import cutoff_backtest as cb

    f = fb.load_cache("D-3", check_inputs=False)  # structural test: freshness is not the point (live data grow daily)
    X, _ = cb.daily_matrix("D-3", frame=f)
    d = X.index[50]
    s = f.loc[d.tz_localize(None), "ws_c5_00"].to_numpy()
    assert np.allclose(s.reshape(24, 4).mean(1), X.loc[d, [f"wind_speed_c5_00_h{h:02d}" for h in range(24)]])
    assert not any(c.startswith(("t2m", "ens_")) for c in X.columns)
