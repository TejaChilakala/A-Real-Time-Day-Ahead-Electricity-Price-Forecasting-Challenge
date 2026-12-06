"""Variable 16c: IFS-Ensemble (enfo, 00 UTC, 0,25°) aus dem Google-Spiegel als Flächenmittel je Mitglied.

Je Lauf werden für die 50 gestörten Mitglieder (type pf) die Felder 100u, 100v, ssrd und 2t
der Schritte 48–96 h (alle 6 h) per Byte-Bereich geladen, im Speicher auf den Ausschnitt
46–57° N / 3–17° O zugeschnitten und sofort zu Regionsmitteln verdichtet
(scripts/data/regions.py: Eisers Cluster c1/c5/c25 sowie Offshore N1, N2, N3, O,
leistungsgewichtet an den Parkstandorten). Gitterfelder werden nicht gespeichert.

    wind100 = Mittel über die Region von sqrt(100u² + 100v²)  [m/s]  (Betrag je Zelle vor dem Mitteln)
    ssrd    = Mittel über die Region, seit Laufstart aufsummiert [J/m²]
    t2m     = Mittel über die Region [K]; für Temperatur die Regionen pop_c1/c5/c25 (bevölkerungsgewichtet)

Die Streuung (Standardabweichung über die Mitglieder) wird erst bei der Merkmalsbildung berechnet.

Aufruf (aus dem Repo-Wurzelverzeichnis):
    python scripts/data/fetch_ifs_ens_google.py                          # 2025-10-01 bis heute
    python scripts/data/fetch_ifs_ens_google.py --start 2026-06-19 --runs-parallel 2 --fields-parallel 12
    python scripts/data/fetch_ifs_ens_google.py --start 2026-02-01 --end 2026-02-01 --members 2 --steps 48   # Test

Ablage: <out>/JJJJ/JJJJMMTT00.nc (Dimensionen region × member × step) und <out>/region_weights.csv.
Fertige Läufe werden übersprungen; Abbruch jederzeit möglich.
"""

from __future__ import annotations

import argparse
import json
import os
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
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_ifs_google as oper  # noqa: E402  (gleiche Spiegel, HTTP-Wiederholung, Ausschnitt)
import regions  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO / "data" / "training" / "ifs_enfo_regions"
PARAMS = ("100u", "100v", "ssrd", "2t")
DEFAULT_STEPS = list(range(48, 97, 6))


def _base(mirror: str, run: pd.Timestamp, step: int) -> str:
    d = run.strftime("%Y%m%d")
    return f"{oper.MIRRORS[mirror]}/{d}/00z/ifs/0p25/enfo/{d}000000-{step}h-enfo-ef"


