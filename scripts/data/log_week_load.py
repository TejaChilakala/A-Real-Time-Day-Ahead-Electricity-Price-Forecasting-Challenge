"""Logger: when does the ENTSO-E week-ahead load forecast DE-LU (A65/A31, daily min/max) appear, and is it revised?

Why (decision 05.12.2026, Teja): the week-ahead load is in the feature cache but used by no model, because its
publication time is unverified (CLAUDE.md, availability rule: complete at least 10 min before the cut-off).
The error analysis (scripts/analysis/d2_error_anatomy.py) found its daily change correlated with the peak error
(NN P4 r = +0.36, p = 0.008, n = 55). The API returns only the latest version, so the training archive cannot tell
when a value became public; this logger records it going forward.

Each call queries delivery days today-1 .. today+10 (Berlin) and appends to data/training/entsoe/week_load_log/:
  polls.csv    one row per call: fetched_at (UTC, Berlin), status, revisionNumber, createdDateTime,
               first/last delivery day present, number of days present
  changes.csv  one row per (delivery_day, business_type) when it is first seen or its value changes:
               fetched_at, delivery_day, business_type (A60 min / A61 max), load_mw, revision, event (new/changed)
Run on the VM every 30 min (scripts/live/register_logger.ps1); the files are committed with data/training by the
next live run. Report: python scripts/data/log_week_load.py --report  (first-seen time vs the D-3/D-2 cut-off data
deadline 11:50 Berlin, revisions, and whether the archived training values equal the first-seen values).

Usage (repository root, ENTSOE_API_KEY in the environment or .env):
    python scripts/data/log_week_load.py            # one poll
    python scripts/data/log_week_load.py --report
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import entsoe_api as ea  # noqa: E402
from fetch_entsoe_load import delivery_day  # noqa: E402

TZ = "Europe/Berlin"
LOG = ea.REPO_ROOT / "data" / "training" / "entsoe" / "week_load_log"
ARCHIVE = ea.REPO_ROOT / "data" / "training" / "entsoe" / "load_week_DE_LU.csv"
DEADLINE = pd.Timedelta(hours=11, minutes=50)  # cut-off 12:00 minus 10 min availability buffer


def _header(text: str | None, tag: str) -> str:
    m = re.search(rf"<{tag}>([^<]+)</{tag}>", text or "")
    return m.group(1) if m else ""


def poll() -> None:
    LOG.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    today = pd.Timestamp(now).tz_convert(TZ).normalize().tz_localize(None)
    a, b = ea.utc_bounds(str((today - pd.Timedelta(days=1)).date()), str((today + pd.Timedelta(days=10)).date()))
    row = {"fetched_at_utc": now.isoformat(timespec="seconds"),
           "fetched_at_berlin": pd.Timestamp(now).tz_convert(TZ).isoformat(timespec="seconds")}
    try:
        text = ea.get_xml({"documentType": "A65", "processType": "A31",
                           "outBiddingZone_Domain": ea.AREAS["DE_LU"], **ea.fmt_period(a, b)}, retries=3)
    except Exception as exc:  # noqa: BLE001 - a failed poll is logged, never raised
        row.update(status=f"error: {str(exc)[:200]}")
        _append(LOG / "polls.csv", pd.DataFrame([row]))
        print(row)
        return
    df = ea.parse_timeseries(text, "quantity")
    rev, created = _header(text, "revisionNumber"), _header(text, "createdDateTime")
    if df.empty:
        row.update(status="no data", revision=rev, created=created, n_days=0)
        _append(LOG / "polls.csv", pd.DataFrame([row]))
        print(row)
        return
    df.insert(1, "timestamp_berlin", df.timestamp_utc.dt.tz_convert(TZ))
    df["delivery_day"] = delivery_day(df)
    df = df.drop_duplicates(["delivery_day", "business_type"], keep="last")
    days = sorted(df["delivery_day"].unique())
    row.update(status="ok", revision=rev, created=created, first_day=days[0], last_day=days[-1], n_days=len(days))
    _append(LOG / "polls.csv", pd.DataFrame([row]))

    cur = df[["delivery_day", "business_type", "value"]].rename(columns={"value": "load_mw"})
    path = LOG / "changes.csv"
    if path.exists():
        old = pd.read_csv(path, dtype={"delivery_day": str, "business_type": str})
        last = old.groupby(["delivery_day", "business_type"])["load_mw"].last()
    else:
        last = pd.Series(dtype=float)
    key = list(zip(cur.delivery_day, cur.business_type))
    prev = pd.Series([last.get(k) for k in key], index=cur.index, dtype=float)
    new = cur[prev.isna() | ((cur["load_mw"] - prev).abs() > 1e-6)].copy()
    if not new.empty:
        new["event"] = ["new" if pd.isna(prev[i]) else "changed" for i in new.index]
        new.insert(0, "fetched_at_utc", row["fetched_at_utc"])
        new["revision"] = rev
        _append(path, new)
    print(f"{row['fetched_at_berlin']}: {len(days)} days {days[0]}..{days[-1]}, revision {rev}, "
          f"{int((new['event'] == 'new').sum()) if not new.empty else 0} new, "
          f"{int((new['event'] == 'changed').sum()) if not new.empty else 0} changed")


def _append(path: Path, df: pd.DataFrame) -> None:
    df.to_csv(path, mode="a", header=not path.exists(), index=False)


def report() -> None:
    ch = pd.read_csv(LOG / "changes.csv", dtype={"delivery_day": str, "business_type": str})
    polls = pd.read_csv(LOG / "polls.csv")
    ch["fetched_at"] = pd.to_datetime(ch["fetched_at_utc"], utc=True).dt.tz_convert(TZ)
    first_poll = pd.to_datetime(polls["fetched_at_utc"], utc=True).min().tz_convert(TZ)
    g = ch.groupby("delivery_day")
    out = pd.DataFrame({"first_seen": g["fetched_at"].min(), "n_changes": g["event"].apply(lambda e: (e == "changed").sum())})
    out = out[out["first_seen"] > first_poll]  # days already published before logging started tell nothing
    day = pd.to_datetime(out.index).tz_localize(TZ)
    for c, lead in (("D-3", 3), ("D-2", 2)):
        out[f"ok_{c}"] = out["first_seen"] <= day - pd.Timedelta(days=lead) + DEADLINE
    out["first_seen_weekday"] = out["first_seen"].dt.day_name()
    print(f"polls: {len(polls)} ({polls['status'].value_counts().to_dict()}), logging since {first_poll}")
    print(out.to_string())
    if ARCHIVE.exists():
        arc = pd.read_csv(ARCHIVE, dtype={"delivery_day": str, "business_type": str})
        arc = arc.set_index(["delivery_day", "business_type"])["load_mw"]
        firsts = ch[ch.event == "new"].set_index(["delivery_day", "business_type"])["load_mw"]
        both = pd.concat([firsts.rename("first_seen"), arc.rename("archive")], axis=1, join="inner")
        both["diff"] = both["archive"] - both["first_seen"]
        print(f"archive vs first-seen value: n = {len(both)}, max |diff| = {both['diff'].abs().max():.2f} MW")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--report", action="store_true")
    report() if ap.parse_args().report else poll()
