"""D-1_12 live update 16.12.2026: ensemble point B6 and the EXAA-spread fallback of the NN."""
import numpy as np
import pandas as pd
import pytest

from pipeline.features import exaa as fx
from pipeline.nn.live import without_spread
from pipeline.nn.model import Config
from pipeline.operational import live_cutoff as lc


def _idx(day: str, n: int = 96) -> pd.MultiIndex:
    return pd.MultiIndex.from_product([[pd.Timestamp(day)], range(1, n + 1)], names=["delivery_date", "mtu"])


@pytest.fixture
def exaa_table(monkeypatch):
    days = pd.date_range("2026-12-13", "2026-12-15", freq="D")
    m = pd.DataFrame(np.tile(np.arange(96, dtype=float), (3, 1)) + 100, index=days, columns=range(96))
    monkeypatch.setattr(fx, "exaa_canonical", lambda: m)
    return m


def test_b6_fresh_day_is_mean_of_three(exaa_table):
    idx = _idx("2026-12-15")  # Tuesday: auction on Monday, age 1
    q = pd.Series(10.0, index=idx)
    lear = pd.Series(40.0, index=idx)
    b6, info = lc.ensemble_point_b6(q, lear, pd.Timestamp("2026-12-15"))
    assert info["exaa_age"] == 1
    expected = (10.0 + 40.0 + exaa_table.loc["2026-12-15"].to_numpy()) / 3
    np.testing.assert_allclose(b6.to_numpy(), expected)


def test_b6_stale_day_drops_exaa(exaa_table):
    idx = _idx("2026-12-14")  # Monday: auction on Friday, age 3
    b6, info = lc.ensemble_point_b6(pd.Series(10.0, index=idx), pd.Series(40.0, index=idx), pd.Timestamp("2026-12-14"))
    assert info["exaa_age"] == 3
    np.testing.assert_allclose(b6.to_numpy(), 25.0)


def test_b6_missing_exaa_raises(exaa_table):
    exaa_table.loc["2026-12-15", 5] = np.nan
    idx = _idx("2026-12-15")
    with pytest.raises(ValueError):
        lc.ensemble_point_b6(pd.Series(1.0, index=idx), pd.Series(1.0, index=idx), pd.Timestamp("2026-12-15"))


def test_b6_missing_lear_raises(exaa_table):
    idx = _idx("2026-12-15")
    lear = pd.Series(1.0, index=idx).iloc[:-1]
    with pytest.raises(ValueError):
        lc.ensemble_point_b6(pd.Series(1.0, index=idx), lear, pd.Timestamp("2026-12-15"))


def test_without_spread_falls_back_only_when_missing():
    idx = _idx("2026-12-15", 4)
    cfg = Config(exaa_spread=True, exaa_age=True)
    ok = pd.DataFrame({"exspread1": 1.0, "exspread1_daymean": 1.0}, index=idx)
    assert without_spread(cfg, ok, pd.Timestamp("2026-12-15")).exaa_spread
    bad = ok.copy()
    bad.iloc[0, 0] = np.nan
    out = without_spread(cfg, bad, pd.Timestamp("2026-12-15"))
    assert not out.exaa_spread and out.exaa_age
    assert without_spread(Config(), bad, pd.Timestamp("2026-12-15")) == Config()