def _crop(msg: bytes):
    # eccodes is not thread-safe: decode one message at a time (lock shared with fetch_ifs_google), download stays parallel
    with oper.ECCODES_LOCK:
        h = eccodes.codes_new_from_message(msg)
        try:
            ni, nj = eccodes.codes_get(h, "Ni"), eccodes.codes_get(h, "Nj")
            vals = eccodes.codes_get_values(h).reshape(nj, ni)
            la = np.linspace(eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees"),
                             eccodes.codes_get(h, "latitudeOfLastGridPointInDegrees"), nj)
            lo = (np.arange(ni) * eccodes.codes_get(h, "iDirectionIncrementInDegrees")
                  + eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees"))
            number = eccodes.codes_get(h, "number")
        finally:
            eccodes.codes_release(h)
    lo = np.where(lo >= 180, lo - 360, lo)
    mi = (la >= oper.BOX["lat_min"]) & (la <= oper.BOX["lat_max"])
    mj = (lo >= oper.BOX["lon_min"]) & (lo <= oper.BOX["lon_max"])
    order = np.argsort(lo[mj])
    return vals[np.ix_(mi, mj)][:, order], la[mi], lo[mj][order], number


def fetch_run(run: pd.Timestamp, out: Path, steps: list[int], n_members: int, pool: ThreadPoolExecutor) -> str:
    path = out / run.strftime("%Y") / f"{run:%Y%m%d}00.nc"
    if path.exists():
        return "vorhanden"
    jobs, lastmod = [], {}
    for step in steps:
        mirror, recs = None, None
        for m in oper.MIRRORS:
            r = oper._get(_base(m, run, step) + ".index")
            if r.status_code != 404:
                mirror, recs = m, [json.loads(l) for l in r.text.splitlines() if l.strip()]
                break
        if recs is None:
            return f"fehlt im Spiegel (Schritt {step})"
        sel = [x for x in recs if x["param"] in PARAMS and x.get("type") == "pf"
               and int(x.get("number", 0)) <= n_members]
        jobs += [(step, mirror, x) for x in sel]

    fields, lock = {}, threading.Lock()
    grid = {}

    def load(step, mirror, x):
        url = _base(mirror, run, step) + ".grib2"
        off, length = x["_offset"], x["_length"]
        g = oper._get(url, headers={"Range": f"bytes={off}-{off + length - 1}"})
        if len(g.content) != length:
            raise RuntimeError(f"{url}: Byte-Bereich unvollständig")
        arr, la, lo, number = _crop(g.content)
        with lock:
            fields[(x["param"], int(number), step)] = arr.astype("float64")
            grid.setdefault("lat", la)
            grid.setdefault("lon", lo)
            lm = g.headers.get("Last-Modified")
            if lm:
                t = parsedate_to_datetime(lm)
                lastmod[step] = max(lastmod.get(step, t), t)

    for f in as_completed([pool.submit(load, *j) for j in jobs]):
        f.result()

    members = sorted({k[1] for k in fields})
    W = regions.region_weights(grid["lat"], grid["lon"])
    names = list(W)
    wstack = np.stack([W[n] for n in names])  # region, lat, lon
    wind = np.full((len(names), len(members), len(steps)), np.nan, dtype="float32")
    ssrd = np.full_like(wind, np.nan)
    t2m = np.full_like(wind, np.nan)
    missing = []
    for mi, mem in enumerate(members):
        for si, step in enumerate(steps):
            u, v, s, t = (fields.get((p, mem, step)) for p in PARAMS)
            if u is None or v is None or s is None or t is None:
                missing.append(f"m{mem}/{step}h")
                continue
            wind[:, mi, si] = np.tensordot(wstack, np.hypot(u, v), axes=([1, 2], [0, 1]))
            ssrd[:, mi, si] = np.tensordot(wstack, s, axes=([1, 2], [0, 1]))
            t2m[:, mi, si] = np.tensordot(wstack, t, axes=([1, 2], [0, 1]))
    ds = xr.Dataset(
        {"wind100": (("region", "member", "step"), wind, {"units": "m s-1", "long_name": "Regionsmittel von sqrt(100u²+100v²)"}),
         "ssrd": (("region", "member", "step"), ssrd, {"units": "J m-2", "long_name": "Regionsmittel ssrd, seit Laufstart aufsummiert"}),
         "t2m": (("region", "member", "step"), t2m, {"units": "K", "long_name": "Regionsmittel Temperatur 2 m (pop_* = bevölkerungsgewichtet)"})},
        coords={"region": names, "member": members, "step": steps,
                "time": run.tz_localize(None),
                "valid_time": ("step", [run.tz_localize(None) + pd.Timedelta(hours=s) for s in steps])},
        attrs={"source": "ECMWF Open Data, IFS enfo 0p25, type pf; Google-Spiegel (Fallback AWS)",
               "regions": "scripts/data/regions.py (c1/c5/c25 Eiser-Cluster; Offshore N1,N2,N3,O leistungsgewichtet, Stichtag 30.11.2026)",
               "available_at": json.dumps({str(k): v.astimezone(timezone.utc).isoformat(timespec="seconds") for k, v in sorted(lastmod.items())}),
               "missing_fields": json.dumps(missing),
               "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "licence": "CC BY 4.0, (c) ECMWF; aggregated to regional means"})
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix=".nc", dir=path.parent)
    os.close(fd)
    try:
        ds.to_netcdf(tmp, engine="h5netcdf", encoding={v: {"zlib": True, "complevel": 4} for v in ("wind100", "ssrd", "t2m")})
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    if not (out / "region_weights.csv").exists():
        regions.weights_table(grid["lat"], grid["lon"]).to_csv(out / "region_weights.csv", index=False)
    return f"ok, {len(members)} Mitglieder, {len(jobs)} Felder" + (f", fehlend {len(missing)}" if missing else "")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", default="2025-10-01")
    p.add_argument("--end", default=pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d"))
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--members", type=int, default=50, help="Mitglieder 1..N (Test: 2)")
    p.add_argument("--steps", type=int, nargs="+", default=DEFAULT_STEPS)
    p.add_argument("--runs-parallel", type=int, default=2)
    p.add_argument("--fields-parallel", type=int, default=12)
    a = p.parse_args()
    if not regions.POPULATION_FILE.exists():
        raise SystemExit(f"Bevölkerungsraster fehlt: {regions.POPULATION_FILE} (regions.prepare_population)")
    runs = list(pd.date_range(a.start, a.end, freq="D", tz="UTC"))
    t0 = time.time()
    with ThreadPoolExecutor(a.fields_parallel) as fpool, ThreadPoolExecutor(a.runs_parallel) as rpool:
        futs = {rpool.submit(fetch_run, r, a.out, a.steps, a.members, fpool): r for r in runs}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                msg = f.result()
            except Exception as exc:  # noqa: BLE001
                msg = f"FEHLER {exc}"
            print(f"[{i}/{len(runs)} {time.time() - t0:6.0f}s] {futs[f]:%Y-%m-%d} 00z: {msg}", flush=True)


if __name__ == "__main__":
    main()
