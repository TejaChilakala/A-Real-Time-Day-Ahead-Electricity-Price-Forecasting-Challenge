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
ENERGY_CHARTS = "https://api.energy-charts.info/price"
EXAA_SITE = "https://www.exaa.at/data/trading-results"  # data behind the public page "Aktuelle Handelsergebnisse"


def fillable_gaps(days_missing: list[str], now: pd.Timestamp | None = None) -> list[str]:
    """Missing SDAC delivery days that energy-charts may fill: from the start of the 15-minute market up to and
    including today (Berlin). Today's prices come from yesterday's 12:00 auction and are the d-1 lag of the D-1
    cut-offs; excluding today (bug until 19.12.2026) left those cut-offs without prices when ENTSO-E lacked the day.
    Tomorrow is never filled from here (its auction may not have happened yet)."""
    now = now if now is not None else pd.Timestamp.now(tz="Europe/Berlin")
    tomorrow = now.tz_convert("Europe/Berlin").normalize() + pd.Timedelta(days=1)
    return [d for d in days_missing
            if QH_START <= pd.Timestamp(d).tz_localize("Europe/Berlin") < tomorrow]


def fill_from_energy_charts(df: pd.DataFrame, days: list[str]) -> pd.DataFrame:
    """SDAC-Tage, die bei ENTSO-E fehlen, aus energy-charts.info (Fraunhofer ISE, Daten SMARD/BNetzA,
    CC BY 4.0) ergänzen. Geprüft am 01.12.2026: 193 gemeinsame Viertelstunden um den 21.11.2026
    stimmen mit ENTSO-E exakt überein. Ergänzte Zeilen haben source="energy-charts"."""
    import requests

    raw_dir = OUT / "raw" / "energy_charts_sdac"
    rows = []
    for day in days:
        a = pd.Timestamp(day).tz_localize("Europe/Berlin")
        b = (pd.Timestamp(day) + pd.Timedelta(days=1)).tz_localize("Europe/Berlin")
        path = raw_dir / f"{day}.json.gz"
        expected = int((b - a) / pd.Timedelta(minutes=15))  # 92/96/100 quarter hours (DST days)
        cached = path.exists()
        if cached:
            doc = json.loads(gzip.decompress(path.read_bytes()))
        else:
            try:
                r = requests.get(ENERGY_CHARTS, params={"bzn": "DE-LU", "start": a.isoformat(), "end": b.isoformat()},
                                 timeout=60)
                r.raise_for_status()
                doc = r.json()
            except Exception as e:  # fallback source only: never let it break the ENTSO-E fetch
                print(f"  WARNUNG: energy-charts für {day} nicht abrufbar: {e}", flush=True)
                continue
        ts = pd.to_datetime(doc["unix_seconds"], unit="s", utc=True)
        part = pd.DataFrame({"timestamp_utc": ts, "price_eur_mwh": doc["price"]})
        part = part[(part.timestamp_utc >= a) & (part.timestamp_utc < b) & part.price_eur_mwh.notna()]
        if len(part) != expected:
            # incomplete day: neither cached (a partial answer must not stick forever) nor used
            print(f"  WARNUNG: energy-charts für {day} unvollständig ({len(part)}/{expected}), nicht ergänzt", flush=True)
            continue
        if not cached:
            raw_dir.mkdir(parents=True, exist_ok=True)
            path.write_bytes(gzip.compress(json.dumps(doc).encode()))
        rows.append(part)
    if not rows:
        return df
    add = pd.concat(rows, ignore_index=True)
    add.insert(1, "timestamp_berlin", add.timestamp_utc.dt.tz_convert("Europe/Berlin"))
    add["resolution_min"], add["sequence"], add["business_type"], add["source"] = 15, 1, "A62", "energy-charts"
    out = pd.concat([df.assign(source=df.get("source", "entsoe")), add], ignore_index=True)
    return out.sort_values(["timestamp_utc", "resolution_min"]).reset_index(drop=True)


def exaa_site_path(day: str) -> Path:
    return OUT / "raw" / "exaa_site" / f"{day}.json.gz"


