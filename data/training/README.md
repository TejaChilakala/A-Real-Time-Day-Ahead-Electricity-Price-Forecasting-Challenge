# Trainingsdaten (gesichert)

Rohdaten je Datenquelle, Nummern wie in `Variablen_je_Cutoff.md`. Jede Quelle hat ein
Skript unter `scripts/data/` und ein Manifest (Quelle, Parameter, Abrufzeit, Lücken).

| Quelle | Variablen | Skript | Ablage | Stand |
|---|---|---|---|---|
| ENTSO-E A44 (SDAC, EXAA) | 1, 5 (1b wird daraus berechnet) | `fetch_entsoe_prices.py` | `entsoe/` | Skript fertig, Abruf lokal (API-Key) |
| ENTSO-E A65 (Lastprognosen) | 2, 3, 4 | – | `entsoe/` | offen |
| JAO Core (MaxBex) | 6 | – | `jao/` | offen |
| Open-Meteo Single Runs IFS | 14–16d | – | `open_meteo/` | offen |
| Open-Meteo Ensemble IFS-ENS | 16c | – | `open_meteo/` | offen |
| Open-Meteo Single Runs ICON-D2 | 7 | – | `open_meteo/` | offen |
| LSDF ICON-D2 / -EPS (nur KIT-VM) | 8–13 | – | nur Merkmale | offen |

Zeitstempel: immer `timestamp_utc` (Periodenbeginn) plus `timestamp_berlin`; native Auflösung,
kein Auffüllen. Aufbereitung (15-min-Raster, Lags) passiert erst in der Merkmalsbildung.
