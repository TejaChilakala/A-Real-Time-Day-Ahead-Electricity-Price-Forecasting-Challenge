"""Prefit (train at night, predict at the cut-off) must give exactly the forecasts of the cut-off run.

Slow (~2 min): one LEAR window and both NN models for one past day. Not part of the VM health check.
"""
import numpy as np
import pandas as pd
import pytest

from pipeline.features import build as fb
from pipeline.lear import cutoff_backtest as cb
from pipeline.operational import prefit

# (cut-off, target day, lead); D-2 includes the EXAA lag (pipeline.features.exaa)
CASES = {"D-3": (pd.Timestamp("2026-12-04"), 3), "D-2": (pd.Timestamp("2026-12-03"), 2)}


@pytest.fixture(scope="module", params=sorted(CASES))
def case(request):
    try:
        frame = fb.load_cache(request.param, check_inputs=False)
    except FileNotFoundError:
        pytest.skip(f"feature cache {request.param} missing")
    if pd.Timestamp(CASES[request.param][0]) not in set(frame.index.get_level_values(0)):
        pytest.skip(f"feature cache {request.param} does not reach the test day")
    return request.param, frame, *CASES[request.param]


def test_lear_prefit_equals_cutoff_run(case):
    cutoff, frame, DAY, LEAD = case
    X, Y = cb.daily_matrix(cutoff, frame=frame)
    if DAY.tz_localize(cb.TZ) not in X.index:
        pytest.skip(f"{cutoff}: no complete row (prices) for {DAY.date()} on this machine")
    day = DAY.tz_localize(cb.TZ)
    ref = cb._run_chunk((X, Y, [day], 56, LEAD))[0]
    # night: the target row is not available yet
    b = prefit.fit_lear(X.drop(index=day), Y.drop(index=day), day, 56, LEAD)
    got = prefit.predict_lear(b, X.loc[[day]])
    np.testing.assert_allclose(got["y_pred"].to_numpy(), ref["y_pred"].to_numpy(), rtol=1e-12, atol=1e-9)
    assert b["fingerprint"] == prefit.fingerprint(*prefit.lear_train_rows(X, Y, day, 56, LEAD))


@pytest.mark.parametrize("kind", ["point", "quantile"])
def test_nn_prefit_equals_cutoff_run(case, kind):
    cutoff, frame, DAY, LEAD = case
    from pipeline.nn import live as nn_live
    from pipeline.nn.backtest import SEEDS, forecast_day
    from pipeline.nn.features import apply_config, compact_frame
    cfg, _ = nn_live.tuned_config(cutoff, kind)
    f, cols = apply_config(compact_frame(cutoff, frame=frame), cfg)
    ref, _, _ = forecast_day((f, cols, DAY, LEAD, SEEDS, cfg))
    night = f[pd.DatetimeIndex(f.index.get_level_values(0)) != DAY]
    b = prefit.fit_nn(night, cols, cfg, DAY, LEAD, SEEDS)
    got, _ = prefit.predict_nn(b, f, DAY)
    qc = [c for c in ref.columns if c != "y_true"]
    np.testing.assert_allclose(got[qc].to_numpy(), ref[qc].to_numpy(), rtol=1e-6, atol=1e-6)
