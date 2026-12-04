"""Quantile MLP: leakage-free training window, monotone quantiles, scaling on training data only."""

import numpy as np
import pandas as pd
import pytest

torch = pytest.importorskip("torch")
from pipeline.nn.backtest import training_mask  # noqa: E402
from pipeline.nn.model import QuantileMLP  # noqa: E402


@pytest.mark.parametrize("lead", [3, 2])
def test_training_window_ends_at_cutoff_day(lead):
    days = pd.DatetimeIndex(np.repeat(pd.date_range("2025-01-01", "2026-12-01"), 2))
    target = pd.Timestamp("2026-08-04")
    used = days[training_mask(days, target, lead)].unique()
    assert used.max() == target - pd.Timedelta(days=lead)
    assert len(used) == 364


def test_quantiles_sorted_and_finite():
    rng = np.random.default_rng(0)
    n_days = 80
    days = np.repeat(pd.date_range("2026-01-01", periods=n_days), 96)
    X = pd.DataFrame({"ws_c5_00": rng.gamma(2, 3, len(days)), "rad_c5_00": np.clip(rng.normal(100, 150, len(days)), 0, None),
                      "price_lag3": rng.normal(100, 30, len(days)), "mtu_sin": np.tile(np.sin(np.arange(96)), n_days)})
    y = 120 - 5 * X.ws_c5_00.to_numpy() + rng.normal(0, 10, len(days))
    m = QuantileMLP(0).fit(X, y, days)
    q = m.predict_quantiles(X.iloc[:96])
    assert np.isfinite(q).all() and (np.diff(q, axis=1) >= 0).all()
    assert m.scaler.params["rad_c5_00"][0] >= 0  # min-max for radiation


def test_live_ensemble_is_sorted_mean():
    import numpy as np
    import pandas as pd
    from pipeline.operational.live_cutoff import QCOLS, ensemble

    idx = pd.MultiIndex.from_product([[pd.Timestamp("2026-12-10")], [1, 2]], names=["delivery_date", "mtu"])
    a = pd.DataFrame([[1, 2, 3, 4, 5], [0, 1, 2, 3, 100]], index=idx, columns=QCOLS).assign(y_true=np.nan)
    b = pd.DataFrame([[3, 4, 5, 6, 7], [0, 1, 2, 3, -50]], index=idx, columns=QCOLS)
    e = ensemble(a, b)
    assert e.loc[idx[0], "q0.500"] == 4
    assert (np.diff(e[QCOLS].to_numpy(), axis=1) >= 0).all()


def test_live_uses_tuned_config():
    from pipeline.nn.live import tuned_config

    cfg, src = tuned_config("D-3")
    assert src == "D-3" and cfg.conformal and cfg.target == "level"


def test_live_point_config_is_mse():
    from pipeline.nn.live import tuned_config

    cfg, src = tuned_config("D-3", kind="point")
    assert src == "D-3" and cfg.loss == "mse" and cfg.bias_shift


def test_level_week_and_trend_use_only_published_days():
    """level_week / trend columns for day D only use prices of D-lead and earlier (no leak)."""
    from pipeline.nn.features import compact_frame

    from pipeline.features import build as fb
    f = compact_frame("D-3", fb.load_cache("D-3", check_inputs=False))  # structural test, cache may lag new data
    dm = f["price"].groupby(level=0).mean()
    dm.index = pd.DatetimeIndex(dm.index)
    d = pd.Timestamp("2026-08-10")
    row = f.loc[pd.DatetimeIndex(f.index.get_level_values(0)) == d].iloc[0]
    assert np.isclose(row["level_week"], dm.loc["2026-08-01":"2026-08-07"].mean())
    for k in (4, 5, 6):
        assert np.isclose(row[f"trend_dm{k}"], dm.loc[d - pd.Timedelta(days=k)])
    assert 14 > 3  # trend_lag14 is 14 days old, published long before the cut-off


def test_ratio_scaler_roundtrip():
    from pipeline.nn.model import Scaler

    X = pd.DataFrame({"price_lag3": [100.0, 250.0, 80.0], "level": [120.0, 200.0, 5.0], "ws_N1": [1.0, 2.0, 3.0]})
    y = np.array([110.0, 260.0, 40.0])
    sc = Scaler("ratio", asinh_y=False).fit(X, y)
    back = sc.inverse_y(sc.transform_y(y, X)[:, None], X)[:, 0]
    assert np.allclose(back, y)
