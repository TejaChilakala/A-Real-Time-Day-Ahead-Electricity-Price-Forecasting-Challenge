"""Live ICON-D2 runs from DWD Open Data, written in the same format as the LSDF extraction.

D-1 cut-offs need the current ICON-D2 run live (07/08 Uhr: 03 UTC, 09 Uhr: 06 UTC in winter), and the training
table keeps growing with the 06 UTC run of every day. The LSDF archive is filled with a delay, so both come from
DWD Open Data, which keeps a run for about 24 h:

    https://opendata.dwd.de/weather/nwp/v1/m/icon-d2/p/<VAR>/r/<YYYY-MM-DDTHH:00>/s/PT<HHH>H<MM>M.grib2

one GRIB2 message per variable and step (native icosahedral grid, deterministic run). Radiation is published
every 15 min, wind, gusts and temperature hourly; this matches the `_new` delivery in the LSDF.
Measured availability (07.12.2026, n = 1, winter): 03 UTC complete 04:06 UTC (05:06 Berlin), 06 UTC complete
07:05 UTC (08:05 Berlin).

The regional aggregation, output path and manifest are those of `extract_lsdf_icon_d2.py` (`write_run`,
`append_manifest`), so the feature build (`pipeline/features/icon_d1.py`) reads LSDF and DWD runs identically.
The `folder` column of the manifest says `dwd-opendata`.

Downloads run in parallel threads; GRIB decoding is serial (eccodes crashed natively on the VM when called from
many threads, 06.12.). A run is only processed when every file of every variable is listed on the server;
otherwise it is reported as `not-yet` and nothing is written, so a later call retries it.

Usage:
    python scripts/data/fetch_icon_d2_dwd.py                       # today's 03 and 06 UTC runs
    python scripts/data/fetch_icon_d2_dwd.py --day 2026-12-07 --hours 03
    python scripts/data/fetch_icon_d2_dwd.py --catch-up             # also yesterday (training 06 UTC)
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_lsdf_icon_d2 as ex  # noqa: E402

BASE = "https://opendata.dwd.de/weather/nwp/v1/m/icon-d2/p"
STEP_RE = re.compile(r'href="PT(\d{3})H(\d{2})M\.grib2"')
RADIATION = ("aswdir_s", "aswdifd_s")
TIMEOUT = 60
# requests instead of urllib (08.12.2026): on the VM every urllib listing call failed at once (0.0 s, all runs
# "not-yet"), while the requests-based fetchers (ENTSO-E, IFS, JAO, gas) work there; errors are now printed.
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "kit-seminar-dayahead (python-requests)"})
LIST_ERRORS: dict = {}


def run_url(var: str, day: pd.Timestamp, hour: str) -> str:
    return f"{BASE}/{var.upper()}/r/{day:%Y-%m-%d}T{hour}%3A00/s/"


def _get(url: str, retries: int = 3) -> bytes:
    for attempt in range(retries):
        try:
            r = SESSION.get(url, timeout=TIMEOUT)
            r.raise_for_status()
            return r.content
        except Exception:  # noqa: BLE001
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def listed_steps(var: str, day: pd.Timestamp, hour: str) -> set[int]:
    """Step minutes listed on the server for one variable and run (empty if the run folder does not exist)."""
    try:
        html = _get(run_url(var, day, hour), retries=2).decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001
        if not isinstance(exc, requests.HTTPError) or exc.response is None or exc.response.status_code != 404:
            LIST_ERRORS[var] = f"{type(exc).__name__}: {str(exc)[:300]}"  # 404 = run folder not (yet) there
        return set()
    return {int(h) * 60 + int(m) for h, m in STEP_RE.findall(html)}


def wanted_steps(var: str, hour: str) -> list[int]:
    """Full hours of the lead window; radiation also every 15 min between the first and the last lead."""
    leads = ex.leads_for(hour)
    if var in RADIATION:
        return list(range(leads[0] * 60, leads[-1] * 60 + 1, 15))
    return [ld * 60 for ld in leads]


def fetch_run(day: str, hour: str, jobs: int = 8, overwrite: bool = False) -> dict:
    kind = ex.KINDS["det"]
    day = pd.Timestamp(day)
    target = ex.OUT / kind.name / f"{day:%Y}" / f"{day:%Y%m%d}_{hour}.parquet"
    rec = {"kind": kind.name, "run": f"{day:%Y%m%d}_{hour}", "folder": "dwd-opendata", "format": "", "grid": "",
           "status": "", "leads": 0, "members": 0, "problems": "", "seconds": 0.0,
           "processed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if target.exists() and not overwrite:
        rec["status"] = "exists"
        return rec
    t0 = time.time()
    want = {v: wanted_steps(v, hour) for v in kind.variables}
    with ThreadPoolExecutor(len(kind.variables)) as pool:
        have = dict(zip(kind.variables, pool.map(lambda v: listed_steps(v, day, hour), kind.variables)))
    missing = {v: len(set(want[v]) - have[v]) for v in kind.variables if set(want[v]) - have[v]}
    if missing:
        errs = f"; listing errors: {dict(LIST_ERRORS)}" if LIST_ERRORS else ""
        LIST_ERRORS.clear()
        rec.update(status="not-yet", problems=f"files missing on server: {missing}{errs}")
        return rec
    jobs_list = [(v, st) for v in kind.variables for st in want[v]]
    urls = [f"{run_url(v, day, hour)}PT{st // 60:03d}H{st % 60:02d}M.grib2" for v, st in jobs_list]
    with ThreadPoolExecutor(jobs) as pool:
        blobs = list(pool.map(_get, urls))
    stamp = f"{day:%Y%m%d}{hour}"
    data: dict = {v: {} for v in kind.variables}
    grids: set = set()
    for (var, st), blob, url in zip(jobs_list, blobs, urls):
        msgs = ex.split_grib(blob)
        if len(msgs) != 1:
            raise RuntimeError(f"{url}: {len(msgs)} GRIB messages, expected 1")
        vals, meta = ex.decode(msgs[0])
        if meta["grid_key"] != "ico" or meta["uuidOfHGrid"] != ex.GRID_UUID \
                or meta["numberOfDataPoints"] != ex.N_CELLS:
            raise RuntimeError(f"{url}: unexpected grid {meta}")
        if f"{meta['dataDate']}{int(meta['dataTime']) // 100:02d}" != stamp or meta["step_min"] != st:
            raise RuntimeError(f"{url}: run/step mismatch {meta}")
        data[var][st] = {0: vals}
        grids.add(meta["grid_key"])
    rec = ex.write_run(kind, day, hour, data, grids, [], {"dwd-v1"}, rec, t0, target)
    rec["processed_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return rec


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--day", default=None, help="run day (UTC), default today")
    ap.add_argument("--hours", default="03,06", help="run hours, comma-separated (default 03,06)")
    ap.add_argument("--catch-up", action="store_true", help="also the previous day (DWD keeps about 24 h)")
    ap.add_argument("--jobs", type=int, default=8, help="parallel downloads (default 8)")
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args()
    today = pd.Timestamp(a.day) if a.day else pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    days = ([today - pd.Timedelta(days=1)] if a.catch_up else []) + [today]
    rows, bad = [], 0
    for d in days:
        for h in [f"{int(x):02d}" for x in a.hours.split(",")]:
            try:
                rec = fetch_run(f"{d:%Y-%m-%d}", h, a.jobs, a.overwrite)
            except Exception as exc:  # noqa: BLE001
                rec = {"kind": "det", "run": f"{d:%Y%m%d}_{h}", "folder": "dwd-opendata", "format": "", "grid": "",
                       "status": "failed", "leads": 0, "members": 0, "problems": f"{type(exc).__name__}: {exc}"[:500],
                       "seconds": 0.0, "processed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            print(f"{rec['run']}: {rec['status']} leads={rec['leads']} {rec['seconds']} s {rec['problems']}",
                  flush=True)
            bad += rec["status"] not in ("ok", "exists")
            if rec["status"] not in ("exists", "not-yet"):
                rows.append(rec)
    ex.append_manifest(rows)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
