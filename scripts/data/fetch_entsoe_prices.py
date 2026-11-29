"""Quelle 1 + 5: Day-Ahead-Preise DE-LU (SDAC) und EXAA-Preis DE über ENTSO-E.

Variable 1 (SDAC, sequence 1) und Variable 5 (EXAA 10:15-Auktion, sequence 2)
aus Variablen_je_Cutoff.md. Beide über Dokumenttyp A44 im Gebiet DE-LU,
getrennt nach classificationSequence. Native Auflösung bleibt erhalten
(60 min bis 30.09.2025, 15 min ab 01.10.2025 für SDAC).

Aufruf (aus dem Repo-Wurzelverzeichnis):
    python scripts/data/fetch_entsoe_prices.py                 # 2025-09-20 bis morgen
    python scripts/data/fetch_entsoe_prices.py --start 2025-09-01 --end 2026-11-29

Ablage:
    data/training/entsoe/raw/A44_DE_LU_seq{1,2}/JJJJ-MM.xml.gz   Roh-XML je Liefermonat (Berlin)
    data/training/entsoe/day_ahead_prices_DE_LU_sdac.csv
    data/training/entsoe/day_ahead_prices_DE_LU_exaa.csv
    data/training/entsoe/manifest_prices.json                    Abrufzeit, Abdeckung, Lücken
Vollständige, abgeschlossene Roh-Monate werden aus dem Archiv gelesen
(außer mit --refresh); Teilmonate und die letzten 3 Tage werden neu geladen.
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
    "sdac": {"sequence": "1", "label": "SDAC Day-Ahead (EPEX/Nord Pool), Variable 1"},
    "exaa": {"sequence": "2", "label": "EXAA 10:15-Auktion, Variable 5"},
}
QH_START = pd.Timestamp("2025-10-01", tz="Europe/Berlin")


def fetch_series(name: str, start_day: str, end_day: str, refresh: bool) -> pd.DataFrame:
    seq = SERIES[name]["sequence"]
    raw_dir = OUT / "raw" / f"A44_DE_LU_seq{seq}"
    a, b = ea.utc_bounds(start_day, end_day)
    recent = datetime.now(timezone.utc) - pd.Timedelta(days=3)
    frames = []
    for tag, ca, cb, full in ea.month_chunks(a, b):
        path = raw_dir / f"{tag}.xml.gz"
        # Volle, abgeschlossene Monate aus dem Archiv lesen; Rest immer neu laden.
        if path.exists() and full and cb < recent and not refresh:
            text = gzip.open(path, "rt", encoding="utf-8").read()
            text = None if text.startswith("<!--") else text
        else:
            print(f"[{name}] lade {tag}", flush=True)
            text = ea.get_xml({
                "documentType": "A44",
                "in_Domain": ea.AREAS["DE_LU"],
                "out_Domain": ea.AREAS["DE_LU"],
                "contract_MarketAgreement.type": "A01",
                "classificationSequence_AttributeInstanceComponent.position": seq,
                **ea.fmt_period(ca, cb),
            })
            ea.archive_xml(text, path)
        frames.append(ea.parse_timeseries(text, "price.amount"))
    df = pd.concat(frames, ignore_index=True)
    if df.empty:
        return df
    # Nur angeforderte Liefertage, Duplikate an Chunk-Grenzen entfernen.
    df = df[(df.timestamp_utc >= a) & (df.timestamp_utc < b)]
    df = df.drop_duplicates(["timestamp_utc", "resolution_min"], keep="last")
    df = df.sort_values(["timestamp_utc", "resolution_min"]).reset_index(drop=True)
    df.insert(1, "timestamp_berlin", df.timestamp_utc.dt.tz_convert("Europe/Berlin"))
    return df.rename(columns={"value": "price_eur_mwh"})


def coverage(df: pd.DataFrame, start_day: str, end_day: str, name: str) -> dict:
    """Prüft je Liefertag die Anzahl Werte gegen die erwartete Slotzahl."""
    days = pd.date_range(start_day, end_day, freq="D", tz="Europe/Berlin")
    local_day = df.timestamp_berlin.dt.normalize() if not df.empty else pd.Series(dtype="datetime64[ns, Europe/Berlin]")
    problems, missing = [], []
    for d in days:
        nxt = (d.tz_localize(None) + pd.Timedelta(days=1)).tz_localize("Europe/Berlin")
        hours = int((nxt - d) / pd.Timedelta(hours=1))
        sub = df[local_day == d]
        if sub.empty:
            missing.append(d.date().isoformat())
            continue
        res = 15 if d >= QH_START and name == "sdac" else int(sub.resolution_min.min())
        n = int((sub.resolution_min == res).sum())
        if n != hours * 60 // res:
            problems.append({"day": d.date().isoformat(), "resolution_min": res, "n": n, "expected": hours * 60 // res})
    resolutions = df.groupby("resolution_min").timestamp_berlin.agg(["min", "max", "count"]) if not df.empty else None
    return {
        "days_requested": len(days),
        "days_missing": missing,
        "days_incomplete": problems,
        "resolutions": {} if resolutions is None else {
            str(k): {"first": str(v["min"]), "last": str(v["max"]), "n": int(v["count"])} for k, v in resolutions.iterrows()
        },
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    tomorrow = (pd.Timestamp.now(tz="Europe/Berlin") + pd.Timedelta(days=1)).date().isoformat()
    p.add_argument("--start", default="2025-09-20", help="erster Liefertag (Berlin), Standard 2025-09-20 (d-7-Lags für 01.10.2025)")
    p.add_argument("--end", default=tomorrow, help="letzter Liefertag (Berlin), Standard morgen")
    p.add_argument("--only", choices=list(SERIES), help="nur eine Reihe")
    p.add_argument("--refresh", action="store_true", help="Roh-XML neu laden")
    args = p.parse_args()

    manifest_path = OUT / "manifest_prices.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for name in [args.only] if args.only else SERIES:
        df = fetch_series(name, args.start, args.end, args.refresh)
        out = OUT / f"day_ahead_prices_DE_LU_{name}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)
        cov = coverage(df, args.start, args.end, name)
        manifest[name] = {
            "variable": SERIES[name]["label"],
            "source": "ENTSO-E Transparency REST API, documentType=A44, in/out_Domain=DE-LU "
                      f"({ea.AREAS['DE_LU']}), contract_MarketAgreement.type=A01, "
                      f"classificationSequence position={SERIES[name]['sequence']}",
            "file": str(out.relative_to(ea.REPO_ROOT)),
            "delivery_days": [args.start, args.end],
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "rows": len(df),
            **cov,
        }
        print(f"[{name}] {len(df)} Werte → {out.relative_to(ea.REPO_ROOT)}; "
              f"fehlende Tage {len(cov['days_missing'])}, unvollständige Tage {len(cov['days_incomplete'])}")
        if name == "sdac" and cov["days_missing"]:
            print(f"  WARNUNG: SDAC fehlt an {cov['days_missing'][:10]} …")
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"Manifest: {manifest_path.relative_to(ea.REPO_ROOT)}")


if __name__ == "__main__":
    main()
