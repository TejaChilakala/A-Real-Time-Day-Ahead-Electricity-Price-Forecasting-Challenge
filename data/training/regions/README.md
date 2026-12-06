# Regionen-Eingaben

- `zensus2022_population_1km.parquet`: Einwohner je 1-km-Gitterzelle (Mittelpunkt in lat/lon, WGS84),
  nur Zellen mit Einwohnern. Erzeugt mit `scripts/data/regions.py: prepare_population()` aus
  `Zensus2022_Bevoelkerungszahl_1km-Gitter.csv` (Zensus 2022, Stichtag 15.05.2022).
  Quelle: Statistisches Bundesamt (Destatis), Zensus 2022, Gitterdaten
  (https://www.destatis.de/static/DE/zensus/gitterdaten/Zensus2022_Bevoelkerungszahl.zip),
  Datenlizenz Deutschland – Namensnennung – Version 2.0. Geheim gehaltene Werte als 0 gezählt.

- `icon_d2_region_weights.csv.gz`: Regionsgewichte (region, cell, weight) auf dem ICON-D2-Ikosaedergitter
  (deterministisch und EPS identisch, uuidOfHGrid c6b12daa91ad64045b26c1b6452a2a20, 542 040 Zellen).
  Erzeugt mit `scripts/data/icon_d2_regions.py` aus CLAT/CLON von DWD Open Data (05.12.2026).
  Land c1/c5/c25: Clusterpunkte (0,02°) je nächster Zelle gezählt; Offshore N1/N2/N3/O: Zellen im Umkreis
  von 5 km um jeden Park, Nennleistung gleich verteilt. Bevölkerungsgewichtet pop_c1/pop_c5 (Temperatur):
  Zensus-1-km-Zellen je nächster ICON-Zelle, Cluster über den nächsten Clusterpunkt (<= 0,03°), Gewicht = Einwohner.
