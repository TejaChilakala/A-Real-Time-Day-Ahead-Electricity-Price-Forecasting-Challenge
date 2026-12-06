"""Region weights on the ICON-D2 icosahedral grid (deterministic and EPS share the grid).

Same regions as for IFS (`scripts/data/regions.py`): Eiser's K-means land clusters c1/c5/c25 and the
offshore regions N1, N2, N3, O. Weight definitions, analogous to the IFS 0.25 deg weights:

- Land cluster: every 0.02 deg cluster point is assigned to its nearest ICON-D2 cell; the weight of a
  cell is the number of cluster points it receives (area share). Each region sums to 1.
- Offshore region: every cell whose centre lies within OFFSHORE_RADIUS_KM of a farm gets the farm's
  rated power split evenly over those cells (a farm covers roughly 5-15 km; one 2.2 km cell would be
  too local). Each region sums to 1.
- Population-weighted pop_c1_00, pop_c5_NN (for temperature, as for IFS in regions.population_weights):
  every 1 km census cell is assigned to the cluster of its nearest cluster point (<= 0.03 deg, i.e.
  inside Germany) and to its nearest ICON-D2 cell; weight = inhabitants. Each region sums to 1.

Grid: ICON-D2 R19B07, numberOfGridUsed 47, uuidOfHGrid c6b12daa91ad64045b26c1b6452a2a20, 542 040 cells.
Coordinates (CLAT/CLON, time-invariant) from DWD Open Data, e.g.
https://opendata.dwd.de/weather/nwp/v1/m/icon-d2/p/CLAT/r/<run>/s/PT000H00M.grib2 (kept ~24 h).

Output: data/training/regions/icon_d2_region_weights.csv.gz  (region, cell, weight), cell = 0-based
index into the GRIB value array.

Usage:
    python scripts/data/icon_d2_regions.py                         # downloads CLAT/CLON
    python scripts/data/icon_d2_regions.py --clat a.grib2 --clon b.grib2
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "data"))
from regions import OFFSHORE_FARMS, POPULATION_FILE  # noqa: E402

OUT = REPO / "data" / "training" / "regions" / "icon_d2_region_weights.csv.gz"
GRID_UUID = "c6b12daa91ad64045b26c1b6452a2a20"
N_CELLS = 542040
OFFSHORE_RADIUS_KM = 5.0
EARTH_KM = 6371.0
DWD = "https://opendata.dwd.de/weather/nwp/v1/m/icon-d2/p/{var}/r/{run}/s/PT000H00M.grib2"


def unit_xyz(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    la, lo = np.radians(lat), np.radians(lon)
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def read_grib_values(path: Path) -> tuple[np.ndarray, str]:
    import eccodes

    with open(path, "rb") as fh:
        h = eccodes.codes_grib_new_from_file(fh)
        try:
            vals = eccodes.codes_get_values(h)
            uuid = eccodes.codes_get(h, "uuidOfHGrid")
        finally:
            eccodes.codes_release(h)
    return vals, uuid


def download_coords(tmp: Path) -> tuple[Path, Path]:
    import requests

    now = pd.Timestamp.now(tz="UTC").floor("3h") - pd.Timedelta(hours=6)
    run = f"{now:%Y-%m-%dT%H}%3A00"
    paths = []
    for var in ("CLAT", "CLON"):
        r = requests.get(DWD.format(var=var, run=run), timeout=60)
        r.raise_for_status()
        p = tmp / f"{var}.grib2"
        p.write_bytes(r.content)
        paths.append(p)
    return paths[0], paths[1]


def compute_weights(lat: np.ndarray, lon: np.ndarray) -> pd.DataFrame:
    from scipy.spatial import cKDTree

    tree = cKDTree(unit_xyz(lat, lon))
    rows = []
    for c in (1, 5, 25):
        pts = pd.read_parquet(REPO / "data" / "clustering" / f"icon_d2_clustering_c{c}.parquet")
        _, cell = tree.query(unit_xyz(pts.lat.to_numpy(), pts.lon.to_numpy()))
        df = pd.DataFrame({"cluster": pts.cluster_id.to_numpy(), "cell": cell})
        for cid, g in df.groupby("cluster"):
            w = g.cell.value_counts()
            rows.append(pd.DataFrame({"region": f"c{c}_{int(cid):02d}", "cell": w.index, "weight": w.values / w.sum()}))
    chord = 2 * np.sin(OFFSHORE_RADIUS_KM / EARTH_KM / 2)
    farms = pd.DataFrame(OFFSHORE_FARMS, columns=["name", "region", "mw", "lat", "lon"])
    for region, g in farms.groupby("region"):
        acc: dict[int, float] = {}
        for _, f in g.iterrows():
            cells = tree.query_ball_point(unit_xyz(np.array([f.lat]), np.array([f.lon]))[0], chord)
            if not cells:
                raise RuntimeError(f"no ICON-D2 cell within {OFFSHORE_RADIUS_KM} km of {f['name']}")
            for c in cells:
                acc[c] = acc.get(c, 0.0) + f.mw / len(cells)
        s = pd.Series(acc)
        rows.append(pd.DataFrame({"region": region, "cell": s.index, "weight": s.values / s.sum()}))
    pop = pd.read_parquet(POPULATION_FILE)
    _, pcell = tree.query(unit_xyz(pop.lat.to_numpy(), pop.lon.to_numpy()))
    for c in (1, 5):
        pts = pd.read_parquet(REPO / "data" / "clustering" / f"icon_d2_clustering_c{c}.parquet")
        dist, idx = cKDTree(pts[["lat", "lon"]].to_numpy()).query(pop[["lat", "lon"]].to_numpy())
        ok = dist <= 0.03
        df = pd.DataFrame({"cluster": pts.cluster_id.to_numpy()[idx[ok]], "cell": pcell[ok],
                           "p": pop.population.to_numpy()[ok]})
        for cid, g in df.groupby("cluster"):
            w = g.groupby("cell").p.sum()
            rows.append(pd.DataFrame({"region": f"pop_c{c}_{int(cid):02d}", "cell": w.index, "weight": w.values / w.sum()}))
    out = pd.concat(rows, ignore_index=True)
    out["cell"] = out.cell.astype(np.int32)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clat", type=Path)
    ap.add_argument("--clon", type=Path)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        clat, clon = (args.clat, args.clon) if args.clat else download_coords(Path(tmp))
        lat, u1 = read_grib_values(clat)
        lon, u2 = read_grib_values(clon)
    if not (u1 == u2 == GRID_UUID and lat.size == lon.size == N_CELLS):
        raise RuntimeError(f"unexpected grid: uuid {u1}/{u2}, cells {lat.size}/{lon.size}")
    w = compute_weights(lat, lon)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    w.to_csv(OUT, index=False, float_format="%.8g")
    summary = w.groupby("region").agg(cells=("cell", "size"), wsum=("weight", "sum"))
    print(summary.to_string())
    print(f"wrote {OUT.relative_to(REPO)}: {len(w)} rows, {w.region.nunique()} regions")


if __name__ == "__main__":
    main()
