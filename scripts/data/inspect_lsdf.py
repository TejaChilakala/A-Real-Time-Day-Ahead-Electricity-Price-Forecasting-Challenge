"""Read-only inspection of the LSDF ICON-D2 / ICON-D2-EPS archive (run on the KIT VM).

Prints a compact overview so the LSDF feature script can be written against the real layout:
folder naming, file naming per variable, compression, grid type, lead coverage, EPS member
layout, and which GRIB libraries the local Python offers. Writes nothing to the LSDF.

Usage (VM, PowerShell):
    python scripts/data/inspect_lsdf.py
    python scripts/data/inspect_lsdf.py --root "\\\\os.lsdf.kit.edu\\kit\\iip\\projects\\energy\\climateData\\icon_by_Max_Kleinebrahm"
    python scripts/data/inspect_lsdf.py --run 20261130_06 --open-grib
Copy the full output back to Claude.
"""

from __future__ import annotations

import argparse
import bz2
import collections
import importlib
import os
import platform
import re
import sys
import tempfile
import time
import zipfile
from pathlib import Path

DEFAULT_ROOT = r"\\os.lsdf.kit.edu\kit\iip\projects\energy\climateData\icon_by_Max_Kleinebrahm"
WANTED = ["u_10m", "v_10m", "aswdir_s", "aswdifd_s", "vmax_10m", "h_snow", "t_2m",
          "clat", "clon", "u", "v"]


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def env_report() -> None:
    section("Python environment")
    print(f"python {sys.version.split()[0]} on {platform.platform()}")
    for mod in ["eccodes", "cfgrib", "xarray", "numpy", "pandas", "pyarrow", "netCDF4"]:
        try:
            m = importlib.import_module(mod)
            print(f"  {mod:8s} {getattr(m, '__version__', 'ok')}")
        except Exception as exc:  # noqa: BLE001
            print(f"  {mod:8s} MISSING ({type(exc).__name__}: {str(exc)[:80]})")


def top_level(root: Path) -> list[Path]:
    section(f"Top level of {root}")
    t0 = time.time()
    entries = sorted(root.iterdir(), key=lambda p: p.name)
    print(f"{len(entries)} entries, listed in {time.time() - t0:.1f} s")
    pats = collections.Counter(re.sub(r"\d", "9", p.name) for p in entries)
    for pat, n in pats.most_common(15):
        print(f"  {n:6d} x {pat}")
    runs = [p for p in entries if re.fullmatch(r"\d{8}_\d{2}", p.name)]
    if runs:
        print(f"run folders: first {runs[0].name}, last {runs[-1].name}")
        hours = collections.Counter(p.name[-2:] for p in runs)
        print(f"run hours: {dict(sorted(hours.items()))}")
        days = sorted({p.name[:8] for p in runs})
        print(f"distinct days: {len(days)} ({days[0]} .. {days[-1]})")
    others = [p.name for p in entries if p not in runs][:20]
    print(f"non-run entries (first 20): {others}")
    return runs


def describe_run(run: Path, open_grib: bool) -> None:
    section(f"Run folder {run.name}")
    files = [p for p in run.rglob("*") if p.is_file()]
    dirs = sorted({str(p.parent.relative_to(run)) for p in files})
    print(f"{len(files)} files in {len(dirs)} subfolders: {dirs[:15]}")
    total = sum(p.stat().st_size for p in files)
    print(f"total size {total / 1e9:.2f} GB")
    exts = collections.Counter("".join(p.suffixes[-2:]) for p in files)
    print(f"extensions: {dict(exts)}")
    # Group by name pattern with digits masked, so leads and members collapse.
    pats = collections.Counter(re.sub(r"\d+", "#", str(p.relative_to(run))) for p in files)
    print("name patterns (digits -> #):")
    for pat, n in pats.most_common(60):
        print(f"  {n:5d} x {pat}")
    for var in WANTED:
        hits = sorted(p for p in files if re.search(rf"[_\-]{re.escape(var)}[_.\-]", p.name.lower()))
        if not hits:
            continue
        sizes = [p.stat().st_size for p in hits]
        print(f"  var {var:9s}: {len(hits):5d} files, e.g. {hits[0].relative_to(run)} "
              f"... {hits[-1].name}, size {min(sizes)/1e6:.2f}-{max(sizes)/1e6:.2f} MB")
    zips = [p for p in files if p.suffix == ".zip"][:3]
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            names = zf.namelist()
        print(f"  zip {z.name}: {len(names)} members, e.g. {names[:3]}")
    if open_grib:
        grib_probe(files)


