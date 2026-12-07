"""Regional aggregates of ICON-D2 and ICON-D2-EPS runs from the KIT LSDF archive (run on the KIT VM).

Archive layout (inspected 05/06.12.2026, `inspect_lsdf.py`, `--probe`; README.txt of the archive): one folder per
run `YYYYMMDD_HH` (legacy delivery, until 18.11.2026) or `YYYYMMDD_HH_new` (current DWD v1 delivery, from
17.11.2026; both kept side by side, never merged), one ZIP per model and variable,
`icon-d2__HH__<var>.zip` / `icon-d2-eps__HH__<var>.zip`. Two member formats are read:
    legacy: .../<model>_germany_icosahedral_single-level_YYYYMMDDHH_LLL_2d_<var>.grib2.bz2, one file per lead,
            EPS members as GRIB messages inside; deterministic ZIPs may hold regular-lat-lon files instead
            (then region weights are computed at run time for that grid with the same rules)
    new:    .../<model>_native_YYYYMMDDHH_surface_{det|eNN}_MMMMm_<var>.grib2, one file per member and
            step, step in minutes
Radiation (aswdir_s, aswdifd_s) of the deterministic run is delivered quarter-hourly in both formats (legacy:
several GRIB messages per lead file, e.g. steps 15:00/15:15/15:30/15:45 in the lead-15 file; new: one file per
15-min step); wind, gusts and temperature are hourly. All sub-hourly steps inside the lead window are kept.
Coverage (06.12.2026, `--coverage`): det/eps 00 and 03 UTC from 19.06.2026, 06 UTC from 25.10.2025 (missing
21.01. and 18.06.2026), 09 UTC from 28.07.2025 (missing 21.01.2026), no other gaps.

What is extracted (D-1 weather inputs, variables 8, 9, 12, 13 and optional 11; snow dropped, Teja 05.12.):
    det (icon-d2, runs 03/06/09 UTC):   ws10 (|u,v| 10 m per cell, then regional mean), u_10m, v_10m (regional
                                         means, for Eiser's speed of the mean wind), aswdir_s, aswdifd_s, vmax_10m,
                                         t_2m; 41 regions (c1, c5, c25, N1, N2, N3, O, population-weighted pop_c1/pop_c5)
    eps (icon-d2-eps, runs 00/03/06 UTC): ws10, aswdir_s, aswdifd_s per member; regions c1, c5, N1, N2, N3, O
Radiation is stored as delivered by DWD (mean flux since run start, W/m2); de-accumulation happens in the
feature build. Leads: only those covering the following Berlin delivery day plus one lead before it for the
de-accumulation, i.e. 21-HH .. 47-HH (fits winter and summer time).

Output (one Parquet per run, small enough for git):
    data/training/lsdf_icon_d2/{det,eps}/YYYY/YYYYMMDD_HH.parquet
        columns: lead (hour, floor of the step), step_min (forecast step in minutes), valid_time_utc,
                 member (det: 0), <var>__<region> (float32); rows at :15/:30/:45 carry only the
                 radiation columns, the hourly variables are NaN there
    data/training/lsdf_icon_d2/manifest_runs.csv   one row per processed run (status, leads, members, seconds)
Existing outputs are skipped, so the script can be interrupted and restarted.

Checks per GRIB message: grid uuid and number of points equal the reference grid, dataDate/dataTime equal
the run, forecast step lies in the hour of the lead in the file name (new format: equals the minutes in the file
name). Completeness is judged on the full-hour steps; a run with a missing lead is written with status
`incomplete` (missing leads listed); the feature build falls back to the next older run.

Usage (VM, PowerShell, repo folder; use the venv Python, plain `python` is 3.15 without packages):
    .venv\\Scripts\\python.exe scripts\\data\\extract_lsdf_icon_d2.py --probe
    .venv\\Scripts\\python.exe scripts\\data\\extract_lsdf_icon_d2.py --start 2026-06-19 --jobs 1
"""

from __future__ import annotations

