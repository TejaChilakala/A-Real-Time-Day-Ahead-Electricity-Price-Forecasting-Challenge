"""Variable 6: Core Flow-Based Day-Ahead aus dem JAO Publication Tool (ohne API-Schlüssel).

Lädt je Liefertag (Europe/Berlin) zwei Endpunkte:
    maxExchanges  MaxBex je Zonenpaar (z. B. DE>AT, FR>DE) je Stunde [MW]
    maxNetPos     minimale/maximale Nettoposition je Zone (maxDE = max. Export,
                  minDE = max. Import mit negativem Vorzeichen) je Stunde [MW]

Die Rohantworten werden ungekürzt gesichert, die CSV enthalten nur die DE-Spalten.
Die Merkmale (max. Import/Export DE-LU) werden erst bei der Merkmalsbildung gebildet. Veröffentlichung laut eigener Prüfung an D-1 ca. 10:45
(nutzbar ab Cut-off 11:00).

Nach dem JAO-Leitfaden (publicationtool.jao.eu/ApiDocument/JAO_API_Documentation_PublicationTool_1.0.pdf):
kein Schlüssel nötig, Anfragen nacheinander, komprimiert, max. 100/min, Rückweisungen über "rejected".
Nicht im Veröffentlichungsfenster am Vormittag laufen lassen (dann sehr langsam).
    python scripts/data/fetch_jao_maxbex.py                       # 2025-10-01 bis 2026-11-29
    python scripts/data/fetch_jao_maxbex.py --start 2026-11-01 --end 2026-11-03   # Kurztest

Ablage: data/training/jao/raw/<endpunkt>/JJJJ-MM-TT.json.gz (Rohantwort, Zwischenspeicher),
        data/training/jao/{maxbex,maxnetpos}_core.csv, manifest_jao.json.
Fertige Tage werden aus dem Zwischenspeicher gelesen; Abbruch jederzeit möglich.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data" / "training" / "jao"
BASE = "https://publicationtool.jao.eu/core/api/data/"
ENDPOINTS = {"maxbex": "maxExchanges", "maxnetpos": "maxNetPos"}
HEADERS = {"User-Agent": "kit-seminar-dayahead (python-requests)", "Accept-Encoding": "gzip"}
TZ = "Europe/Berlin"


def day_bounds(day: str) -> tuple[str, str]:
    """FromUtc/ToUtc für einen Berliner Liefertag (00:00 bis 24:00 lokal), DST-sicher."""
    a = pd.Timestamp(day).tz_localize(TZ)
    b = (pd.Timestamp(day) + pd.Timedelta(days=1)).tz_localize(TZ)
    f = "%Y-%m-%dT%H:%M:%S.000Z"
    return a.tz_convert("UTC").strftime(f), b.tz_convert("UTC").strftime(f)


def expected_mtus(day: str) -> int:
    """Core DA rechnet stündlich (auch nach der 15-min-Umstellung von SDAC): 23/24/25 Werte je Tag."""
    a = pd.Timestamp(day).tz_localize(TZ)
    b = (pd.Timestamp(day) + pd.Timedelta(days=1)).tz_localize(TZ)
    return int((b - a) / pd.Timedelta(hours=1))


def _get(session: requests.Session, endpoint: str, day: str) -> dict:
    """Ein Liefertag je Anfrage, nacheinander; Wiederholung mit wachsendem Abstand (JAO-Leitfaden)."""
    a, b = day_bounds(day)
    wait = 10
    for attempt in range(5):
        try:
            r = session.get(BASE + endpoint, params={"FromUtc": a, "ToUtc": b}, timeout=(20, 330))
        except requests.RequestException as exc:
            print(f"  {endpoint} {day}: Versuch {attempt + 1} ohne Antwort ({type(exc).__name__}), warte {wait} s", flush=True)
        else:
            if r.status_code == 429:
                wait = max(wait, int(r.headers.get("Retry-After", 60)))
                print(f"  {endpoint} {day}: Ratenlimit, warte {wait} s", flush=True)
            elif r.status_code >= 500:
                print(f"  {endpoint} {day}: HTTP {r.status_code}, warte {wait} s", flush=True)
            else:
                r.raise_for_status()
                doc = r.json()
                if doc.get("rejected"):
                    raise RuntimeError(f"{endpoint} {day}: abgelehnt: {doc.get('messages')}")
                return doc
        time.sleep(wait)
        wait *= 2
    raise RuntimeError(f"{endpoint} {day}: keine Antwort nach 5 Versuchen")


def fetch_day(session: requests.Session, key: str, day: str, refresh: bool) -> list[dict]:
    path = OUT / "raw" / ENDPOINTS[key] / f"{day}.json.gz"
    if path.exists() and not refresh:
        return json.loads(gzip.decompress(path.read_bytes()))["data"]
    doc = _get(session, ENDPOINTS[key], day)
    time.sleep(0.7)  # unter JAOs Grenze von 100 Anfragen pro Minute bleiben
    if len(doc.get("data", [])) < expected_mtus(day):  # not (fully) published yet: do not cache (08.12.2026)
        return doc.get("data", [])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(doc).encode()))
    tmp.replace(path)
    return doc["data"]


def to_frame(rows: list[dict], key: str) -> pd.DataFrame:
    """Rohzeilen -> eine Zeile je Stunde, Spalten wie DE>AT (MaxBex) bzw. minDE/maxDE."""
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).drop(columns=["id"], errors="ignore")
    df["timestamp_utc"] = pd.to_datetime(df.pop("dateTimeUtc"), utc=True)
    if key == "maxbex":
        df = df.rename(columns=lambda c: c.removeprefix("border_").replace("_", ">", 1) if c.startswith("border_") else c)
    return df.set_index("timestamp_utc").sort_index().reset_index()


def de_columns(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """Nur DE-bezogene Spalten für die CSV (Rohdateien bleiben vollständig).

    maxbex: Zonenpaare mit DE auf einer Seite (z. B. DE>AT, FR>DE, DE>DE_NO2_BigHub);
    maxnetpos: minDE/maxDE und die ALEGrO-Seite minALDE/maxALDE.
    """
    if key == "maxbex":
        keep = [c for c in df.columns if ">" in c and "DE" in re.split("[>_]", c)]
    else:
        keep = [c for c in df.columns if c in ("minDE", "maxDE", "minALDE", "maxALDE")]
    return df[["timestamp_utc", *keep]]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", default="2025-10-01")
    p.add_argument("--end", default="2026-11-29")
    p.add_argument("--refresh", action="store_true", help="Zwischenspeicher ignorieren")
    p.add_argument("--merge", action="store_true",
                   help="merge the fetched days into the existing CSV instead of replacing it (live, 08.12.2026)")
    a = p.parse_args()

    days = [d.strftime("%Y-%m-%d") for d in pd.date_range(a.start, a.end, freq="D")]
    session = requests.Session()
    session.headers.update(HEADERS)
    manifest = {"source": "JAO Publication Tool, Core FB DA (" + BASE + ")", "start": a.start, "end": a.end,
                "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "series": {}}
    t0 = time.time()
    print(f"{len(days)} Liefertage {a.start} bis {a.end}, Ziel {OUT}", flush=True)
    for key in ENDPOINTS:
        frames, errors = {}, {}

        for i, day in enumerate(days, 1):
            try:
                # live (--merge): always re-fetch the last two delivery days
                fresh = a.refresh or (a.merge and day >= days[-2] if len(days) > 1 else a.merge)
                frames[day] = de_columns(to_frame(fetch_day(session, key, day, fresh), key), key)
            except Exception as exc:  # noqa: BLE001
                errors[day] = str(exc)
                print(f"  FEHLER {exc}", flush=True)
            if len(days) <= 31 or i % 25 == 0 or i == len(days):
                print(f"[{key} {i}/{len(days)} {time.time() - t0:5.0f}s] {day}, Fehler bisher: {len(errors)}", flush=True)

        df = pd.concat([frames[d] for d in days if d in frames and not frames[d].empty], ignore_index=True)
        if a.merge and (OUT / f"{key}_core.csv").exists():
            old = pd.read_csv(OUT / f"{key}_core.csv", parse_dates=["timestamp_utc"])
            df = pd.concat([old[~old.timestamp_utc.isin(df.timestamp_utc)] if not df.empty else old, df],
                           ignore_index=True)
        if not df.empty:
            df = df.drop_duplicates("timestamp_utc", keep="last").sort_values("timestamp_utc")
            df.to_csv(OUT / f"{key}_core.csv", index=False)
        incomplete = {d: len(frames[d]) for d in days if d in frames and len(frames[d]) != expected_mtus(d)}
        manifest["series"][key] = {
            "file": f"{key}_core.csv", "rows": len(df), "columns": len(df.columns),
            "days_missing": sorted(errors) + [d for d in days if d in frames and frames[d].empty],
            "days_incomplete": incomplete, "errors": errors,
        }
        print(f"{key}: {len(df)} Zeilen, {len(df.columns)} Spalten, fehlend {len(manifest['series'][key]['days_missing'])}, "
              f"unvollständig {len(incomplete)}", flush=True)
        if key == "maxbex" and not df.empty:
            print(f"  DE-Grenzen: {sorted(c for c in df.columns if '>' in c)}")
        if key == "maxnetpos" and not df.empty:
            print(f"  Spalten DE: {[c for c in df.columns if c.endswith('DE')]}")
    if a.merge and (OUT / "manifest_jao.json").exists():  # keep the full-history manifest, note the live update
        full = json.loads((OUT / "manifest_jao.json").read_text())
        full["live_update"] = manifest
        manifest = full
    (OUT / "manifest_jao.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print("fertig:", OUT)


if __name__ == "__main__":
    main()
