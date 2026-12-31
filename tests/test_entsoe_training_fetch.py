"""Offline tests for scripts/data/entsoe_api.py and fetch_entsoe_prices.py."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "data"))
import entsoe_api as ea  # noqa: E402
import fetch_entsoe_prices as fp  # noqa: E402


def _doc(periods, curve="A03", seq="1"):
    body = ""
    for start, end, res, points in periods:
        pts = "".join(
            f"<Point><position>{p}</position><price.amount>{v}</price.amount></Point>"
            for p, v in points
        )
        body += (
            f"<Period><timeInterval><start>{start}</start><end>{end}</end></timeInterval>"
            f"<resolution>{res}</resolution>{pts}</Period>"
        )
    return (
        '<Publication_MarketDocument xmlns="urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3">'
        f"<TimeSeries><mRID>1</mRID><businessType>A62</businessType>"
        f"<classificationSequence_AttributeInstanceComponent.position>{seq}"
        f"</classificationSequence_AttributeInstanceComponent.position>"
        f"<curveType>{curve}</curveType>{body}</TimeSeries></Publication_MarketDocument>"
    )


def test_a03_fills_omitted_positions():
    # 4 quarter hours, position 2 and 4 omitted → carry forward
    xml = _doc([("2025-10-01T22:00Z", "2025-10-01T23:00Z", "PT15M", [(1, 10), (3, 30)])])
    df = ea.parse_timeseries(xml, "price.amount")
    assert df.value.tolist() == [10, 10, 30, 30]
    assert (df.resolution_min == 15).all()
    assert df.timestamp_utc.iloc[1] == pd.Timestamp("2025-10-01T22:15Z")


def test_a01_keeps_only_given_points():
    xml = _doc([("2025-09-29T22:00Z", "2025-09-30T01:00Z", "PT60M", [(1, 5), (3, 7)])], curve="A01")
    df = ea.parse_timeseries(xml, "price.amount")
    assert df.value.tolist() == [5, 7]


def test_no_data_and_ack():
    assert ea.parse_timeseries(None, "price.amount").empty
    ack = '<Acknowledgement_MarketDocument xmlns="x"><Reason><code>999</code></Reason></Acknowledgement_MarketDocument>'
    assert ea.parse_timeseries(ack, "price.amount").empty


def test_month_chunks_follow_berlin_months():
    a, b = ea.utc_bounds("2025-09-15", "2025-11-02")
    chunks = list(ea.month_chunks(a, b))
    assert [c[0] for c in chunks] == ["2025-09-15_2025-09-30", "2025-10", "2025-11-01_2025-11-02"]
    assert chunks[1][3] is True
    assert chunks[0][1] == pd.Timestamp("2025-09-14T22:00Z")  # MESZ
    assert chunks[2][2] == pd.Timestamp("2025-11-02T23:00Z")  # MEZ


def test_fetch_series_and_coverage(monkeypatch, tmp_path):
    # Liefertage 30.09. (stündlich, 24 h) und 26.10. (15 min, 25 h Zeitumstellung)
    docs = {
        "2025-09-30_2025-09-30": _doc([("2025-09-29T22:00Z", "2025-09-30T22:00Z", "PT60M", [(1, 50)])]),
        "2025-10-26_2025-10-26": _doc([("2025-10-25T22:00Z", "2025-10-26T23:00Z", "PT15M", [(1, 80), (50, 90)])]),
    }
    calls = []

    def fake_get_xml(params):
        calls.append(params)
        a = pd.Timestamp(params["periodStart"], tz="UTC").tz_convert("Europe/Berlin")
        key = f"{a:%Y-%m-%d}_{a:%Y-%m-%d}"
        return docs.get(key)

    monkeypatch.setattr(fp, "OUT", tmp_path)
    monkeypatch.setattr(ea, "get_xml", fake_get_xml)
    for day, n_exp, res in [("2025-09-30", 24, 60), ("2025-10-26", 100, 15)]:
        df = fp.fetch_series("sdac", day, day, refresh=False)
        assert len(df) == n_exp and (df.resolution_min == res).all()
        cov = fp.coverage(df, day, day, "sdac")
        assert cov["days_missing"] == [] and cov["days_incomplete"] == []
    assert calls[0]["classificationSequence_AttributeInstanceComponent.position"] == "1"
    assert calls[0]["documentType"] == "A44"
    assert (tmp_path / "raw" / "A44_DE_LU_seq1" / "2025-09-30_2025-09-30.xml.gz").exists()

    # Fehlender Tag wird gemeldet
    df = fp.fetch_series("sdac", "2025-10-27", "2025-10-27", refresh=False)
    assert fp.coverage(df, "2025-10-27", "2025-10-27", "sdac")["days_missing"] == ["2025-10-27"]


import fetch_entsoe_load as fl  # noqa: E402


def _load_doc(series):
    """series: list of (business_type, start, end, res, [(pos, qty)])"""
    body = ""
    for bt, start, end, res, pts in series:
        points = "".join(f"<Point><position>{p}</position><quantity>{q}</quantity></Point>" for p, q in pts)
        body += (f"<TimeSeries><mRID>{bt}</mRID><businessType>{bt}</businessType><curveType>A01</curveType>"
                 f"<Period><timeInterval><start>{start}</start><end>{end}</end></timeInterval>"
                 f"<resolution>{res}</resolution>{points}</Period></TimeSeries>")
    return f'<GL_MarketDocument xmlns="urn:x">{body}</GL_MarketDocument>'


def test_load_day_and_week(monkeypatch, tmp_path):
    day_pts = [(i, 50000 + i) for i in range(1, 101)]  # 26.10.: 25 h = 100 Viertelstunden
    docs = {
        "A01": _load_doc([("A04", "2025-10-25T22:00Z", "2025-10-26T23:00Z", "PT15M", day_pts)]),
        "A31": _load_doc([("A60", "2025-10-25T22:00Z", "2025-10-26T23:00Z", "P1D", [(1, 40000)]),
                          ("A61", "2025-10-25T22:00Z", "2025-10-26T23:00Z", "P1D", [(1, 60000)])]),
    }
    calls = []
    monkeypatch.setattr(fl, "OUT", tmp_path)
    monkeypatch.setattr(ea, "get_xml", lambda p: calls.append(p) or docs[p["processType"]])

    day = fl.fetch_series("day_DE_LU", "2025-10-26", "2025-10-26", refresh=False)
    assert len(day) == 100 and day.load_mw.iloc[0] == 50001
    cov = fl.coverage(day, "2025-10-26", "2025-10-26")
    assert cov["days_missing"] == [] and cov["days_incomplete"] == []

    week = fl.fetch_series("week_DE_LU", "2025-10-26", "2025-10-26", refresh=False)
    assert sorted(week.business_type) == ["A60", "A61"] and set(week.resolution_min) == {1440}
    cov = fl.coverage(week, "2025-10-26", "2025-10-26")
    assert cov["days_incomplete"] == [] and set(cov["types"]) == {"A60/1440min", "A61/1440min"}

    assert calls[0]["documentType"] == "A65" and calls[0]["outBiddingZone_Domain"] == ea.AREAS["DE_LU"]
    assert calls[1]["processType"] == "A31"


def test_daily_value_on_23h_day_with_a03():
    xml = _doc([("2026-03-28T23:00Z", "2026-03-29T22:00Z", "P1D", [(1, 42)])], curve="A03")
    df = ea.parse_timeseries(xml, "price.amount")
    assert df.value.tolist() == [42]


def test_week_values_at_23h_belong_to_next_day():
    ts = pd.to_datetime(["2025-10-26T22:00Z", "2025-10-31T23:00Z", "2025-10-01T10:15Z"], utc=True)
    df = pd.DataFrame({"timestamp_utc": ts, "timestamp_berlin": ts.tz_convert("Europe/Berlin"),
                       "resolution_min": [1440, 1440, 15]})
    assert fl.delivery_day(df).tolist() == ["2025-10-27", "2025-11-01", "2025-10-01"]


# --- month boundary (31.12.2026): ENTSO-E has data for December but none for January yet ---

DEC = """<Publication_MarketDocument><TimeSeries><mRID>1</mRID><businessType>A62</businessType><curveType>A03</curveType>
<classificationSequence_AttributeInstanceComponent.position>2</classificationSequence_AttributeInstanceComponent.position>
<Period><timeInterval><start>2026-12-30T23:00Z</start><end>2026-12-31T23:00Z</end></timeInterval><resolution>PT15M</resolution>
<Point><position>1</position><{tag}>50.0</{tag}></Point></Period></TimeSeries></Publication_MarketDocument>"""


@pytest.mark.parametrize("december", [True, False])
def test_fetch_survives_a_month_without_data(tmp_path, monkeypatch, december):
    import fetch_entsoe_load as fel
    import fetch_entsoe_prices as fep
    for mod, tag, name in ((fep, "price.amount", "exaa"), (fel, "quantity", "day_DE_LU")):
        monkeypatch.setattr(mod, "OUT", tmp_path)
        monkeypatch.setattr(mod.ea, "get_xml", lambda p, tag=tag: DEC.replace("{tag}", tag)
                            if december and p["periodStart"].startswith("202612") and p["periodStart"] < "202612312300" else None)
        df = mod.fetch_series(name, "2026-12-31", "2027-01-01", False)
        assert len(df) == (96 if december else 0)
        if mod is fep:
            assert fep.coverage(df, "2026-12-31", "2027-01-01", name)["days_missing"] == (
                ["2027-01-01"] if december else ["2026-12-31", "2027-01-01"])