import argparse
import bz2
import collections
import json
import os
import re
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
DEFAULT_ROOT = r"\\os.lsdf.kit.edu\kit\iip\projects\energy\climateData\icon_by_Max_Kleinebrahm"
OUT = REPO / "data" / "training" / "lsdf_icon_d2"
WEIGHTS = REPO / "data" / "training" / "regions" / "icon_d2_region_weights.csv.gz"
GRID_UUID = "c6b12daa91ad64045b26c1b6452a2a20"
N_CELLS = 542040
FIRST_DAY = "2026-06-19"
VERBOSE = False            # per-variable timing (set by --probe)
SKIP_COVERAGE = False   # from here all ICON-D2 runs are in the LSDF


@dataclass(frozen=True)
class Kind:
    name: str            # det | eps
    model: str           # file prefix in the archive
    hours: tuple
    variables: tuple     # archive variable names
    region_prefixes: tuple
    keep_uv: bool = False  # also store regional means of u and v (Eiser computes speed from mean u/v)


KINDS = {
    "det": Kind("det", "icon-d2", ("03", "06", "09"),
                ("u_10m", "v_10m", "aswdir_s", "aswdifd_s", "vmax_10m", "t_2m"),
                ("c1_", "c5_", "c25_", "N1", "N2", "N3", "O", "pop_c1_", "pop_c5_"), keep_uv=True),
    "eps": Kind("eps", "icon-d2-eps", ("00", "03", "06"),
                ("u_10m", "v_10m", "aswdir_s", "aswdifd_s"),
                ("c1_", "c5_", "N1", "N2", "N3", "O")),
}
# Legacy delivery (folders without _new, until 18.11.2026): one bz2 file per lead, all EPS members inside;
# the deterministic ZIPs may also hold regular-lat-lon files (Eiser reads those).
MEMBER_RE = re.compile(r"_(\d{10})_(\d{3})_2d_([a-z0-9_]+)\.grib2(?:\.bz2)?$", re.IGNORECASE)
# Current delivery (_new folders, DWD v1 since 17.11.2026): one file per member and lead, lead in minutes,
# e.g. icon-d2-eps_native_2026120615_surface_e01_0060m_aswdifd_s.grib2,
#      icon-d2_native_2026120606_surface_det_0915m_aswdir_s.grib2
NEW_RE = re.compile(r"_native_(\d{10})_[a-z0-9-]+?(?:_(?:e(\d{2})|det))?_(\d{4})m_([a-z0-9_]+)\.grib2(?:\.bz2)?$",
                    re.IGNORECASE)


def leads_for(hour: str) -> list[int]:
    h = int(hour)
    return list(range(max(0, 21 - h), min(48, 47 - h) + 1))


# ----------------------------------------------------------------------------- weights
_MATRIX_CACHE: dict = {}
_GRID_WEIGHTS: dict = {}


def _weights_for(grid_key) -> pd.DataFrame:
    """Weight table (region, cell, weight) for the reference icosahedral grid or a regular grid."""
    if grid_key == "ico":
        return pd.read_csv(WEIGHTS)
    if grid_key not in _GRID_WEIGHTS:
        sys.path.insert(0, str(REPO / "scripts" / "data"))
        from icon_d2_regions import compute_weights  # same rules as for the icosahedral grid

        _, lat, lon = grid_key
        _GRID_WEIGHTS[grid_key] = compute_weights(np.asarray(lat), np.asarray(lon))
    return _GRID_WEIGHTS[grid_key]


def region_matrix(prefixes: tuple, grid_key="ico", n_cells: int = N_CELLS):
    """Sparse (n_regions x n_cells) matrix; row r @ values = weighted regional mean."""
    key = (prefixes, grid_key if grid_key == "ico" else grid_key[0])
    if key in _MATRIX_CACHE:
        return _MATRIX_CACHE[key]
    from scipy.sparse import csr_matrix

    w = _weights_for(grid_key)
    keep = w.region.map(lambda r: any(r == p or (p.endswith("_") and r.startswith(p)) for p in prefixes))
    w = w[keep]
    regions = sorted(w.region.unique())
    row = w.region.map({r: i for i, r in enumerate(regions)}).to_numpy()
    m = csr_matrix((w.weight.to_numpy(), (row, w.cell.to_numpy())), shape=(len(regions), n_cells))
    _MATRIX_CACHE[key] = (m, regions)
    return m, regions


