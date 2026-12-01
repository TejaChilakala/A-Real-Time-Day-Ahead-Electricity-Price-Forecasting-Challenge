"""Quelle 2–4: Lastprognosen über ENTSO-E (Dokumenttyp A65, Art. 6.1.b und 6.1.c).

Variable 2: Day-Ahead-Lastprognose DE-LU        (processType A01)
Variable 3: Day-Ahead-Lastprognose FR, NL, AT   (processType A01)
Variable 4: Wochen-Lastprognose DE-LU           (processType A31, Min/Max je Tag)

Aufruf (aus dem Repo-Wurzelverzeichnis):
    python scripts/data/fetch_entsoe_load.py                    # 2025-10-01 bis morgen, alle Reihen
    python scripts/data/fetch_entsoe_load.py --only week_DE_LU  # nur eine Reihe

Ablage:
    data/training/entsoe/raw/A65_<processType>_<Gebiet>/JJJJ-MM.xml.gz   Roh-XML je Liefermonat (Berlin)
    data/training/entsoe/load_<Reihe>.csv                                 native Auflösung, mit business_type
    data/training/entsoe/manifest_load.json                               Abdeckung, Auflösungen, Typen, Lücken

Hinweis: Die API liefert nur die letzte Fassung einer Prognose (keine Versionshistorie).
Die Wochenprognose unterscheidet Min/Max vermutlich über businessType (A60/A61); das
Manifest listet die gefundenen Typen, damit es beim ersten Lauf geprüft ist.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import entsoe_api as ea  # noqa: E402

OUT = ea.REPO_ROOT / "data" / "training" / "entsoe"
SERIES = {
    "day_DE_LU": ("A01", "DE_LU", "Variable 2: Day-Ahead-Lastprognose DE-LU"),
    "day_FR": ("A01", "FR", "Variable 3: Day-Ahead-Lastprognose FR"),
    "day_NL": ("A01", "NL", "Variable 3: Day-Ahead-Lastprognose NL"),
    "day_AT": ("A01", "AT", "Variable 3: Day-Ahead-Lastprognose AT"),
    "week_DE_LU": ("A31", "DE_LU", "Variable 4: Wochen-Lastprognose DE-LU (Min/Max je Tag)"),
}

NOTES = {
    "week_DE_LU": "Liefertag in Spalte delivery_day (Tageswerte nach der Zeitumstellung stehen um 23:00 "
                  "Ortszeit des Vortags). 23.-29.03.2026 fehlt bei ENTSO-E (auch nach --refresh am 01.12.2026); "
                  "Cut-offs D-3 bis D-1 09:00 lassen diese Liefertage im Training weg.",
}


def fetch_series(name: str, start_day: str, end_day: str, refresh: bool) -> pd.DataFrame:
    process, area, _ = SERIES[name]
    raw_dir = OUT / "raw" / f"A65_{process}_{area}"
    a, b = ea.utc_bounds(start_day, end_day)
    recent = datetime.now(timezone.utc) - pd.Timedelta(days=3)
    frames = []
    for tag, ca, cb, full in ea.month_chunks(a, b):
        path = raw_dir / f"{tag}.xml.gz"
        if path.exists() and full and cb < recent and not refresh:
            text = gzip.open(path, "rt", encoding="utf-8").read()
            text = None if text.startswith("<!--") else text
        else:
            print(f"[{name}] lade {tag}", flush=True)
            text = ea.get_xml({
                "documentType": "A65",
                "processType": process,
                "outBiddingZone_Domain": ea.AREAS[area],
                **ea.fmt_period(ca, cb),
            })
            ea.archive_xml(text, path)
        frames.append(ea.parse_timeseries(text, "quantity"))
    df = pd.concat(frames, ignore_index=True)
    if df.empty:
        return df
    df = df[(df.timestamp_utc >= a) & (df.timestamp_utc < b)]
    df = df.drop_duplicates(["timestamp_utc", "resolution_min", "business_type"], keep="last")
    df = df.sort_values(["timestamp_utc", "business_type", "resolution_min"]).reset_index(drop=True)
    df.insert(1, "timestamp_berlin", df.timestamp_utc.dt.tz_convert("Europe/Berlin"))
    df.insert(2, "delivery_day", delivery_day(df))
    return df.rename(columns={"value": "load_mw"})


def delivery_day(df: pd.DataFrame) -> pd.Series:
    """Liefertag (Berlin). Tageswerte (P1D) der Wochenprognose beginnen in den Wochen nach der
    Zeitumstellung um 23:00 statt 00:00 Ortszeit (feste UTC-Tagesgrenze); sie gehören zur
    nächstgelegenen Mitternacht, also zum Folgetag. Viertelstundenwerte: Kalendertag."""
    local = df.timestamp_berlin.dt.tz_localize(None)
    nearest = (local + pd.Timedelta(hours=12)).dt.normalize()
    return nearest.where(df.resolution_min >= 1440, local.dt.normalize()).dt.strftime("%Y-%m-%d")


def coverage(df: pd.DataFrame, start_day: str, end_day: str) -> dict:
    """Je Liefertag und Typ: Anzahl Werte gegen die erwartete Slotzahl."""
    days = pd.date_range(start_day, end_day, freq="D", tz="Europe/Berlin")
    if df.empty:
        return {"days_requested": len(days), "days_missing": [d.date().isoformat() for d in days],
                "days_incomplete": [], "types": {}}
    local_day = df["delivery_day"] if "delivery_day" in df else df.timestamp_berlin.dt.date.astype(str)
    missing, incomplete = [], []
    for d in days:
        sub = df[local_day == d.date().isoformat()]
        if sub.empty:
            missing.append(d.date().isoformat())
            continue
        nxt = (d.tz_localize(None) + pd.Timedelta(days=1)).tz_localize("Europe/Berlin")
        minutes = int((nxt - d) / pd.Timedelta(minutes=1))
        for (btype, res), g in sub.groupby(["business_type", "resolution_min"]):
            expected = max(1, minutes // int(res))
            if len(g) != expected:
                incomplete.append({"day": d.date().isoformat(), "business_type": btype,
                                   "resolution_min": int(res), "n": len(g), "expected": expected})
    types = {
        f"{bt}/{int(res)}min": {"first": str(g.timestamp_berlin.min()), "last": str(g.timestamp_berlin.max()), "n": len(g)}
        for (bt, res), g in df.groupby(["business_type", "resolution_min"])
    }
    return {"days_requested": len(days), "days_missing": missing, "days_incomplete": incomplete, "types": types}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    tomorrow = (pd.Timestamp.now(tz="Europe/Berlin") + pd.Timedelta(days=1)).date().isoformat()
    p.add_argument("--start", default="2025-10-01", help="erster Liefertag (Berlin)")
    p.add_argument("--end", default=tomorrow, help="letzter Liefertag (Berlin), Standard morgen")
    p.add_argument("--only", choices=list(SERIES))
    p.add_argument("--refresh", action="store_true")
    args = p.parse_args()

    manifest_path = OUT / "manifest_load.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for name in [args.only] if args.only else SERIES:
        process, area, label = SERIES[name]
        try:
            df = fetch_series(name, args.start, args.end, args.refresh)
        except Exception as exc:  # noqa: BLE001 - eine Reihe darf die anderen nicht stoppen
            print(f"[{name}] FEHLER: {exc}")
            manifest[name] = {"variable": label, "error": str(exc)[:500]}
            continue
        out = OUT / f"load_{name}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)
        cov = coverage(df, args.start, args.end)
        manifest[name] = {
            "variable": label,
            "source": f"ENTSO-E REST API, documentType=A65, processType={process}, "
                      f"outBiddingZone_Domain={area} ({ea.AREAS[area]})",
            "file": str(out.relative_to(ea.REPO_ROOT)),
            "delivery_days": [args.start, args.end],
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "rows": len(df),
            **cov,
            **({"note": NOTES[name]} if name in NOTES else {}),
        }
        print(f"[{name}] {len(df)} Werte → {out.relative_to(ea.REPO_ROOT)}")
        print(f"  Typen/Auflösung: {', '.join(cov['types']) or '-'}")
        print(f"  fehlende Tage {len(cov['days_missing'])}, unvollständige Tag/Typ-Kombinationen {len(cov['days_incomplete'])}")
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"Manifest: {manifest_path.relative_to(ea.REPO_ROOT)}")


if __name__ == "__main__":
    main()
