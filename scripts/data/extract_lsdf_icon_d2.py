"""Regional aggregates of ICON-D2 and ICON-D2-EPS runs from the KIT LSDF archive (run on the KIT VM).

Archive layout (inspected 05.12.2026, `inspect_lsdf.py`): one folder per run `YYYYMMDD_HH` (from
17.11.2026 also `YYYYMMDD_HH_new`), one ZIP per model and variable, `icon-d2__HH__<var>.zip` and
`icon-d2-eps__HH__<var>.zip`, members `.../<model>_germany_icosahedral_single-level_YYYYMMDDHH_LLL_2d_<var>.grib2.bz2`
(one file per lead hour 000-048, icosahedral grid, EPS members as GRIB messages inside one file).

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
        columns: lead, valid_time_utc, member (det: 0), <var>__<region> (float32)
    data/training/lsdf_icon_d2/manifest_runs.csv   one row per processed run (status, leads, members, seconds)
Existing outputs are skipped, so the script can be interrupted and restarted.

Checks per GRIB message: grid uuid and number of points equal the reference grid, dataDate/dataTime equal
the run, forecast step equals the lead in the file name. A run with a missing lead is written with status
`incomplete` (missing leads listed); the feature build falls back to the next older run.

Usage (VM, PowerShell, repo folder; use the venv Python, plain `python` is 3.15 without packages):
    .venv\\Scripts\\python.exe scripts\\data\\extract_lsdf_icon_d2.py --probe
    .venv\\Scripts\\python.exe scripts\\data\\extract_lsdf_icon_d2.py --start 2026-06-19 --jobs 1
"""

from __future__ import annotations

import argparse
import bz2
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
FIRST_DAY = "2026-06-19"   # from here all ICON-D2 runs are in the LSDF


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
MEMBER_RE = re.compile(r"_(\d{10})_(\d{3})_2d_([a-z0-9_]+)\.grib2\.bz2$", re.IGNORECASE)


def leads_for(hour: str) -> list[int]:
    h = int(hour)
    return list(range(max(0, 21 - h), min(48, 47 - h) + 1))


# ----------------------------------------------------------------------------- weights
_MATRIX_CACHE: dict = {}


def region_matrix(prefixes: tuple):
    """Sparse (n_regions x N_CELLS) matrix; row r @ values = weighted regional mean."""
    if prefixes in _MATRIX_CACHE:
        return _MATRIX_CACHE[prefixes]
    from scipy.sparse import csr_matrix

    w = pd.read_csv(WEIGHTS)
    keep = w.region.map(lambda r: any(r == p or (p.endswith("_") and r.startswith(p)) for p in prefixes))
    w = w[keep]
    regions = sorted(w.region.unique())
    row = w.region.map({r: i for i, r in enumerate(regions)}).to_numpy()
    m = csr_matrix((w.weight.to_numpy(), (row, w.cell.to_numpy())), shape=(len(regions), N_CELLS))
    _MATRIX_CACHE[prefixes] = (m, regions)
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


def decode(msg: bytes) -> tuple[np.ndarray, dict]:
    import eccodes

    h = eccodes.codes_new_from_message(msg)
    try:
        meta = {k: eccodes.codes_get(h, k) for k in ("uuidOfHGrid", "numberOfDataPoints", "dataDate", "dataTime")}
        meta["step"] = int(eccodes.codes_get(h, "endStep"))
        meta["member"] = (int(eccodes.codes_get(h, "perturbationNumber"))
                          if eccodes.codes_is_defined(h, "perturbationNumber") else 0)
        vals = eccodes.codes_get_values(h)
    finally:
        eccodes.codes_release(h)
    return vals, meta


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


