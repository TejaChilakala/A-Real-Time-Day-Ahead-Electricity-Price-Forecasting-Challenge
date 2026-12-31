"""Minimal ENTSO-E Transparency REST client used for securing training data.

Deliberately independent of entsoe-py: entsoe-py 0.6.2 filters day-ahead
prices on 60-min resolution (NoMatchingDataError since 01.10.2025) and mixes
SDAC with EXAA. Here every request states its parameters explicitly, the raw
XML is archived, and parsing keeps the native resolution.

API key: environment variable ENTSOE_API_KEY or a line ENTSOE_API_KEY=... in
the repository's .env file.
"""

from __future__ import annotations

import gzip
import os
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

API_URL = "https://web-api.tp.entsoe.eu/api"
REPO_ROOT = Path(__file__).resolve().parents[2]

# EIC codes
AREAS = {
    "DE_LU": "10Y1001A1001A82H",
    "FR": "10YFR-RTE------C",
    "NL": "10YNL----------L",
    "AT": "10YAT-APG------L",
}

_RES_MIN = {"PT15M": 15, "PT30M": 30, "PT60M": 60, "P1D": 1440, "P7D": 10080}


def api_key() -> str:
    key = os.environ.get("ENTSOE_API_KEY", "").strip()
    env_file = REPO_ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("ENTSOE_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key or key == "your_api_key_here":
        raise SystemExit("ENTSOE_API_KEY fehlt (Umgebungsvariable oder .env).")
    return key


def _fmt(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).strftime("%Y%m%d%H%M")


def get_xml(params: dict, *, retries: int = 5) -> str | None:
    """GET one document. Returns None for 'no matching data' acknowledgements."""
    query = {"securityToken": api_key(), **params}
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(API_URL, params=query, timeout=120)
        except requests.RequestException as exc:
            err = str(exc)
        else:
            if "Acknowledgement_MarketDocument" in r.text and r.status_code in (200, 400, 404):
                if "No matching data" in r.text:
                    return None
                raise RuntimeError(f"ENTSO-E lehnt Anfrage ab: {r.text[:500]}")
            if r.status_code == 200:
                return r.text
            if r.status_code == 401:
                raise SystemExit("ENTSO-E 401: API-Key ungültig oder nicht freigeschaltet.")
            err = f"HTTP {r.status_code}: {r.text[:200]}"
        wait = 10 * attempt
        print(f"  Versuch {attempt}/{retries} fehlgeschlagen ({err}); warte {wait}s", flush=True)
        time.sleep(wait)
    raise RuntimeError(f"ENTSO-E nicht erreichbar nach {retries} Versuchen: {params}")


def archive_xml(text: str | None, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        fh.write(text or "<!-- no matching data -->")


def _strip_ns(root: ET.Element) -> ET.Element:
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def parse_timeseries(text: str | None, value_tag: str) -> pd.DataFrame:
    """Parse all TimeSeries/Period/Point of a document into long format.

    Handles curveType A03 (positions with unchanged value are omitted and
    must be carried forward until the end of the period). Columns:
    timestamp_utc, value, resolution_min, ts_id, sequence, business_type.
    """
    cols = ["timestamp_utc", "value", "resolution_min", "ts_id", "sequence", "business_type"]
    # typed: an untyped empty month chunk turned timestamp_utc into object when joined with a filled one, and the fetch
    # crashed (31.12.2026: no EXAA and load data for January yet)
    empty = pd.DataFrame(columns=cols).astype({"timestamp_utc": "datetime64[ns, UTC]", "value": float, "resolution_min": int})
    if not text:
        return empty
    root = _strip_ns(ET.fromstring(text))
    if root.tag == "Acknowledgement_MarketDocument":
        return empty
    rows = []
    for ts in root.iter("TimeSeries"):
        ts_id = ts.findtext("mRID", "")
        seq = ts.findtext("classificationSequence_AttributeInstanceComponent.position", "")
        btype = ts.findtext("businessType", "")
        curve = ts.findtext("curveType", "A01")
        for period in ts.iter("Period"):
            start = pd.Timestamp(period.findtext("timeInterval/start"))
            end = pd.Timestamp(period.findtext("timeInterval/end"))
            res = period.findtext("resolution")
            step = pd.Timedelta(minutes=_RES_MIN[res])
            points = {
                int(p.findtext("position")): float(p.findtext(value_tag))
                for p in period.iter("Point")
            }
            # round statt int: P1D/P7D über 23-h-Tage ergibt sonst 0 Slots
            n_slots = max(round((end - start) / step), max(points, default=0))
            if curve == "A03":
                last = None
                for pos in range(1, n_slots + 1):
                    last = points.get(pos, last)
                    if last is not None:
                        rows.append((start + (pos - 1) * step, last, _RES_MIN[res], ts_id, seq, btype))
            else:
                for pos, val in points.items():
                    rows.append((start + (pos - 1) * step, val, _RES_MIN[res], ts_id, seq, btype))
    if not rows:
        return empty
    df = pd.DataFrame(rows, columns=cols)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    return df


def month_chunks(start: datetime, end: datetime, tz: str = "Europe/Berlin"):
    """Yield (label, a, b, full_month) for local calendar months covering [start, end)."""
    a_local = pd.Timestamp(start).tz_convert(tz)
    end_local = pd.Timestamp(end).tz_convert(tz)
    m = a_local.normalize().replace(day=1)
    while m < end_local:
        nxt = (m + pd.offsets.MonthBegin(1)).normalize()
        a, b = max(m, a_local), min(nxt, end_local)
        full = a == m and b == nxt
        label = f"{m:%Y-%m}" if full else f"{a:%Y-%m-%d}_{(b - pd.Timedelta(minutes=1)):%Y-%m-%d}"
        yield label, a.tz_convert("UTC").to_pydatetime(), b.tz_convert("UTC").to_pydatetime(), full
        m = nxt


def utc_bounds(start_day: str, end_day: str, tz: str = "Europe/Berlin") -> tuple[datetime, datetime]:
    """Delivery days [start_day, end_day] in local time → UTC [a, b)."""
    a = pd.Timestamp(start_day).tz_localize(tz).tz_convert("UTC").to_pydatetime()
    # Kalendertag addieren (naiv), sonst falsch an 23-/25-h-Tagen
    b = (pd.Timestamp(end_day) + pd.Timedelta(days=1)).tz_localize(tz).tz_convert("UTC").to_pydatetime()
    return a, b


def fmt_period(a: datetime, b: datetime) -> dict:
    return {"periodStart": _fmt(a), "periodEnd": _fmt(b)}
