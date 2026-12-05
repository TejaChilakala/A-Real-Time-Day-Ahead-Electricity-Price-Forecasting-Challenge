"""Week-ahead load logger (scripts/data/log_week_load.py): offline with an archived ENTSO-E document."""

import gzip
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts" / "data"))
import log_week_load as lw  # noqa: E402

XML = REPO / "data/training/entsoe/raw/A65_A31_DE_LU/2026-12-01_2026-12-02.xml.gz"


def test_poll_logs_new_then_changes_only(tmp_path, monkeypatch):
    text = gzip.open(XML, "rt", encoding="utf-8").read()
    monkeypatch.setattr(lw, "LOG", tmp_path)
    monkeypatch.setattr(lw.ea, "get_xml", lambda params, retries=3: text)
    lw.poll()
    lw.poll()  # unchanged document: no new change rows
    ch = pd.read_csv(tmp_path / "changes.csv", dtype={"delivery_day": str})
    assert set(ch["delivery_day"]) == {"2026-12-01", "2026-12-02"}
    assert set(ch["business_type"]) == {"A60", "A61"} and (ch["event"] == "new").all() and len(ch) == 4
    polls = pd.read_csv(tmp_path / "polls.csv")
    assert len(polls) == 2 and (polls["status"] == "ok").all() and (polls["revision"] == 1).all()
    monkeypatch.setattr(lw.ea, "get_xml", lambda params, retries=3: text.replace(
        "<quantity>", "<quantity>1", 1))  # first value changes
    lw.poll()
    ch = pd.read_csv(tmp_path / "changes.csv", dtype={"delivery_day": str})
    assert (ch["event"] == "changed").sum() == 1


def test_poll_error_is_logged_not_raised(tmp_path, monkeypatch):
    monkeypatch.setattr(lw, "LOG", tmp_path)

    def boom(params, retries=3):
        raise RuntimeError("down")
    monkeypatch.setattr(lw.ea, "get_xml", boom)
    lw.poll()
    assert pd.read_csv(tmp_path / "polls.csv")["status"].str.startswith("error").all()