def grib_probe(files: list[Path]) -> None:
    section("GRIB probe (first file per wanted variable)")
    try:
        import eccodes
    except Exception as exc:  # noqa: BLE001
        print(f"eccodes not importable: {exc}")
        return
    keys = ["shortName", "name", "units", "gridType", "numberOfDataPoints", "Ni", "Nj",
            "latitudeOfFirstGridPointInDegrees", "longitudeOfFirstGridPointInDegrees",
            "latitudeOfLastGridPointInDegrees", "longitudeOfLastGridPointInDegrees",
            "dataDate", "dataTime", "stepRange", "stepType", "typeOfLevel", "level",
            "perturbationNumber", "numberOfForecastsInEnsemble", "typeOfGeneratingProcess"]
    for var in WANTED:
        hits = sorted(p for p in files if re.search(rf"[_\-]{re.escape(var)}[_.\-]", p.name.lower())
                      and p.suffix in (".bz2", ".grib2", ".grb", ".grib"))
        if not hits:
            continue
        path = hits[min(len(hits) - 1, 2)]
        raw = path.read_bytes()
        if path.suffix == ".bz2":
            raw = bz2.decompress(raw)
        with tempfile.NamedTemporaryFile(suffix=".grib2", delete=False) as tmp:
            tmp.write(raw)
            tmp_name = tmp.name
        try:
            n_msg = 0
            with open(tmp_name, "rb") as fh:
                while True:
                    h = eccodes.codes_grib_new_from_file(fh)
                    if h is None:
                        break
                    n_msg += 1
                    if n_msg <= 2:
                        vals = {}
                        for k in keys:
                            try:
                                vals[k] = eccodes.codes_get(h, k)
                            except Exception:  # noqa: BLE001
                                pass
                        print(f"  {path.name} msg {n_msg}: {vals}")
                    eccodes.codes_release(h)
            print(f"  {path.name}: {n_msg} GRIB messages")
        finally:
            os.unlink(tmp_name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.getenv("DWD_RAW_ARCHIVE", DEFAULT_ROOT))
    ap.add_argument("--run", action="append", help="run folder(s) to describe, e.g. 20261130_06")
    ap.add_argument("--open-grib", action="store_true", help="decode the first GRIB of each variable")
    args = ap.parse_args()

    env_report()
    root = Path(args.root)
    if not root.exists():
        print(f"\nROOT NOT FOUND: {root}")
        return
    runs = top_level(root)
    if args.run:
        targets = [root / r for r in args.run]
    elif runs:
        # A summer and a recent winter run, 06 and 09 UTC, plus the first archived run.
        names = {p.name for p in runs}
        cand = [runs[0].name, "20260720_06", "20261130_06", "20261130_09", runs[-1].name]
        targets = [root / c for c in dict.fromkeys(cand) if c in names]
    else:
        targets = []
    for t in targets:
        if t.exists():
            describe_run(t, args.open_grib)
        else:
            print(f"\nrun folder missing: {t}")
    # EPS may live in a separate tree; show any sibling folder mentioning eps.
    section("EPS search (folders/files with 'eps' in the name, top two levels)")
    found = 0
    for p in root.iterdir():
        if "eps" in p.name.lower():
            print(f"  {p}")
            found += 1
    if targets:
        for p in targets[0].iterdir():
            if "eps" in p.name.lower():
                print(f"  {p}")
                found += 1
    print(f"{found} hits at top level / first run folder")


if __name__ == "__main__":
    main()