# ----------------------------------------------------------------------------- GRIB
def split_grib(buf: bytes) -> list[bytes]:
    """Split concatenated GRIB2 messages (total length in section 0, bytes 8-15)."""
    out, pos = [], 0
    while True:
        pos = buf.find(b"GRIB", pos)
        if pos < 0:
            return out
        length = int.from_bytes(buf[pos + 8:pos + 16], "big")
        out.append(buf[pos:pos + length])
        pos += length


def _step_minutes(end_step: str, unit_code) -> int:
    """endStep as minutes. eccodes appends a unit when the step is not a whole number of stepUnits ('900m');
    a bare number is in stepUnits (GRIB2 code table 4.4: 0 minute, 1 hour; eccodes default hour)."""
    m = re.fullmatch(r"(-?\d+)([a-zA-Z]*)", end_step.strip())
    if not m:
        raise ValueError(f"cannot parse endStep {end_step!r}")
    value, unit = int(m.group(1)), m.group(2).lower()
    if unit == "m" or (unit == "" and unit_code == 0):
        return value
    if unit in ("h", "") :
        return value * 60
    if unit == "s":
        return value // 60
    raise ValueError(f"unknown step unit in {end_step!r}")


def decode(msg: bytes) -> tuple[np.ndarray, dict]:
    import eccodes

    h = eccodes.codes_new_from_message(msg)
    try:
        g = lambda k: eccodes.codes_get(h, k) if eccodes.codes_is_defined(h, k) else None  # noqa: E731
        meta = {"gridType": g("gridType"), "uuidOfHGrid": g("uuidOfHGrid"),
                "numberOfDataPoints": g("numberOfDataPoints"), "dataDate": g("dataDate"), "dataTime": g("dataTime")}
        meta["step_min"] = _step_minutes(str(eccodes.codes_get(h, "endStep", str)), g("stepUnits"))
        meta["member"] = int(g("perturbationNumber")) if g("perturbationNumber") is not None else None
        if meta["gridType"] == "regular_ll":
            sig = (g("Ni"), g("Nj"), g("latitudeOfFirstGridPointInDegrees"), g("longitudeOfFirstGridPointInDegrees"))
            if sig not in _GRID_WEIGHTS and ("coords", sig) not in _GRID_WEIGHTS:
                _GRID_WEIGHTS[("coords", sig)] = (tuple(eccodes.codes_get_array(h, "latitudes")),
                                                  tuple(eccodes.codes_get_array(h, "longitudes")))
            meta["grid_key"] = ("regular", sig)
        else:
            meta["grid_key"] = "ico"
        vals = eccodes.codes_get_values(h)
    finally:
        eccodes.codes_release(h)
    return vals, meta


def grid_key_full(key):
    """Expand ('regular', sig) to ('regular-<sig>', lat, lon) for _weights_for."""
    if key == "ico":
        return "ico"
    lat, lon = _GRID_WEIGHTS[("coords", key[1])]
    return (f"regular-{key[1]}", lat, lon)


# ----------------------------------------------------------------------------- archive
def run_folders(root: Path, day: pd.Timestamp, hour: str) -> list[Path]:
    base = f"{day:%Y%m%d}_{hour}"
    return [p for p in (root / base, root / f"{base}_new") if p.is_dir()]


def zip_for(folder: Path, kind: Kind, hour: str, var: str) -> Path | None:
    p = folder / f"{kind.model}__{hour}__{var}.zip"
    return p if p.exists() else None


def pick_folder(root: Path, day, hour, kind: Kind) -> Path | None:
    """First folder (plain before _new) that holds a ZIP for every variable."""
    for f in run_folders(root, day, hour):
        if all(zip_for(f, kind, hour, v) for v in kind.variables):
            return f
    return None


