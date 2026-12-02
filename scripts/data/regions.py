"""Regionen für Flächenmittel auf dem IFS-0,25°-Gitter (Land-Cluster und Offshore).

Land: Eisers K-Means-Cluster (data/clustering/icon_d2_clustering_c{1,5,25}.parquet,
regelmäßiges 0,02°-Gitter über Deutschland). Gewicht einer 0,25°-Zelle für einen
Cluster = Anzahl der Cluster-Punkte, die in diese Zelle fallen (Flächenanteil).
Randzellen zählen also nur anteilig.

Offshore (Entscheidung 30.11.2026): N1 Borkum/Norderney, N2 Helgoland/Amrum/Sylt,
N3 Nordsee fern, O Ostsee, jeweils als leistungsgewichtetes Mittel an den
Parkstandorten (Zelle des Parks, Gewicht = Nennleistung in MW). Stichtag 30.11.2026:
Parks "in Betrieb" oder "in Teilbetrieb" laut Wikipedia-Liste der deutschen
Offshore-Windparks (abgerufen 30.11.2026), volle Nennleistung, Gewichte fest über alle Tage.

Bevölkerungsgewichtet (für Temperatur), Regionen pop_c{1,5,25}_NN: Gewicht einer
0,25°-Zelle = Einwohner (Zensus 2022, 1-km-Gitter), die in dieser Zelle und im
jeweiligen Cluster wohnen. Jede 1-km-Zelle wird dem nächsten Cluster-Punkt (0,02°)
zugeordnet; Zellen ohne Cluster-Punkt in der Nähe (Ausland) zählen nicht.
Eingabe: data/training/regions/zensus2022_population_1km.parquet (lat, lon, population),
erzeugt mit prepare_population().
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
GRID_STEP = 0.25
POPULATION_FILE = REPO / "data" / "training" / "regions" / "zensus2022_population_1km.parquet"

# name: (region, MW, lat, lon)  –  Stichtag 30.11.2026
OFFSHORE_FARMS = [
    ("alpha ventus", "N1", 60.48, 54.008, 6.598),
    ("Riffgat", "N1", 113.4, 53.690, 6.480),
    ("Borkum Riffgrund 1", "N1", 312, 53.967, 6.550),
    ("Trianel Borkum I", "N1", 200, 54.046, 6.457),
    ("Gode Wind 1", "N1", 346, 54.067, 7.033),
    ("Gode Wind 2", "N1", 264, 54.050, 7.017),
    ("Nordsee One", "N1", 332.1, 53.967, 6.800),
    ("Borkum Riffgrund 2", "N1", 464.8, 53.956, 6.496),
    ("Merkur", "N1", 396, 54.033, 6.550),
    ("Trianel Borkum II", "N1", 203.2, 54.050, 6.466),
    ("Gode Wind 3", "N1", 242, 54.037, 7.110),
    ("Borkum Riffgrund 3", "N1", 913, 54.047, 6.234),
    ("Nordseecluster A", "N1", 660, 54.043, 7.081),  # Teilbetrieb seit 07/2026
    ("Amrumbank West", "N2", 302.4, 54.500, 7.800),
    ("Butendiek", "N2", 288, 54.900, 7.750),
    ("DanTysk", "N2", 302.4, 55.150, 7.175),
    ("Meerwind Süd/Ost", "N2", 288, 54.383, 7.683),
    ("Nordsee Ost", "N2", 295.2, 54.433, 7.683),
    ("Nordergründe", "N2", 110.7, 53.833, 8.167),
    ("Sandbank", "N2", 288, 55.183, 6.850),
    ("Kaskasi", "N2", 342, 54.489, 7.695),
    ("BARD Offshore I", "N3", 400, 54.358, 5.975),
    ("Global Tech I", "N3", 400, 54.500, 6.358),
    ("Veja Mate", "N3", 402, 54.317, 5.871),
    ("Deutsche Bucht", "N3", 260.4, 54.305, 5.799),
    ("Hohe See", "N3", 521.85, 54.433, 6.317),
    ("Albatros", "N3", 117.6, 54.500, 6.400),
    ("He Dreiht", "N3", 960, 54.365, 6.186),  # Teilbetrieb 2026
    ("Baltic 1", "O", 48.3, 54.609, 12.651),
    ("Baltic 2", "O", 288, 54.982, 13.162),
    ("Wikinger", "O", 353.5, 54.834, 14.068),
    ("Wikinger Süd", "O", 10, 54.823, 14.127),
    ("Arkona-Becken Südost", "O", 384, 54.782, 14.121),
    ("Arcadis Ost 1", "O", 257.2, 54.823, 13.643),
    ("Baltic Eagle", "O", 476.25, 54.830, 13.855),
    ("Windanker", "O", 315, 54.906, 14.005),  # Teilbetrieb 2026
]

def _cell_index(values: np.ndarray, axis: np.ndarray) -> np.ndarray:
    """Index of the nearest grid coordinate on a regular axis (ascending or descending)."""
    return np.abs(values[:, None] - axis[None, :]).argmin(axis=1)


def region_weights(lat: np.ndarray, lon: np.ndarray) -> dict[str, np.ndarray]:
    """Weight arrays (len(lat), len(lon)) per region name; each sums to 1."""
    weights: dict[str, np.ndarray] = {}
    for c in (1, 5, 25):
        pts = pd.read_parquet(REPO / "data" / "clustering" / f"icon_d2_clustering_c{c}.parquet")
        inside = (pts.lat >= lat.min() - GRID_STEP / 2) & (pts.lat <= lat.max() + GRID_STEP / 2) \
            & (pts.lon >= lon.min() - GRID_STEP / 2) & (pts.lon <= lon.max() + GRID_STEP / 2)
        pts = pts[inside]
        il = _cell_index(pts.lat.to_numpy(), lat)
        jl = _cell_index(pts.lon.to_numpy(), lon)
        for cid in sorted(pts.cluster_id.unique()):
            w = np.zeros((len(lat), len(lon)))
            m = (pts.cluster_id == cid).to_numpy()
            np.add.at(w, (il[m], jl[m]), 1.0)
            weights[f"c{c}_{int(cid):02d}"] = w / w.sum()
    if POPULATION_FILE.exists():
        weights.update(population_weights(lat, lon))
    farms = pd.DataFrame(OFFSHORE_FARMS, columns=["name", "region", "mw", "lat", "lon"])
    for region, g in farms.groupby("region"):
        w = np.zeros((len(lat), len(lon)))
        np.add.at(w, (_cell_index(g.lat.to_numpy(), lat), _cell_index(g.lon.to_numpy(), lon)), g.mw.to_numpy())
        weights[region] = w / w.sum()
    return weights


def weights_table(lat: np.ndarray, lon: np.ndarray) -> pd.DataFrame:
    """Long table (region, latitude, longitude, weight) of all non-zero weights."""
    rows = []
    for name, w in region_weights(lat, lon).items():
        i, j = np.nonzero(w)
        rows.append(pd.DataFrame({"region": name, "latitude": lat[i], "longitude": lon[j], "weight": w[i, j]}))
    return pd.concat(rows, ignore_index=True)


def prepare_population(csv_path: Path) -> pd.DataFrame:
    """Zensus-2022-CSV (1-km-Gitter, ETRS89-LAEA-Mittelpunkte) -> lat/lon/population, gespeichert als Parquet."""
    from pyproj import Transformer

    raw = pd.read_csv(csv_path, sep=None, engine="python", encoding="latin-1", dtype=str)
    cols = {c.lower(): c for c in raw.columns}
    x = next(cols[c] for c in cols if c.startswith("x_mp"))
    y = next(cols[c] for c in cols if c.startswith("y_mp"))
    pop = next(cols[c] for c in cols if "einwohner" in c)
    df = pd.DataFrame({
        "x": pd.to_numeric(raw[x], errors="coerce"),
        "y": pd.to_numeric(raw[y], errors="coerce"),
        # geheim gehaltene Werte ("-", "–") werden als 0 gezählt
        "population": pd.to_numeric(raw[pop].str.replace(r"[^0-9]", "", regex=True), errors="coerce").fillna(0),
    }).dropna(subset=["x", "y"])
    lon, lat = Transformer.from_crs(3035, 4326, always_xy=True).transform(df.x.to_numpy(), df.y.to_numpy())
    out = pd.DataFrame({"lat": lat, "lon": lon, "population": df.population.to_numpy()})
    out = out[out.population > 0].reset_index(drop=True)
    POPULATION_FILE.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(POPULATION_FILE, index=False)
    return out


def population_weights(lat: np.ndarray, lon: np.ndarray, max_dist_deg: float = 0.03) -> dict[str, np.ndarray]:
    """Population-weighted cell weights per cluster (pop_c{1,5,25}_NN); each sums to 1."""
    from scipy.spatial import cKDTree

    pop = pd.read_parquet(POPULATION_FILE)
    weights: dict[str, np.ndarray] = {}
    for c in (1, 5, 25):
        pts = pd.read_parquet(REPO / "data" / "clustering" / f"icon_d2_clustering_c{c}.parquet")
        dist, idx = cKDTree(pts[["lat", "lon"]].to_numpy()).query(pop[["lat", "lon"]].to_numpy())
        ok = dist <= max_dist_deg
        cid = pts.cluster_id.to_numpy()[idx[ok]]
        il = _cell_index(pop.lat.to_numpy()[ok], lat)
        jl = _cell_index(pop.lon.to_numpy()[ok], lon)
        p = pop.population.to_numpy()[ok]
        for k in sorted(np.unique(cid)):
            w = np.zeros((len(lat), len(lon)))
            m = cid == k
            np.add.at(w, (il[m], jl[m]), p[m])
            weights[f"pop_c{c}_{int(k):02d}"] = w / w.sum()
    return weights
