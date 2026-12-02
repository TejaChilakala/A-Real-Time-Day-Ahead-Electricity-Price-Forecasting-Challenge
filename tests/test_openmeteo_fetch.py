"""Offline tests for scripts/data/fetch_openmeteo_icond2.py."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "data"))
import fetch_openmeteo_icond2 as om  # noqa: E402


def test_points_c25_and_offshore():
    p = om.points()
    assert len(p) == 29 and p.point.is_unique
    assert set(p.point[25:]) == {"N1", "N2", "N3", "O"}
    off = p.set_index("point")
    assert 53.5 < off.loc["N1", "lat"] < 54.2 and 6.2 < off.loc["N1", "lon"] < 7.2
    assert off.loc["O", "lon"] > 12.5
    assert p.lat.between(47, 56).all() and p.lon.between(5, 15.5).all()


def test_to_frame_multi_location():
    pts = pd.DataFrame({"point": ["a", "b"], "lat": [1, 2], "lon": [3, 4]})
    doc = [{"hourly": {"time": ["2026-11-01T03:00", "2026-11-01T04:00"], "wind_speed_120m": [5.0, 6.0]}},
           {"hourly": {"time": ["2026-11-01T03:00", "2026-11-01T04:00"], "wind_speed_120m": [7.0, None]}}]
    run = pd.Timestamp("2026-11-01T03:00", tz="UTC")
    df = om.to_frame(doc, run, pts)
    assert len(df) == 4 and df.point.tolist() == ["a", "a", "b", "b"]
    assert df.timestamp_utc.iloc[0] == run and df.wind_speed_120m.isna().sum() == 1


def test_find_start_binary_search(monkeypatch):
    first = pd.Timestamp("2026-04-02", tz="UTC")
    calls = []
    monkeypatch.setattr(om, "available", lambda run, pts: calls.append(run) or run.normalize() >= first)
    got = om.find_start(pd.Timestamp("2025-10-01", tz="UTC"), pd.Timestamp("2026-04-05", tz="UTC"), None)
    assert got == first and len(calls) <= 10


def test_is_empty():
    assert om.is_empty([{"hourly": {"wind_speed_120m": [None, None]}}, {"hourly": {"wind_speed_120m": [None]}}])
    assert not om.is_empty([{"hourly": {"wind_speed_120m": [None, 3.0]}}])
