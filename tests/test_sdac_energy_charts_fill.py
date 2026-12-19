"""energy-charts fallback for SDAC days missing at ENTSO-E (bug 19.12.2026: today's prices, the d-1 lag of the
D-1 cut-offs, were never filled, so D-1_07..12 fell back to rule R0)."""
import gzip
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "data"))
import fetch_entsoe_prices as fep  # noqa: E402

BERLIN = "Europe/Berlin"


def test_fillable_gaps_includes_today_not_tomorrow():
    now = pd.Timestamp("2026-12-19 06:00", tz=BERLIN)
    days = ["2025-09-30", "2026-11-21", "2026-12-19", "2026-12-20"]
    assert fep.fillable_gaps(days, now) == ["2026-11-21", "2026-12-19"]


def _doc(day: str, n_missing: int = 0) -> dict:
    a = pd.Timestamp(day, tz=BERLIN)
    b = (pd.Timestamp(day) + pd.Timedelta(days=1)).tz_localize(BERLIN)  # calendar day (92/96/100 quarter hours)
    ts = pd.date_range(a, b, freq="15min", inclusive="left")
    prices = [100.0 + i for i in range(len(ts))]
    for i in range(n_missing):
        prices[-1 - i] = None
    return {"unix_seconds": [int(t.timestamp()) for t in ts], "price": prices}


class _Resp:
    def __init__(self, doc):
        self.doc = doc

    def raise_for_status(self):
        pass

    def json(self):
        return self.doc


@pytest.fixture
def out(tmp_path, monkeypatch):
    monkeypatch.setattr(fep, "OUT", tmp_path)
    return tmp_path


def _empty():
    return pd.DataFrame(columns=["timestamp_utc", "timestamp_berlin", "price_eur_mwh", "resolution_min"])


def test_complete_day_is_added_and_cached(out, monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(_doc("2026-12-19")))
    df = fep.fill_from_energy_charts(_empty(), ["2026-12-19"])
    assert len(df) == 96 and set(df.source) == {"energy-charts"}
    assert (out / "raw" / "energy_charts_sdac" / "2026-12-19.json.gz").exists()


def test_incomplete_day_is_neither_added_nor_cached(out, monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(_doc("2026-12-19", n_missing=8)))
    df = fep.fill_from_energy_charts(_empty(), ["2026-12-19"])
    assert len(df) == 0
    assert not (out / "raw" / "energy_charts_sdac" / "2026-12-19.json.gz").exists()


def test_dst_day_expects_100_quarter_hours(out, monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(_doc("2026-10-25")))
    assert len(fep.fill_from_energy_charts(_empty(), ["2026-10-25"])) == 100


def test_network_error_does_not_raise(out, monkeypatch):
    import requests

    def boom(*a, **k):
        raise requests.ConnectionError("down")
    monkeypatch.setattr(requests, "get", boom)
    assert len(fep.fill_from_energy_charts(_empty(), ["2026-12-19"])) == 0
