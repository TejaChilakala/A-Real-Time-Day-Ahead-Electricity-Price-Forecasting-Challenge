"""exaa.at as backup for EXAA delivery days missing at ENTSO-E (first case 29./30.12.2026)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "data"))
import fetch_entsoe_prices as fep  # noqa: E402

DAY = "2026-12-30"


def _doc(auction="2026-12-29", n=96):
    q = [{"Product": f"Q{h:02d}_{i}", "Price": 10.0 * h + i} for h in range(1, 25) for i in range(1, 5)]
    return {"auction_day": auction, "data": {"q": q[:n]}}


class _Resp:
    def __init__(self, doc):
        self.doc = doc

    def raise_for_status(self):
        pass

    def json(self):
        return self.doc


@pytest.fixture
def site(tmp_path, monkeypatch):
    import requests
    monkeypatch.setattr(fep, "OUT", tmp_path)
    state = {"doc": _doc(), "calls": 0}

    def get(url, params=None, timeout=None):
        state["calls"] += 1
        return _Resp(state["doc"] if params else {"days": [DAY]})
    monkeypatch.setattr(requests, "get", get)
    return state


def _entsoe(day, price=1.0):
    x = pd.date_range(pd.Timestamp(day, tz="Europe/Berlin"), periods=96, freq="15min")
    return pd.DataFrame({"timestamp_utc": x.tz_convert("UTC"), "timestamp_berlin": x, "price_eur_mwh": price,
                         "resolution_min": 15, "ts_id": 1, "sequence": 2, "business_type": "A62"})


def test_missing_day_is_filled_and_survives_the_merge(site, tmp_path):
    fep.cache_exaa_site()
    df = fep.fill_from_exaa_site(_entsoe("2026-12-29"), [DAY])
    new = df[df.source == "exaa.at"]
    assert len(new) == 96 and len(df) == 192
    assert str(new.timestamp_berlin.iloc[0]) == "2026-12-30 00:00:00+01:00" and new.price_eur_mwh.iloc[0] == 11.0
    assert fep.coverage(df, "2026-12-29", DAY, "exaa")["days_missing"] == []
    path = tmp_path / "exaa.csv"
    _entsoe("2026-12-28").to_csv(path, index=False)  # stored file without a source column, as before the backup
    merged, _ = fep.merge_with_stored(path, df, "2026-12-29", DAY)
    assert merged.source.value_counts().to_dict() == {"entsoe": 192, "exaa.at": 96}


def test_entsoe_wins_when_it_has_the_day(site):
    fep.cache_exaa_site()
    df = _entsoe(DAY)
    assert fep.coverage(df, DAY, DAY, "exaa")["days_missing"] == []  # nothing to fill
    assert fep.compare_exaa_site(df, DAY, DAY) == {DAY: 243.0}


def test_stored_day_is_not_downloaded_again(site):
    fep.cache_exaa_site()
    fep.cache_exaa_site()
    assert site["calls"] == 3  # list, day, list


@pytest.mark.parametrize("doc", [[], _doc(n=95), _doc(auction=DAY), {"auction_day": None, "data": {}}])
def test_incomplete_or_implausible_answers_are_not_stored(site, doc):
    site["doc"] = doc
    fep.cache_exaa_site()
    assert not fep.exaa_site_path(DAY).exists()
    assert len(fep.fill_from_exaa_site(_entsoe("2026-12-29"), [DAY])) == 96


def test_site_down_never_breaks_the_fetch(site, monkeypatch):
    import requests

    def boom(*a, **k):
        raise requests.ConnectionError("down")
    monkeypatch.setattr(requests, "get", boom)
    fep.cache_exaa_site()