def parse_exaa_site(doc, day: str) -> list[float] | None:
    """The 96 quarter-hour prices (EUR/MWh, CET) of one delivery day, or None if the answer is not complete and plausible:
    products Q01_1 ... Q24_4 in order, auction before the delivery day. Clock-change days are not supported."""
    if not isinstance(doc, dict) or not str(doc.get("auction_day") or "") or not str(doc["auction_day"]) < day:
        return None
    q = (doc.get("data") or {}).get("q") or []
    if [x.get("Product") for x in q] != [f"Q{h:02d}_{i}" for h in range(1, 25) for i in range(1, 5)]:
        return None
    try:
        prices = [float(x["Price"]) for x in q]
    except (TypeError, ValueError, KeyError):
        return None
    a, b = (pd.Timestamp(day) + pd.Timedelta(days=k) for k in (0, 1))
    hours = (b.tz_localize("Europe/Berlin") - a.tz_localize("Europe/Berlin")) / pd.Timedelta(hours=1)
    return prices if hours == 24 and all(abs(x) <= 10000 for x in prices) else None


def cache_exaa_site() -> None:
    """Store the EXAA prices (10:15 auction, Germany) of every delivery day the EXAA site currently offers.

    The site only shows the latest delivery days, so they are kept at every fetch, also when ENTSO-E has them: a day missing
    at ENTSO-E (first case 29./30.12.2026) can then be filled later, also as a training row. Only the auction day and
    the 96 prices are stored. A backup source: any error is printed and never breaks the ENTSO-E fetch."""
    import requests

    try:
        r = requests.get(EXAA_SITE, timeout=20)
        r.raise_for_status()
        for day in r.json()["days"]:
            day = pd.Timestamp(day).strftime("%Y-%m-%d")
            path = exaa_site_path(day)
            if path.exists():
                continue
            r = requests.get(EXAA_SITE, params={"delivery_day": day, "market": "DE", "auction": "grey"}, timeout=20)
            r.raise_for_status()
            doc = r.json()
            prices = parse_exaa_site(doc, day)
            if prices is None:
                print(f"  WARNING: exaa.at answer for {day} incomplete, not stored", flush=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(gzip.compress(json.dumps({"auction_day": doc["auction_day"], "q": prices}).encode(), mtime=0))
            print(f"  [exaa] {day} stored from exaa.at (auction {doc['auction_day']})", flush=True)
    except Exception as e:
        print(f"  WARNING: exaa.at not available: {type(e).__name__}: {e}", flush=True)


def exaa_site_rows(day: str) -> pd.DataFrame | None:
    """Stored exaa.at prices of one delivery day in the format of the ENTSO-E series, None if not stored."""
    path = exaa_site_path(day)
    if not path.exists():
        return None
    ts = pd.date_range(pd.Timestamp(day, tz="Europe/Berlin"), periods=96, freq="15min")
    return pd.DataFrame({"timestamp_utc": ts.tz_convert("UTC"), "timestamp_berlin": ts,
                         "price_eur_mwh": json.loads(gzip.decompress(path.read_bytes()))["q"],
                         "resolution_min": 15, "sequence": 2, "business_type": "A62", "source": "exaa.at"})


def fill_from_exaa_site(df: pd.DataFrame, days: list[str]) -> pd.DataFrame:
    """Add EXAA delivery days that are missing at ENTSO-E from the stored exaa.at prices (source="exaa.at")."""
    add = [x for x in map(exaa_site_rows, days) if x is not None]
    if not add:
        return df
    base = [df.assign(source="entsoe")] if len(df) else []
    return pd.concat(base + add, ignore_index=True).sort_values(["timestamp_utc", "resolution_min"]).reset_index(drop=True)


def compare_exaa_site(df: pd.DataFrame, start_day: str, end_day: str) -> dict[str, float]:
    """Largest absolute difference (EUR/MWh) between ENTSO-E and exaa.at per delivery day that both sources have."""
    out = {}
    for d in pd.date_range(start_day, end_day).strftime("%Y-%m-%d"):
        x = exaa_site_rows(d)
        if x is None or df.empty:
            continue
        m = x.merge(df[df.resolution_min == 15], on="timestamp_utc", suffixes=("", "_entsoe"))
        if len(m):
            out[d] = round(float((m.price_eur_mwh - m.price_eur_mwh_entsoe).abs().max()), 4)
    return out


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


def merge_with_stored(path: Path, new: pd.DataFrame, start_day: str, end_day: str) -> tuple[pd.DataFrame, str]:
    """Stored rows outside [start_day, end_day] plus the newly fetched rows; returns (frame, first day)."""
    old = pd.read_csv(path)
    old["timestamp_utc"] = pd.to_datetime(old["timestamp_utc"], utc=True)
    old["timestamp_berlin"] = old["timestamp_utc"].dt.tz_convert("Europe/Berlin")
    a, b = ea.utc_bounds(start_day, end_day)
    keep = old[(old.timestamp_utc < a) | (old.timestamp_utc >= b)]
    new = new.copy()
    if "source" not in new.columns:
        new["source"] = "entsoe"
    df = pd.concat([keep, new], ignore_index=True)
    df["source"] = df["source"].fillna("entsoe")
    df = df.drop_duplicates(["timestamp_utc", "resolution_min"], keep="last")
    df = df.sort_values(["timestamp_utc", "resolution_min"]).reset_index(drop=True)
    first = min(pd.Timestamp(start_day).date(), df.timestamp_berlin.min().date()).isoformat()
    for c in ("resolution_min", "ts_id", "sequence"):  # keep integers integer (NaN rows from energy-charts)
        if c in df.columns:
            df[c] = pd.to_numeric(df[c]).astype("Int64")
    cols = [c for c in old.columns if c in df.columns]
    if "source" not in cols and (df["source"] != "entsoe").any():
        cols.append("source")
    return df[cols], first


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    tomorrow = (pd.Timestamp.now(tz="Europe/Berlin") + pd.Timedelta(days=1)).date().isoformat()
    p.add_argument("--start", default="2025-09-20", help="erster Liefertag (Berlin), Standard 2025-09-20 (d-7-Lags für 01.10.2025)")
    p.add_argument("--end", default=tomorrow, help="letzter Liefertag (Berlin), Standard morgen")
    p.add_argument("--only", choices=list(SERIES), help="nur eine Reihe")
    p.add_argument("--refresh", action="store_true", help="Roh-XML neu laden")
    p.add_argument("--replace", action="store_true",
                   help="overwrite the CSV with the requested range only (default: merge into the stored file)")
    args = p.parse_args()

    manifest_path = OUT / "manifest_prices.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for name in [args.only] if args.only else SERIES:
        df = fetch_series(name, args.start, args.end, args.refresh)
        filled = []
        if name == "sdac":
            gaps = fillable_gaps(coverage(df, args.start, args.end, name)["days_missing"])
            if gaps:
                df = fill_from_energy_charts(df, gaps)
                ec = df[df.get("source", pd.Series("entsoe", index=df.index)) == "energy-charts"]
                filled = sorted(set(ec.timestamp_berlin.astype(str).str[:10]) & set(gaps))
                print(f"  [sdac] bei ENTSO-E fehlend: {gaps}; aus energy-charts ergänzt: {filled}")
        elif name == "exaa":
            cache_exaa_site()
            diff = compare_exaa_site(df, args.start, args.end)
            if diff:
                print(f"  [exaa] max. difference ENTSO-E vs. exaa.at: {diff}")
            gaps = coverage(df, args.start, args.end, name)["days_missing"]
            if gaps:
                df = fill_from_exaa_site(df, gaps)
                filled = [d for d in gaps if exaa_site_path(d).exists()]
                print(f"  [exaa] missing at ENTSO-E: {gaps}; filled from exaa.at: {filled}")
        out = OUT / f"day_ahead_prices_DE_LU_{name}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        start = args.start
        if out.exists() and not args.replace:
            # Merge: keep stored rows outside the requested range, so a short live fetch (e.g. last 10 days)
            # never truncates the training history (bug found 04.12.2026: file was cut to 11 days).
            df, start = merge_with_stored(out, df, args.start, args.end)
        df.to_csv(out, index=False)
        cov = coverage(df, start, args.end, name)
        manifest[name] = {
            "variable": SERIES[name]["label"],
            "source": "ENTSO-E Transparency REST API, documentType=A44, in/out_Domain=DE-LU "
                      f"({ea.AREAS['DE_LU']}), contract_MarketAgreement.type=A01, "
                      f"classificationSequence position={SERIES[name]['sequence']}",
            "file": str(out.relative_to(ea.REPO_ROOT)),
            "delivery_days": [start, args.end],
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "rows": len(df),
            **({"filled_from_energy_charts" if name == "sdac" else "filled_from_exaa_site": filled} if filled else {}),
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
