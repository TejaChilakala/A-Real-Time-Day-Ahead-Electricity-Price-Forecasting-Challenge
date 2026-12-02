"""Variable 7: Wind 120 m aus einzelnen ICON-D2-Läufen über die Open-Meteo Single-Runs-API.

Je Lauf (03, 06, 09 UTC) eine Anfrage mit allen Punkten:
    25 Punkte = Schwerpunkte der c25-Cluster (Mittel der 0,02°-Punkte eines Clusters)
     4 Punkte = Offshore N1, N2, N3, O (leistungsgewichteter Schwerpunkt der Parks, scripts/data/regions.py)
wind_speed_120m stündlich, 48 h ab Laufstart, in m/s. c5/c1 werden später aus c25 gebildet.

Open-Meteo zählt jeden Punkt als einen Abruf (29 je Lauf). Grenzen: 600/min, 5.000/h, 10.000/Tag.
Das Skript hält Abstand, wartet beim Stundenlimit und beendet sich beim Tageslimit;
am nächsten Tag denselben Befehl erneut starten (fertige Läufe werden übersprungen).
Ältere Läufe gibt es bei Open-Meteo nicht (01.10.2025 fehlt, 02.04.2026 vorhanden); der erste
verfügbare Tag wird beim ersten Start mit wenigen Einzelabrufen gesucht.

Aufruf (aus dem Repo-Wurzelverzeichnis, vom eigenen Rechner wegen des Tageslimits):
    python scripts/data/fetch_openmeteo_icond2.py
    python scripts/data/fetch_openmeteo_icond2.py --start 2026-11-01 --end 2026-11-01   # Kurztest (3 Läufe)

Ablage: data/training/open_meteo/icon_d2_wind120/{points.csv, raw/JJJJMMTT_HH.json.gz,
        wind120_runs.parquet, manifest.json}. Daten: Open-Meteo (CC BY 4.0), Modell DWD ICON-D2.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import regions  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data" / "training" / "open_meteo" / "icon_d2_wind120"
API = "https://single-runs-api.open-meteo.com/v1/forecast"
RUNS = (3, 6, 9)
HOURS = 48
PAUSE_S = 22  # 29 Abrufe je Anfrage → ca. 4.700/h, unter dem Stundenlimit


class DailyLimit(Exception):
    pass


def points() -> pd.DataFrame:
    """25 c25-Schwerpunkte + 4 Offshore-Schwerpunkte (leistungsgewichtet)."""
    c = pd.read_parquet(REPO / "data" / "clustering" / "icon_d2_clustering_c25.parquet")
    land = c.groupby("cluster_id")[["lat", "lon"]].mean().reset_index()
    land["point"] = [f"c25_{int(i):02d}" for i in land.cluster_id]
    farms = pd.DataFrame(regions.OFFSHORE_FARMS, columns=["name", "region", "mw", "lat", "lon"])
    farms = farms.assign(wlat=farms.lat * farms.mw, wlon=farms.lon * farms.mw)
    off = farms.groupby("region")[["wlat", "wlon", "mw"]].sum()
    off = pd.DataFrame({"point": off.index, "lat": off.wlat / off.mw, "lon": off.wlon / off.mw}).reset_index(drop=True)
    return pd.concat([land[["point", "lat", "lon"]], off[["point", "lat", "lon"]]], ignore_index=True).round(4)


def request(run: pd.Timestamp, pts: pd.DataFrame) -> dict | list:
    params = {
        "latitude": ",".join(map(str, pts.lat)), "longitude": ",".join(map(str, pts.lon)),
        "hourly": "wind_speed_120m", "models": "icon_d2", "run": run.strftime("%Y-%m-%dT%H:%M"),
        "forecast_hours": HOURS, "wind_speed_unit": "ms", "timezone": "GMT",
    }
    wait = 10
    for _ in range(6):
        try:
            r = requests.get(API, params=params, timeout=120)
        except requests.RequestException as exc:
            print(f"  {run:%Y-%m-%d %H} UTC: keine Antwort ({type(exc).__name__}), warte {wait} s", flush=True)
            time.sleep(wait)
            wait *= 2
            continue
        doc = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        reason = str(doc.get("reason", "")) if isinstance(doc, dict) else ""
        if "Daily" in reason and "limit" in reason:
            raise DailyLimit(reason)
        if "limit" in reason.lower():  # Minuten- oder Stundenlimit
            now = datetime.now(timezone.utc)
            pause = 65 if "Minutely" in reason else (60 - now.minute) * 60 + 30
            print(f"  {reason} – warte {pause // 60} min", flush=True)
            time.sleep(pause)
            continue
        if r.status_code >= 500:
            print(f"  {run:%Y-%m-%d %H} UTC: HTTP {r.status_code}, warte {wait} s", flush=True)
            time.sleep(wait)
            wait *= 2
            continue
        return doc
    raise RuntimeError(f"{run}: keine Antwort nach 6 Versuchen")


def available(run: pd.Timestamp, pts: pd.DataFrame) -> bool:
    doc = request(run, pts.iloc[:1])
    return not (isinstance(doc, dict) and doc.get("error"))


def find_start(lo: pd.Timestamp, hi: pd.Timestamp, pts: pd.DataFrame) -> pd.Timestamp:
    """Erster Tag mit verfügbarem 03-UTC-Lauf (Binärsuche, je Schritt 1 Abruf)."""
    lo, hi = lo.normalize(), hi.normalize()
    if available(lo + pd.Timedelta(hours=3), pts):
        return lo
    while (hi - lo).days > 1:
        mid = lo + pd.Timedelta(days=(hi - lo).days // 2)
        if available(mid + pd.Timedelta(hours=3), pts):
            hi = mid
        else:
            lo = mid
    return hi


def is_empty(doc: dict | list) -> bool:
    """True, wenn die Antwort keinen einzigen Windwert enthält (Lauf fehlt im Open-Meteo-Archiv)."""
    docs = doc if isinstance(doc, list) else [doc]
    return all(v is None for d in docs for v in d.get("hourly", {}).get("wind_speed_120m", []))


def to_frame(doc: dict | list, run: pd.Timestamp, pts: pd.DataFrame) -> pd.DataFrame:
    """Antwort (eine Liste je Punkt) → lange Tabelle run_utc, point, timestamp_utc, wind_speed_120m."""
    docs = doc if isinstance(doc, list) else [doc]
    rows = []
    for name, d in zip(pts.point, docs):
        h = d["hourly"]
        rows.append(pd.DataFrame({"run_utc": run, "point": name,
                                  "timestamp_utc": pd.to_datetime(h["time"], utc=True),
                                  "wind_speed_120m": h["wind_speed_120m"]}))
    return pd.concat(rows, ignore_index=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", default=None, help="erster Lauftag; Standard: erster verfügbarer Tag (Suche ab 2025-10-01)")
    p.add_argument("--end", default="2026-11-30")
    a = p.parse_args()

    pts = points()
    OUT.mkdir(parents=True, exist_ok=True)
    pts.to_csv(OUT / "points.csv", index=False)
    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    try:
        if a.start:
            start = pd.Timestamp(a.start, tz="UTC")
        elif "first_available_day" in manifest:
            start = pd.Timestamp(manifest["first_available_day"], tz="UTC")
        else:
            start = find_start(pd.Timestamp("2025-10-01", tz="UTC"), pd.Timestamp("2026-04-02", tz="UTC"), pts)
            manifest["first_available_day"] = start.strftime("%Y-%m-%d")
            print(f"erster verfügbarer Tag bei Open-Meteo: {start:%Y-%m-%d}", flush=True)

        runs = [d + pd.Timedelta(hours=h) for d in pd.date_range(start, pd.Timestamp(a.end, tz="UTC"), freq="D") for h in RUNS]
        # Gespeicherte, aber leere Läufe einmal neu anfragen; danach als runs_empty führen.
        empty = set(manifest.get("runs_empty", []))
        retry = []
        for f in sorted((OUT / "raw").glob("*.json.gz")):
            tag = f.name[:11]
            if tag not in empty and tag not in manifest.get("runs_retried", []) \
                    and is_empty(json.loads(gzip.decompress(f.read_bytes()))):
                retry.append(tag)
                f.unlink()
        if retry:
            print(f"leere Läufe, werden einmal neu angefragt: {retry}", flush=True)
            manifest["runs_retried"] = sorted(set(manifest.get("runs_retried", [])) | set(retry))
        todo = [r for r in runs if not (OUT / "raw" / f"{r:%Y%m%d_%H}.json.gz").exists()
                and r.strftime("%Y%m%d_%H") not in manifest.get("runs_not_available", [])]
        print(f"{len(runs)} Läufe {start:%Y-%m-%d} bis {a.end}, davon offen {len(todo)} "
              f"(≈ {len(todo) * len(pts)} Abrufe)", flush=True)
        for i, run in enumerate(todo, 1):
            doc = request(run, pts)
            if isinstance(doc, dict) and doc.get("error"):
                manifest.setdefault("runs_not_available", []).append(run.strftime("%Y%m%d_%H"))
                print(f"[{i}/{len(todo)}] {run:%Y-%m-%d %H} UTC: nicht verfügbar ({doc.get('reason')})", flush=True)
            else:
                path = OUT / "raw" / f"{run:%Y%m%d_%H}.json.gz"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(gzip.compress(json.dumps(doc).encode()))
                tag = run.strftime("%Y%m%d_%H")
                if is_empty(doc):
                    if tag in manifest.get("runs_retried", []):
                        manifest["runs_empty"] = sorted(set(manifest.get("runs_empty", [])) | {tag})
                    else:  # beim nächsten Start einmal neu versuchen
                        path.unlink()
                        manifest["runs_retried"] = sorted(set(manifest.get("runs_retried", [])) | {tag})
                    print(f"[{i}/{len(todo)}] {run:%Y-%m-%d %H} UTC: leer (fehlt im Open-Meteo-Archiv)", flush=True)
                else:
                    print(f"[{i}/{len(todo)}] {run:%Y-%m-%d %H} UTC: ok", flush=True)
            time.sleep(PAUSE_S)
    except DailyLimit as exc:
        print(f"Tageslimit erreicht ({exc}). Morgen denselben Befehl erneut starten.", flush=True)
    finally:
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))

    files = sorted((OUT / "raw").glob("*.json.gz"))
    if files:
        frames = [to_frame(json.loads(gzip.decompress(f.read_bytes())),
                           pd.Timestamp(datetime.strptime(f.name[:11], "%Y%m%d_%H"), tz="UTC"), pts) for f in files]
        df = pd.concat(frames, ignore_index=True)
        df.to_parquet(OUT / "wind120_runs.parquet", index=False, compression="zstd")
        (OUT / "wind120_runs.csv").unlink(missing_ok=True)  # alte, große CSV-Fassung entfernen
        n_nan = int(df.wind_speed_120m.isna().sum())
        manifest.update({
            "source": "Open-Meteo Single-Runs-API (CC BY 4.0), models=icon_d2, hourly=wind_speed_120m",
            "points": f"{len(pts)} (c25-Schwerpunkte + Offshore N1,N2,N3,O), points.csv",
            "runs_utc": list(RUNS), "forecast_hours": HOURS,
            "runs_downloaded": len(files), "rows": len(df), "missing_values": n_nan,
            "note_runs_empty": "Läufe in runs_empty fehlen im Open-Meteo-Archiv (alle Werte leer, Neuversuch erfolglos). "
                               "Merkmalsbildung: nächstälteren der Läufe 03/06/09 UTC nehmen; fehlt 03 UTC, "
                               "Liefertag bei den Cut-offs D-1 07:00/08:00 weglassen.",
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
        print(f"{len(files)} Läufe gespeichert, {len(df)} Zeilen, fehlende Werte {n_nan} → {OUT}", flush=True)


if __name__ == "__main__":
    main()
