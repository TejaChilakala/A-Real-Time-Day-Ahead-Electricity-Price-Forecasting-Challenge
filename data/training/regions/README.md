# Regionen-Eingaben

- `zensus2022_population_1km.parquet`: Einwohner je 1-km-Gitterzelle (Mittelpunkt in lat/lon, WGS84),
  nur Zellen mit Einwohnern. Erzeugt mit `scripts/data/regions.py: prepare_population()` aus
  `Zensus2022_Bevoelkerungszahl_1km-Gitter.csv` (Zensus 2022, Stichtag 15.05.2022).
  Quelle: Statistisches Bundesamt (Destatis), Zensus 2022, Gitterdaten
  (https://www.destatis.de/static/DE/zensus/gitterdaten/Zensus2022_Bevoelkerungszahl.zip),
  Datenlizenz Deutschland – Namensnennung – Version 2.0. Geheim gehaltene Werte als 0 gezählt.
