# Trainingsdaten (gesichert)

Rohdaten je Datenquelle, Nummern wie in `Variablen_je_Cutoff.md`. Jede Quelle hat ein
Skript unter `scripts/data/` und ein Manifest (Quelle, Parameter, Abrufzeit, Lücken).

| Quelle | Variablen | Skript | Ablage | Stand |
|---|---|---|---|---|
| ENTSO-E A44 (SDAC, EXAA) | 1, 5 (1b wird daraus berechnet) | `fetch_entsoe_prices.py` | `entsoe/` | **geladen** 20.09.2025–02.12.2026, EXAA lückenlos; SDAC lückenlos (21.11.2026 fehlt bei ENTSO-E, aus energy-charts ergänzt, Spalte `source`) |
| ENTSO-E A65 (Lastprognosen) | 2, 3, 4 | `fetch_entsoe_load.py` | `entsoe/` | **geladen** 01.10.2025–02.12.2026, Tageslast DE-LU/FR/NL/AT lückenlos; Wochenlast fehlt 23.–29.03.2026 (ENTSO-E) |
| JAO Core (MaxBex, min/max Nettoposition) | 6 | `fetch_jao_maxbex.py` | `jao/` | **geladen** 01.10.2025–29.11.2026, stündlich (Core rechnet stündlich), 10.201 Stunden, keine Lücke; CSV nur DE-Spalten; Spalten zu DK1/DK2/NO2/SE4-Knoten erst ab 11.06.2026 |
| ECMWF IFS 00 UTC, Google-Spiegel | 14–16d | `fetch_ifs_google.py` | `ifs_oper/` | gesichert: 425 Läufe 01.10.2025–29.11.2026, keine Lücke; `sd` erst ab 21.11.2025 |
| ECMWF IFS-ENS, Google-Spiegel | 16c | `fetch_ifs_ens_google.py` | `ifs_enfo_regions/` | **vollständig** 01.10.2025–30.11.2026, 426 Läufe 00 UTC, 50 Mitglieder, Schritte 48–96 h (6-stündl.), wind100/ssrd/t2m je Region (66), 130 MB; Regionen in `scripts/data/regions.py` |
| Open-Meteo Single Runs ICON-D2 (Wind 120 m) | 7 | `fetch_openmeteo_icond2.py` (lokal, Tageslimit) | `open_meteo/icon_d2_wind120/` | **geladen** 02.04.–30.11.2026 (früher nicht bei Open-Meteo), 729 Läufe 03/06/09 UTC × 29 Punkte × 48 h; 8 Läufe leer (`runs_empty` im Manifest), Rückfall auf nächstälteren Lauf |
| LSDF ICON-D2 / -EPS (nur KIT-VM) | 8–13 | – | nur Merkmale | offen |

Zeitstempel: immer `timestamp_utc` (Periodenbeginn) plus `timestamp_berlin`; native Auflösung,
kein Auffüllen. Aufbereitung (15-min-Raster, Lags) passiert erst in der Merkmalsbildung.
