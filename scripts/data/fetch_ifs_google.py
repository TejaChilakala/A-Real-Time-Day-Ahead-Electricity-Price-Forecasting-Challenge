"""Variablen 14–16d: ECMWF IFS 00 UTC (oper, 0,25°) aus dem Google-Spiegel für D-2/D-3.

Lädt je Lauf nur die benötigten GRIB-Meldungen per HTTP-Byte-Bereich (Index-Datei),
schneidet sofort auf Deutschland + Puffer + Nord-/Ostsee zu und speichert NetCDF4
im Format von Max' Archiv (eine Datei je Lauf und Variable, Dimensionen
step/latitude/longitude, manifest.json mit Größe, sha256, URL, Last-Modified).

Aufruf (aus dem Repo-Wurzelverzeichnis):
    python scripts/data/fetch_ifs_google.py                       # 2025-10-01 bis heute
    python scripts/data/fetch_ifs_google.py --start 2026-06-19 --end 2026-06-20 --workers 8

Ablage: data/training/ifs_oper/0p25/JJJJ/JJJJMMTT00/<var>.nc + manifest.json
Fertige Läufe (manifest.json vorhanden) werden übersprungen; Abbruch jederzeit möglich.

Variablen (Datei / GRIB-Parameter / Inhalt):
    u100, v100   100u, 100v   Wind 100 m, m/s                          (Variable 14)
    ssrd         ssrd         Globalstrahlung, J/m², seit Laufstart     (Variable 15)
    sd           sd           Schneehöhe, m Wasseräquivalent            (Variable 16; 2025 nicht im Angebot)
    t2m          2t           Temperatur 2 m, K                         (Variable 16b)
    fg10         10fg         max. Böe der letzten 1 h, m/s, bis 90 h   (Variable 16d)
    fg310        10fg3        max. Böe der letzten 3 h, m/s, ab 93 h    (Variable 16d)
Fehlt ein Parameter in einem Schritt, ist das Feld NaN; manifest.json nennt ihn unter "unavailable".

Schritte 45–96 h (3-stündlich) decken D-2 (ca. 46–71 h) und D-3 (ca. 70–95 h) samt
Differenzbildung für ssrd ab.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import eccodes
import numpy as np
import pandas as pd
import requests
import xarray as xr

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data" / "training" / "ifs_oper" / "0p25"
MIRRORS = {
    "google": "https://storage.googleapis.com/ecmwf-open-data",
    "aws": "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com",
}
PARAMS = {"100u": "u100", "100v": "v100", "ssrd": "ssrd", "sd": "sd", "2t": "t2m", "10fg": "fg10", "10fg3": "fg310"}
STEPS = list(range(45, 97, 3))
BOX = {"lat_min": 46.0, "lat_max": 57.0, "lon_min": 3.0, "lon_max": 17.0}
_session = requests.Session()


# eccodes (GRIB decoding, C library) is not thread-safe by default: on the Windows VM the ENS fetch with 12 threads
# died with 0xC0000409 (STATUS_STACK_BUFFER_OVERRUN) in 2 of 3 runs on 06.12.2026, the serial run did not.
# All eccodes calls of this script and of fetch_ifs_ens_google.py go through this lock; HTTP stays parallel.
ECCODES_LOCK = threading.Lock()


def _get(url: str, **kw) -> requests.Response:
    for attempt in range(1, 6):
        try:
            r = _session.get(url, timeout=120, **kw)
            if r.status_code in (200, 206, 404):
                return r
            err = f"HTTP {r.status_code}"
        except requests.RequestException as exc:
            err = str(exc)[:120]
        time.sleep(5 * attempt)
    raise RuntimeError(f"{url}: {err}")


def _base(mirror: str, run: pd.Timestamp, step: int) -> str:
    d = run.strftime("%Y%m%d")
    return f"{MIRRORS[mirror]}/{d}/00z/ifs/0p25/oper/{d}000000-{step}h-oper-fc"


def fetch_step(run: pd.Timestamp, step: int):
    """Returns ({param: cropped 2-D array}, log entries, lat, lon) for one step."""
    for mirror in MIRRORS:
        r = _get(_base(mirror, run, step) + ".index")
        if r.status_code == 404:
            continue
        recs = [json.loads(l) for l in r.text.splitlines() if l.strip()]
        sel = [x for x in recs if x["param"] in PARAMS and x.get("type", "fc") == "fc"]
        fields, log, lat, lon = {}, [], None, None
        for x in sel:
            off, length = x["_offset"], x["_length"]
            url = _base(mirror, run, step) + ".grib2"
            g = _get(url, headers={"Range": f"bytes={off}-{off + length - 1}"})
            if g.status_code == 404 or len(g.content) != length:
                raise RuntimeError(f"{url}: Byte-Bereich unvollständig")
            with ECCODES_LOCK:
                h = eccodes.codes_new_from_message(g.content)
                try:
                    ni, nj = eccodes.codes_get(h, "Ni"), eccodes.codes_get(h, "Nj")
                    vals = eccodes.codes_get_values(h).reshape(nj, ni)
                    la = np.linspace(eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees"),
                                     eccodes.codes_get(h, "latitudeOfLastGridPointInDegrees"), nj)
                    lo = (np.arange(ni) * eccodes.codes_get(h, "iDirectionIncrementInDegrees")
                          + eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees"))
                    units = eccodes.codes_get(h, "units")
                    step_range = eccodes.codes_get(h, "stepRange")
                finally:
                    eccodes.codes_release(h)
            lo = np.where(lo >= 180, lo - 360, lo)
            mi = (la >= BOX["lat_min"]) & (la <= BOX["lat_max"])
            mj = (lo >= BOX["lon_min"]) & (lo <= BOX["lon_max"])
            order = np.argsort(lo[mj])
            fields[x["param"]] = (vals[np.ix_(mi, mj)][:, order].astype("float32"), units, step_range)
            lat, lon = la[mi], lo[mj][order]
            log.append({"step": step, "param": x["param"], "mirror": mirror, "url": url,
                        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "last_modified": g.headers.get("Last-Modified")})
        return fields, log, lat, lon
    return None


def fetch_run(run: pd.Timestamp) -> str:
    run_dir = OUT / run.strftime("%Y") / run.strftime("%Y%m%d%H")
    if (run_dir / "manifest.json").exists():
        return "vorhanden"
    results, logs, lat, lon = {}, [], None, None
    for step in STEPS:
        res = fetch_step(run, step)
        if res is None:
            return f"fehlt im Spiegel (Schritt {step})"
        results[step], log, la, lo = res
        logs += log
        lat, lon = (la, lo) if la is not None else (lat, lon)
    tmp = Path(tempfile.mkdtemp(prefix=".tmp_", dir=OUT))
    try:
        return _write_run(run, run_dir, tmp, results, logs, lat, lon)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)


def _write_run(run, run_dir, tmp, results, logs, lat, lon) -> str:
    manifest = {"format": "c1-compatible", "run": run.strftime("%Y-%m-%dT%H:%MZ"), "resolution": "0p25",
                "box": BOX, "variables": {}, "unavailable": {}, "available_at": {}, "fetch_log": logs}
    for param, name in PARAMS.items():
        data = np.full((len(STEPS), len(lat), len(lon)), np.nan, dtype="float32")
        units, ranges, have = None, [], []
        for i, step in enumerate(STEPS):
            if param in results[step]:
                data[i], units, sr = results[step][param]
                ranges.append(sr)
                have.append(step)
        missing = [s for s in STEPS if s not in have]
        if missing:
            manifest["unavailable"][param] = missing
        if not have:
            continue
        da = xr.DataArray(data, dims=("step", "latitude", "longitude"),
                          coords={"step": STEPS, "latitude": lat, "longitude": lon,
                                  "time": run.tz_localize(None),
                                  "valid_time": ("step", [run.tz_localize(None) + pd.Timedelta(hours=s) for s in STEPS])},
                          name=name, attrs={"GRIB_param": param, "units": units or "",
                                            "steps_available": have, "stepRange": ",".join(ranges)})
        path = tmp / f"{name}.nc"
        da.to_dataset().to_netcdf(path, engine="h5netcdf",
                                  encoding={name: {"zlib": True, "complevel": 4}})
        manifest["variables"][name] = {"file": f"{name}.nc", "param": param, "steps": have,
                                       "bytes": path.stat().st_size,
                                       "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    for step in STEPS:
        lm = [parsedate_to_datetime(x["last_modified"]) for x in logs if x["step"] == step and x["last_modified"]]
        if lm:
            manifest["available_at"][str(step)] = {"time": max(lm).astimezone(timezone.utc).isoformat(timespec="seconds"),
                                                    "basis": "last_modified"}
    (tmp / "manifest.json").write_text(json.dumps(manifest, indent=1))
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    os.replace(tmp, run_dir)
    return "ok" + (f", fehlend: {sorted(manifest['unavailable'])}" if manifest["unavailable"] else "")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", default="2025-10-01")
    p.add_argument("--end", default=pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d"))
    p.add_argument("--workers", type=int, default=6, help="parallele Läufe")
    a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    runs = list(pd.date_range(a.start, a.end, freq="D", tz="UTC"))
    t0, done = time.time(), 0
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(fetch_run, r): r for r in runs}
        for f in as_completed(futs):
            r = futs[f]
            done += 1
            try:
                msg = f.result()
            except Exception as exc:  # noqa: BLE001
                msg = f"FEHLER {exc}"
            print(f"[{done}/{len(runs)} {time.time() - t0:5.0f}s] {r:%Y-%m-%d} 00z: {msg}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