def read_variable(zpath: Path, run_stamp: str, leads: list[int]) -> tuple[dict, list[str]]:
    """{lead: {member: values}} for the requested leads, plus a list of problems."""
    out: dict = {}
    problems: list[str] = []
    with zipfile.ZipFile(zpath) as zf:
        members = {}
        for name in zf.namelist():
            m = MEMBER_RE.search(name)
            if m and m.group(1) == run_stamp:
                members[int(m.group(2))] = name
        for lead in leads:
            if lead not in members:
                problems.append(f"{zpath.name}: lead {lead} missing")
                continue
            for msg in split_grib(bz2.decompress(zf.read(members[lead]))):
                vals, meta = decode(msg)
                if meta["uuidOfHGrid"] != GRID_UUID or meta["numberOfDataPoints"] != N_CELLS:
                    raise RuntimeError(f"{zpath.name} lead {lead}: unexpected grid {meta}")
                if f"{meta['dataDate']}{int(meta['dataTime']) // 100:02d}" != run_stamp or meta["step"] != lead:
                    raise RuntimeError(f"{zpath.name} lead {lead}: run/step mismatch {meta}")
                out.setdefault(lead, {})[meta["member"]] = vals
    return out, problems


def process_run(root: str, kind_name: str, day: str, hour: str, overwrite: bool = False) -> dict:
    kind = KINDS[kind_name]
    day = pd.Timestamp(day)
    target = OUT / kind.name / f"{day:%Y}" / f"{day:%Y%m%d}_{hour}.parquet"
    rec = {"kind": kind.name, "run": f"{day:%Y%m%d}_{hour}", "folder": "", "status": "", "leads": 0,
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
    mat, regions = region_matrix(kind.region_prefixes)
    data, problems = {}, []
    for var in kind.variables:
        data[var], p = read_variable(zip_for(folder, kind, hour, var), stamp, leads)
        problems += p
    cols: dict[str, list] = {"lead": [], "member": []}
    out_vars = ["ws10"] + [v for v in kind.variables if kind.keep_uv or v not in ("u_10m", "v_10m")]
    for v in out_vars:
        for r in regions:
            cols[f"{v}__{r}"] = []
    complete_leads = [ld for ld in leads if all(ld in data[v] for v in kind.variables)]
    n_members = set()
    for lead in complete_leads:
        mems = sorted(set.intersection(*(set(data[v][lead]) for v in kind.variables)))
        n_members.add(len(mems))
        for mem in mems:
            cols["lead"].append(lead)
            cols["member"].append(mem)
            fields = {"ws10": np.hypot(data["u_10m"][lead][mem], data["v_10m"][lead][mem])}
            fields.update({v: data[v][lead][mem] for v in out_vars if v != "ws10"})
            for v in out_vars:
                agg = mat @ fields[v]
                for i, r in enumerate(regions):
                    cols[f"{v}__{r}"].append(agg[i])
    lead_s = pd.Series(cols.pop("lead"), dtype="int16")
    df = pd.concat([pd.DataFrame({
        "lead": lead_s,
        "valid_time_utc": day.tz_localize("UTC") + pd.Timedelta(hours=int(hour)) + pd.to_timedelta(lead_s, unit="h"),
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
    coverage(root)
    readme = root / "README.txt"
    if readme.exists():
        print(f"README.txt: {readme.read_text(errors='replace')[:1500]}")
    for kind, day, hour in (("det", "2026-11-10", "06"), ("eps", "2026-11-10", "03")):
        rec = process_run(str(root), kind, day, hour, overwrite=True)
        print(rec)
        f = OUT / kind / day[:4] / f"{day.replace('-', '')}_{hour}.parquet"
        if f.exists():
            df = pd.read_parquet(f)
            print(f"{f.name}: {df.shape}, members {df.member.nunique()}, leads {df.lead.min()}-{df.lead.max()}")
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
    ap.add_argument("--coverage", action="store_true", help="only list run coverage per hour (fast)")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    root = Path(args.root)
    if args.coverage:
        coverage(root)
        return
    if args.probe:
        probe(root)
        return
    end = pd.Timestamp(args.end) if args.end else pd.Timestamp.now().normalize() - pd.Timedelta(days=1)
    tasks = [(str(root), k, f"{d:%Y-%m-%d}", h, args.overwrite)
             for d in pd.date_range(args.start, end)[::-1]          # newest first
             for k in args.kinds.split(",") for h in KINDS[k].hours]
    print(f"{len(tasks)} runs to check, jobs={args.jobs}")
    t0, done, batch = time.time(), 0, []
    with ProcessPoolExecutor(max_workers=max(1, min(args.jobs, 2))) as ex:
        for rec in ex.map(process_run, *zip(*tasks)):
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
