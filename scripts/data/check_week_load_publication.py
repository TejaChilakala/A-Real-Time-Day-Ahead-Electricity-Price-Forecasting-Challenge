"""Measure when ENTSO-E publishes the week-ahead load forecast (A65/A31, DE-LU).

Why: the ENTSO-E API returns only the latest version, and <createdDateTime> is the query
time (checked on the archived 2026-10 file: 2026-12-01T13:07:58Z), so the publication
time cannot be recovered from history. It has to be observed live.

Critical case: D-3 for a Monday delivery day has its cut-off on Friday 12:00, and the
week forecast for the following Mon-Sun is published on Fridays (Regulation 543/2013,
Art. 6.1(c); deadline not yet verified by us). All other delivery days at D-3/D-2 use a
forecast published at least one week earlier.

Run locally with ENTSOE_API_KEY set, on a Friday from early morning:
    python scripts/data/check_week_load_publication.py --until 14:00 --every 5
It polls the coming Monday-Sunday, logs every poll to
data/training/entsoe/week_load_publication_log.csv and prints the first time all 7 days
(min and max) are present. Send Claude the printed summary.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import entsoe_api as ea  # noqa: E402

BERLIN = ZoneInfo("Europe/Berlin")
LOG = ea.REPO_ROOT / "data" / "training" / "entsoe" / "week_load_publication_log.csv"


def next_week(now: datetime) -> tuple[datetime, datetime]:
    monday = (now + timedelta(days=7 - now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return monday, monday + timedelta(days=7)


def poll(start: datetime, end: datetime) -> tuple[int, str]:
    text = ea.get_xml({
        "documentType": "A65",
        "processType": "A31",
        "outBiddingZone_Domain": ea.AREAS["DE_LU"],
        **ea.fmt_period(start, end),
    })
    df = ea.parse_timeseries(text, "quantity")
    if df.empty:
        return 0, ""
    days = df.dropna(subset=["value"]).groupby("business_type")["timestamp_utc"].nunique()
    return int(days.min()) if {"A60", "A61"} <= set(days.index) else 0, ",".join(sorted(days.index))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", default="14:00", help="local stop time HH:MM")
    ap.add_argument("--every", type=int, default=5, help="poll interval in minutes")
    a = ap.parse_args(argv)
    now = datetime.now(BERLIN)
    start, end = next_week(now)
    stop = now.replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not LOG.exists()
    first = None
    with LOG.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["poll_time_berlin", "week_start", "days_complete", "business_types"])
        while datetime.now(BERLIN) <= stop:
            t = datetime.now(BERLIN)
            n, types = poll(start, end)
            w.writerow([t.isoformat(timespec="seconds"), start.date(), n, types]); fh.flush()
            print(f"{t:%a %H:%M:%S}  week {start.date()}: {n}/7 days complete  [{types}]", flush=True)
            if n >= 7 and first is None:
                first = t
                break
            time.sleep(a.every * 60)
    print("SUMMARY:", f"week {start.date()} first complete at {first:%Y-%m-%d %H:%M} Berlin"
          if first else f"week {start.date()} not complete by {a.until}")


if __name__ == "__main__":
    main()
