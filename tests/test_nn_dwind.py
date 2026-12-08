"""Config.dwind (D-2 round 2): wind change vs the previous delivery day; default configs unchanged."""

import pandas as pd
import pytest

pytest.importorskip("torch")
pytest.importorskip("holidays")
from pipeline.features import build as fb  # noqa: E402
from pipeline.nn.features import apply_config, compact_frame  # noqa: E402
from pipeline.nn.live import tuned_config  # noqa: E402
from pipeline.nn.model import Config  # noqa: E402


@pytest.fixture(scope="module")
def frame():
    try:
        return compact_frame("D-2", frame=fb.load_cache("D-2", check_inputs=False))
    except FileNotFoundError:
        pytest.skip("no D-2 feature cache")


def test_dwind_is_daily_wind_change(frame):
    d = pd.Timestamp("2026-11-15")
    day = lambda x: frame.xs(x, level="delivery_date")  # noqa: E731
    for c in ("land", "off"):
        want = day(d)[f"ws_{c}_daymean"].iloc[0] - day(d - pd.Timedelta(days=1))[f"ws_{c}_daymean"].iloc[0]
        assert day(d)[f"dwind_{c}"].tolist() == pytest.approx([want] * 96)


def test_dwind_only_with_config(frame):
    for cut in ("D-3",):  # D-2 live uses dwind since round 2 (04.12.2026)
        for kind in ("point", "quantile"):
            cfg, _ = tuned_config(cut, kind)
            assert not any(c.startswith("dwind_") for c in apply_config(frame, cfg)[1])
    _, cols = apply_config(frame, Config(dwind=True))
    assert {"dwind_land", "dwind_off"} <= set(cols)


def test_live_d2_uses_dwind_with_fallback(frame):
    from pipeline.nn.live import without_dwind

    for kind in ("point", "quantile"):
        cfg, src = tuned_config("D-2", kind)
        assert src == "D-2" and cfg.dwind
        d = pd.Timestamp("2026-11-15")
        assert without_dwind(cfg, frame, d).dwind
        broken = compact_frame("D-2", frame=_raw_without_day(d - pd.Timedelta(days=1)))
        assert not without_dwind(cfg, broken, d).dwind
        assert without_dwind(cfg, frame, None).dwind  # night prefit: no target, no fallback


def _raw_without_day(day):
    raw = fb.load_cache("D-2", check_inputs=False)
    return raw[pd.DatetimeIndex(raw.index.get_level_values(0)) != day]


def test_lear_dwind_only_d2_and_equal_to_nn(frame):
    from pipeline.lear import cutoff_backtest as cb

    from pipeline.features import icon_d1
    assert cb.LEAR_DWIND == {"D-2", *icon_d1.D1}   # D-2 and D-1 (E3, 06.12.2026); D-3 unchanged
    assert "D-3" not in cb.LEAR_DWIND
    X, _ = cb.daily_matrix("D-2", frame=fb.load_cache("D-2", check_inputs=False))
    d = pd.Timestamp("2026-11-15")
    row = X.loc[X.index.tz_localize(None) == d].iloc[0]
    nn = frame.xs(d, level="delivery_date").iloc[0]
    assert row["dwind_land"] == pytest.approx(nn["dwind_land"])
    assert row["dwind_off"] == pytest.approx(nn["dwind_off"])
    X3, _ = cb.daily_matrix("D-3", frame=fb.load_cache("D-3", check_inputs=False))
    assert not any(c.startswith("dwind_") for c in X3.columns)
