"""Day-level networks (Config.arch "day" / "bilstm"): shapes, row order, complete days, slot MLP unchanged."""

import numpy as np
import pandas as pd
import pytest

torch = pytest.importorskip("torch")
from pipeline.nn.model import Config, DayModel, QuantileMLP, make_model  # noqa: E402


def _data(n_days=60, seed=0):
    rng = np.random.default_rng(seed)
    days = pd.date_range("2026-01-01", periods=n_days)
    idx = pd.MultiIndex.from_product([days, range(1, 97)], names=["delivery_date", "mtu"])
    n = len(idx)
    mtu = np.tile(np.arange(96), n_days)
    X = pd.DataFrame({"ws_c5_00": rng.gamma(2, 3, n), "price_lag2": rng.normal(100, 30, n),
                      "mtu_sin": np.sin(2 * np.pi * mtu / 96), "mtu_cos": np.cos(2 * np.pi * mtu / 96)}, index=idx)
    X["level"] = X.groupby(level=0)["price_lag2"].transform("mean")
    y = 100 + 20 * np.sin(2 * np.pi * mtu / 96) - 3 * X.ws_c5_00.to_numpy() + rng.normal(0, 5, n)
    return X, y, idx.get_level_values(0)


@pytest.mark.parametrize("arch", ["day", "bilstm"])
@pytest.mark.parametrize("loss", ["mse", "pinball"])
def test_shapes_sorted_finite(arch, loss):
    X, y, days = _data()
    m = make_model(0, Config(arch=arch, loss=loss, target="level", bias_shift=True, holdout_days=10,
                             conformal=loss == "pinball"))
    assert isinstance(m, DayModel)
    q = m.fit(X, y, days).predict_quantiles(X.iloc[-96:])
    assert q.shape == (96, 1 if loss == "mse" else 5)
    assert np.isfinite(q).all() and (np.diff(q, axis=1) >= 0).all()


@pytest.mark.parametrize("arch", ["day", "bilstm"])
def test_row_order_does_not_matter(arch):
    """Shuffled input rows give the same model and predictions mapped back to the caller's order."""
    X, y, days = _data(40)
    cfg = Config(arch=arch, loss="mse", holdout="none", epochs=3)
    a = make_model(0, cfg).fit(X, y, days)
    p = np.random.default_rng(1).permutation(len(X))
    b = make_model(0, cfg).fit(X.iloc[p], y[p], days[p])
    t = X.iloc[-96:]
    s = np.random.default_rng(2).permutation(96)
    np.testing.assert_allclose(a.predict_quantiles(t)[s], b.predict_quantiles(t.iloc[s]), rtol=1e-5, atol=1e-4)


def test_incomplete_day_rejected():
    X, y, days = _data(20)
    with pytest.raises(ValueError, match="96 rows per day"):
        make_model(0, Config(arch="day", loss="mse", holdout="none", epochs=1)).fit(X.iloc[1:], y[1:], days[1:])


def test_slot_mlp_default_unchanged():
    assert type(make_model(0, Config())) is QuantileMLP
    assert "arch" not in Config().as_dict()  # prefit bundles compare cfg.as_dict(): existing configs unchanged
    assert Config(arch="bilstm").as_dict()["arch"] == "bilstm"
