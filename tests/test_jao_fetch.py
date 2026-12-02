"""Offline tests for scripts/data/fetch_jao_maxbex.py."""

import gzip
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "data"))
import fetch_jao_maxbex as fj  # noqa: E402


def test_day_bounds_and_mtus_dst():
    assert fj.day_bounds("2025-10-26") == ("2025-10-25T22:00:00.000Z", "2025-10-26T23:00:00.000Z")
    assert fj.day_bounds("2026-01-15") == ("2026-01-14T23:00:00.000Z", "2026-01-15T23:00:00.000Z")
    assert [fj.expected_mtus(d) for d in ("2025-10-26", "2026-03-29", "2026-01-15")] == [25, 23, 24]


def test_to_frame_maxbex_columns():
    rows = [{"id": 2, "dateTimeUtc": "2026-01-14T23:15:00Z", "border_DE_AT": 5000, "border_AT_DE": 4000},
            {"id": 1, "dateTimeUtc": "2026-01-14T23:00:00Z", "border_DE_AT": 5100, "border_AT_DE": 3900}]
    df = fj.to_frame(rows, "maxbex")
    assert list(df.columns) == ["timestamp_utc", "DE>AT", "AT>DE"]
    assert df["DE>AT"].tolist() == [5100, 5000]
    assert df.timestamp_utc.iloc[0] == pd.Timestamp("2026-01-14T23:00Z")
    assert fj.to_frame([], "maxbex").empty


def test_fetch_day_uses_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(fj, "OUT", tmp_path)
    calls = []
    monkeypatch.setattr(fj, "_get", lambda s, e, d: calls.append((e, d)) or {"data": [{"id": 1, "dateTimeUtc": "x", "minDE": -9000, "maxDE": 12000}]})
    assert fj.fetch_day(None, "maxnetpos", "2026-01-15", refresh=False)[0]["maxDE"] == 12000
    assert fj.fetch_day(None, "maxnetpos", "2026-01-15", refresh=False)[0]["minDE"] == -9000
    assert calls == [("maxNetPos", "2026-01-15")]
    raw = tmp_path / "raw" / "maxNetPos" / "2026-01-15.json.gz"
    assert json.loads(gzip.decompress(raw.read_bytes()))["data"][0]["maxDE"] == 12000


def test_de_columns_only():
    df = fj.to_frame([{"id": 1, "dateTimeUtc": "2026-01-14T23:00:00Z", "border_DE_AT": 1, "border_FR_DE": 2,
                       "border_AT_CZ": 3, "border_DE_DE_NO2_BigHub": 4, "border_NO2_BigHub_DE_DE": 5}], "maxbex")
    assert list(fj.de_columns(df, "maxbex").columns) == ["timestamp_utc", "DE>AT", "FR>DE", "DE>DE_NO2_BigHub", "NO2>BigHub_DE_DE"]
    np_ = fj.to_frame([{"id": 1, "dateTimeUtc": "2026-01-14T23:00:00Z", "minDE": -1, "maxDE": 2, "minFR": -3, "maxALDE": 4}], "maxnetpos")
    assert list(fj.de_columns(np_, "maxnetpos").columns) == ["timestamp_utc", "minDE", "maxDE", "maxALDE"]
