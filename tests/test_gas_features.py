"""Gas (variable 18): leak-free gas day mapping and optional NN inputs."""

import numpy as np
import pandas as pd
import pytest

from pipeline.features import build as fb
from pipeline.nn.features import feature_columns
from pipeline.nn.model import Config


@pytest.mark.parametrize("lead", [1, 2, 3])
def test_gas_day_is_before_cutoff_day(lead):
    s = fb.gas_series(log=lambda *_: None)
    days = pd.date_range("2025-11-01", "2026-11-30")
    g = fb.gas_features(days, lead, log=lambda *_: None)
    gas_day = days - pd.Timedelta(days=lead + fb.GAS_LAG)
    assert (gas_day < days - pd.Timedelta(days=lead)).all()  # gas day ends 06:00 on the run date
    np.testing.assert_allclose(g["gas"].to_numpy(), s.reindex(gas_day).to_numpy())
    np.testing.assert_allclose(g["gas_chg7"].to_numpy(),
                               (s.reindex(gas_day).to_numpy() - s.reindex(gas_day - pd.Timedelta(days=7)).to_numpy()))


def test_gas_inputs_only_on_request():
    f = pd.DataFrame(columns=["ws_c5_00", "gas", "gas_chg7", "gas_rel28", "trend_dm4", "level", "price"])
    assert "gas" not in feature_columns(f, Config())
    assert feature_columns(f, Config(gas="level"))[-1:] == ["gas"]
    assert feature_columns(f, Config(gas="level+chg"))[-2:] == ["gas", "gas_chg7"]
    assert feature_columns(f, Config(gas="rel"))[-1:] == ["gas_rel28"]
