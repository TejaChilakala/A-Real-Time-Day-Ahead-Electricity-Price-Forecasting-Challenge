"""LEAR: LassoLarsCV fallback to LassoCV only on sklearn's lars_path shape error (07.12.2026)."""

import numpy as np
import pytest

from pipeline.lear import lear_model as lm


def _data():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(60, 5))
    return X, X @ np.array([1.0, 0, 0, 0.5, 0]) + 0.1 * rng.normal(size=60)


def test_fallback_on_lars_shape_error(monkeypatch):
    class Broken:
        def __init__(self, **kw):
            pass

        def fit(self, X, y):
            raise ValueError("shapes (45,31) and (30,) not aligned: 31 (dim 1) != 30 (dim 0)")

    monkeypatch.setattr(lm, "LassoLarsCV", Broken)
    n0 = lm.LARS_FALLBACKS["n"]
    m = lm.fit_lasso(*_data(), use_lars=True)
    assert type(m).__name__ == "LassoCV" and lm.LARS_FALLBACKS["n"] == n0 + 1


def test_other_errors_are_raised(monkeypatch):
    class Broken:
        def __init__(self, **kw):
            pass

        def fit(self, X, y):
            raise ValueError("something else")

    monkeypatch.setattr(lm, "LassoLarsCV", Broken)
    with pytest.raises(ValueError, match="something else"):
        lm.fit_lasso(*_data(), use_lars=True)


def test_no_error_uses_lars():
    assert type(lm.fit_lasso(*_data(), use_lars=True)).__name__ == "LassoLarsCV"