def list_members(names: list[str], run_stamp: str) -> tuple[dict, str]:
    """{lead_hour: [(name, member_from_name, step_min_from_name)]} for one ZIP, preferring the icosahedral files;
    plus the format. New-format files of sub-hourly steps are grouped under the hour they fall in (floor);
    legacy files carry no minutes in the name (None), their sub-hourly steps are GRIB messages inside."""
    new_fmt, ico, reg = {}, {}, {}
    for name in names:
        m = NEW_RE.search(name)
        if m:
            if m.group(1) == run_stamp:
                mem = int(m.group(2)) if m.group(2) else None
                minutes = int(m.group(3))
                new_fmt.setdefault(minutes // 60, []).append((name, mem, minutes))
            continue
        m = MEMBER_RE.search(name)
        if m and m.group(1) == run_stamp:
            target = reg if "regular-lat-lon" in name.lower() else ico
            target.setdefault(int(m.group(2)), []).append((name, None, None))
    if new_fmt:
        return new_fmt, "new"
    if ico:
        return ico, "legacy-ico"
    return reg, "legacy-regular"


def read_variable(zpath: Path, run_stamp: str, leads: list[int]) -> tuple[dict, list[str], str, object]:
    """{step_min: {member: values}} for the steps in the window of the requested leads (full hours and sub-hourly
    steps from the first to the last lead), problems, file format and grid key."""
    out: dict = {}
    problems: list[str] = []
    grid = None
    with zipfile.ZipFile(zpath) as zf:
        members, fmt = list_members(zf.namelist(), run_stamp)
        for lead in leads:
            if lead not in members:
                problems.append(f"{zpath.name}: lead {lead} missing")
                continue
            for name, mem_name, min_name in members[lead]:
                if min_name is not None and min_name > leads[-1] * 60:
                    continue
                raw = zf.read(name)
                if name.endswith(".bz2"):
                    raw = bz2.decompress(raw)
                for msg in split_grib(raw):
                    vals, meta = decode(msg)
                    if meta["grid_key"] == "ico" and (meta["uuidOfHGrid"] != GRID_UUID
                                                      or meta["numberOfDataPoints"] != N_CELLS):
                        raise RuntimeError(f"{zpath.name} lead {lead}: unexpected grid {meta}")
                    step = meta["step_min"]
                    if f"{meta['dataDate']}{int(meta['dataTime']) // 100:02d}" != run_stamp \
                            or (min_name is not None and step != min_name) \
                            or (min_name is None and step // 60 != lead):
                        raise RuntimeError(f"{zpath.name} lead {lead}: run/step mismatch {meta}")
                    if step > leads[-1] * 60:
                        continue
                    if grid is not None and meta["grid_key"] != grid:
                        raise RuntimeError(f"{zpath.name}: mixed grids {grid} / {meta['grid_key']}")
                    grid = meta["grid_key"]
                    mem = meta["member"] if meta["member"] is not None else (mem_name or 0)
                    out.setdefault(step, {})[mem] = vals
    return out, problems, fmt, grid


def process_run(root: str, kind_name: str, day: str, hour: str, overwrite: bool = False) -> dict:
    kind = KINDS[kind_name]
    day = pd.Timestamp(day)
    target = OUT / kind.name / f"{day:%Y}" / f"{day:%Y%m%d}_{hour}.parquet"
    rec = {"kind": kind.name, "run": f"{day:%Y%m%d}_{hour}", "folder": "", "format": "", "grid": "",
           "status": "", "leads": 0,
           "members": 0, "problems": "", "seconds": 0.0,
           "processed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if target.exists() and not overwrite:
        rec["status"] = "exists"
        return rec
    t0 = time.time()
    folder = pick_folder(Path(root), day, hour, kind)
    if folder is None:
        rec["status"] = "missing"
        return rec
    rec["folder"] = folder.name
    stamp = f"{day:%Y%m%d}{hour}"
    leads = leads_for(hour)
    data, problems, fmts, grids = {}, [], set(), set()
    for var in kind.variables:
        tv = time.time()
        zp = zip_for(folder, kind, hour, var)
        data[var], p, fmt, grid = read_variable(zp, stamp, leads)
        if VERBOSE:
            n_msg = sum(len(v) for v in data[var].values())
            n_hours = sum(1 for st in data[var] if st % 60 == 0)
            print(f"    {kind.name} {day:%Y-%m-%d} {hour} {var:9s}: {fmt}, {n_hours} leads, "
                  f"{len(data[var])} steps, {n_msg} fields, "
                  f"{time.time() - tv:5.1f} s", flush=True)
        problems += p
        fmts.add(fmt)
        grids.add(grid)
    return write_run(kind, day, hour, data, grids, problems, fmts, rec, t0, target)


def write_run(kind: Kind, day: pd.Timestamp, hour: str, data: dict, grids: set, problems: list, fmts: set,
              rec: dict, t0: float, target: Path) -> dict:
    """Regional means of {var: {step_min: {member: values}}} -> one Parquet per run; also used by the live DWD
    fetch (scripts/data/fetch_icon_d2_dwd.py), so archive and live runs share one format."""
    leads = leads_for(hour)
    folder_name = rec["folder"]
    grids = set(grids)
    grids.discard(None)
    if len(grids) > 1:
        raise RuntimeError(f"{folder_name}: variables on different grids {grids}")
    grid = grids.pop() if grids else "ico"
    n_cells = N_CELLS if grid == "ico" else len(_GRID_WEIGHTS[("coords", grid[1])][0])
    mat, regions = region_matrix(kind.region_prefixes, grid_key_full(grid), n_cells)
    rec["format"] = "+".join(sorted(fmts))
    rec["grid"] = "ico" if grid == "ico" else f"regular{grid[1][:2]}"
    cols: dict[str, list] = {"step": [], "member": []}
    out_vars = ["ws10"] + [v for v in kind.variables if kind.keep_uv or v not in ("u_10m", "v_10m")]
    for v in out_vars:
        for r in regions:
            cols[f"{v}__{r}"] = []
    complete_leads = [ld for ld in leads if all(ld * 60 in data[v] for v in kind.variables)]
    n_members = set()
    nan = np.full(n_cells, np.nan, dtype=np.float32)
    # Full hours: every variable. Sub-hourly steps (radiation only): the variables that have them, NaN otherwise.
    sub_steps = sorted({st for v in kind.variables for st in data[v] if st % 60}
                       & set(range(leads[0] * 60, leads[-1] * 60 + 1)))
    steps = sorted([ld * 60 for ld in complete_leads] + sub_steps)
    for step in steps:
        have = [v for v in kind.variables if step in data[v]]
        mems = sorted(set.intersection(*(set(data[v][step]) for v in have)))
        if step % 60 == 0:
            n_members.add(len(mems))
        for mem in mems:
            cols["step"].append(step)
            cols["member"].append(mem)
            fields = {v: data[v][step][mem] if v in have else nan for v in kind.variables}
            fields["ws10"] = (np.hypot(fields["u_10m"], fields["v_10m"]) if "u_10m" in have and "v_10m" in have
                              else nan)
            for v in out_vars:
                if fields[v] is nan:
                    agg = np.full(len(regions), np.nan)
                else:
                    agg = mat @ fields[v]
                for i, r in enumerate(regions):
                    cols[f"{v}__{r}"].append(agg[i])
    step_s = pd.Series(cols.pop("step"), dtype="int16")
    df = pd.concat([pd.DataFrame({
        "lead": (step_s // 60).astype("int16"),
        "step_min": step_s,
        "valid_time_utc": day.tz_localize("UTC") + pd.Timedelta(hours=int(hour)) + pd.to_timedelta(step_s, unit="m"),
        "member": pd.Series(cols.pop("member"), dtype="int16")}),
        pd.DataFrame({c: np.asarray(v, dtype=np.float32) for c, v in cols.items()})], axis=1)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".parquet.tmp")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, target)
    missing = sorted(set(leads) - set(complete_leads))
    rec.update(status="ok" if not missing else "incomplete", leads=len(complete_leads),
               members=max(n_members) if n_members else 0,
               problems="; ".join(problems + ([f"missing leads {missing}"] if missing else []))[:500],
               seconds=round(time.time() - t0, 1))
    if len(n_members) > 1:
        rec["problems"] = (rec["problems"] + f"; member counts differ {sorted(n_members)}").strip("; ")
    return rec


def safe_process_run(root: str, kind_name: str, day: str, hour: str, overwrite: bool = False) -> dict:
    """process_run that never raises: an unexpected run is recorded as 'failed' and the batch goes on
    (unattended night runs). No file is written for a failed run, so a restart retries it."""
    try:
        return process_run(root, kind_name, day, hour, overwrite)
    except Exception as exc:  # noqa: BLE001
        return {"kind": kind_name, "run": f"{pd.Timestamp(day):%Y%m%d}_{hour}", "folder": "", "format": "",
                "grid": "", "status": "failed", "leads": 0, "members": 0,
                "problems": f"{type(exc).__name__}: {exc}"[:500], "seconds": 0.0,
                "processed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def append_manifest(rows: list[dict]) -> None:
    rows = [r for r in rows if r["status"] != "exists"]
    if not rows:
        return
    path = OUT / "manifest_runs.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, mode="a", header=not path.exists(), index=False)


# ----------------------------------------------------------------------------- probe
def _ranges(days: list) -> str:
    """Compact 'a..b' ranges of consecutive dates."""
    if not days:
        return "-"
    days = sorted(days)
    out, start, prev = [], days[0], days[0]
    for d in days[1:]:
        if (d - prev).days > 1:
            out.append((start, prev))
            start = d
        prev = d
    out.append((start, prev))
    return ", ".join(f"{a:%Y-%m-%d}" if a == b else f"{a:%Y-%m-%d}..{b:%Y-%m-%d}" for a, b in out)


def coverage(root: Path) -> None:
    """Per run hour: days whose folder (plain or _new) holds every ZIP needed for det / eps."""
    t0 = time.time()
    folders = [p for p in root.iterdir() if re.fullmatch(r"\d{8}_\d{2}(_new)?", p.name)]
    ok: dict = {(k, h): set() for k in KINDS for h in [f"{i:02d}" for i in range(0, 24, 3)]}
    for f in folders:
        day, hour = pd.Timestamp(f.name[:8]), f.name[9:11]
        names = {p.name for p in f.iterdir()}
        for k, kind in KINDS.items():
            if all(f"{kind.model}__{hour}__{v}.zip" in names for v in kind.variables):
                ok[(k, hour)].add(day)
    print(f"\n=== Coverage (folders with all ZIPs; listed {len(folders)} folders in {time.time() - t0:.0f} s) ===")
    for (k, hour), days in sorted(ok.items()):
        if not days:
            continue
        span = pd.date_range(min(days), max(days))
        missing = [d for d in span if d not in days]
        print(f"{k} {hour} UTC: {len(days)} days, {min(days):%Y-%m-%d}..{max(days):%Y-%m-%d}, "
              f"missing {len(missing)}: {_ranges(missing)[:400]}")


def probe(root: Path) -> None:
    """One det and one EPS run with timing, plus a look at a `_new` folder; writes outputs as usual."""
    import importlib

    global VERBOSE
    VERBOSE = True

    for mod in ("eccodes", "scipy", "pyarrow"):
        m = importlib.import_module(mod)
        print(f"{mod} {getattr(m, '__version__', 'ok')}")
    news = sorted(p for p in root.iterdir() if p.name.endswith("_new"))
    plain = sorted(p for p in root.iterdir() if re.fullmatch(r"\d{8}_\d{2}", p.name))
    print(f"plain run folders: {len(plain)} ({plain[0].name} .. {plain[-1].name})")
    print(f"_new run folders:  {len(news)} ({news[0].name if news else '-'} .. {news[-1].name if news else '-'})")
    if news:
        last = news[-1]
        files = sorted(p.name for p in last.iterdir())
        print(f"content of {last.name}: {files}")
        z = next((last / f for f in files if f.endswith(".zip")), None)
        if z:
            with zipfile.ZipFile(z) as zf:
                print(f"  {z.name}: {zf.namelist()[:2]} ... {len(zf.namelist())} members")
        js = next((last / f for f in files if f.endswith(".zip.json")), None)
        if js:
            print(f"  {js.name}: {js.read_text()[:600]}")
    if not SKIP_COVERAGE:
        coverage(root)
    readme = root / "README.txt"
    if readme.exists():
        print(f"README.txt: {readme.read_text(errors='replace')[:1500]}")
    for folder in ("20261110_06", "20261205_06_new"):
        for model in ("icon-d2", "icon-d2-eps"):
            z = root / folder / f"{model}__{folder[9:11]}__aswdir_s.zip"
            if z.exists():
                with zipfile.ZipFile(z) as zf:
                    pats = collections.Counter(re.sub(r"\d", "#", n.rsplit("/", 1)[-1]) for n in zf.namelist())
                print(f"{folder}/{z.name}: {sum(pats.values())} members, patterns {dict(pats.most_common(4))}")
    for kind, day, hour in (("det", "2026-11-10", "06"), ("eps", "2026-11-10", "03"),
                            ("det", "2026-12-05", "06"), ("eps", "2026-12-05", "03")):
        try:
            rec = process_run(str(root), kind, day, hour, overwrite=True)
        except Exception as exc:  # noqa: BLE001
            import traceback
            print(f"FAILED {kind} {day} {hour}: {type(exc).__name__}: {exc}")
            traceback.print_exc(limit=3)
            continue
        print(rec)
        f = OUT / kind / day[:4] / f"{day.replace('-', '')}_{hour}.parquet"
        if f.exists():
            df = pd.read_parquet(f)
            print(f"{f.name}: {df.shape}, members {df.member.nunique()}, leads {df.lead.min()}-{df.lead.max()}, "
                  f"steps {df.step_min.nunique()}")
            show = [c for c in df.columns if c.endswith("__c1_00") or c in ("lead", "member")]
            print(df[show].groupby("lead").mean().iloc[::6].round(2).to_string())


# ----------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.getenv("DWD_RAW_ARCHIVE", DEFAULT_ROOT))
    ap.add_argument("--start", default=FIRST_DAY)
    ap.add_argument("--end", default=None, help="last run day (default: yesterday)")
    ap.add_argument("--kinds", default="det,eps")
    ap.add_argument("--jobs", type=int, default=1, help="VM is shared: at most 2")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--skip-coverage", action="store_true", help="probe without the coverage listing")
    ap.add_argument("--coverage", action="store_true", help="only list run coverage per hour (fast)")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--det-hours", default=None, help="det run hours, e.g. 03,06,09 (default: all of KINDS)")
    ap.add_argument("--eps-hours", default=None, help="eps run hours, e.g. 00,03 (default: all of KINDS)")
    args = ap.parse_args()
    root = Path(args.root)
    if args.coverage:
        coverage(root)
        return
    if args.probe:
        global SKIP_COVERAGE
        SKIP_COVERAGE = args.skip_coverage
        probe(root)
        return
    end = pd.Timestamp(args.end) if args.end else pd.Timestamp.now().normalize() - pd.Timedelta(days=1)
    hours = {"det": args.det_hours, "eps": args.eps_hours}
    hours = {k: (tuple(f"{int(x):02d}" for x in v.split(",")) if v else KINDS[k].hours) for k, v in hours.items()}
    for k, hs in hours.items():
        if not set(hs) <= set(KINDS[k].hours):
            raise SystemExit(f"--{k}-hours {hs}: only {KINDS[k].hours} are defined")
    tasks = [(str(root), k, f"{d:%Y-%m-%d}", h, args.overwrite)
             for d in pd.date_range(args.start, end)[::-1]          # newest first
             for k in args.kinds.split(",") for h in hours[k]]
    print(f"{len(tasks)} runs to check, jobs={args.jobs}")
    t0, done, batch = time.time(), 0, []
    with ProcessPoolExecutor(max_workers=max(1, min(args.jobs, 2))) as ex:
        for rec in ex.map(safe_process_run, *zip(*tasks)):
            done += 1
            if rec["status"] != "exists":
                batch.append(rec)
                print(f"[{done}/{len(tasks)} {time.time() - t0:7.0f}s] {rec['kind']} {rec['run']} "
                      f"{rec['status']} leads={rec['leads']} members={rec['members']} {rec['seconds']}s "
                      f"{rec['problems'][:120]}", flush=True)
            if len(batch) >= 10:
                append_manifest(batch)
                batch = []
    append_manifest(batch)
    summary = pd.read_csv(OUT / "manifest_runs.csv") if (OUT / "manifest_runs.csv").exists() else pd.DataFrame()
    if len(summary):
        last = summary.drop_duplicates(["kind", "run"], keep="last")
        print(last.groupby(["kind", "status"]).size().to_string())


if __name__ == "__main__":
    sys.exit(main())
