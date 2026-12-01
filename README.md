# Day-Ahead-Preisprognose DE-LU (Seminar, KIT)

Probabilistische Prognose der deutschen Day-Ahead-Strompreise (Viertelstunden, Gebotszone
DE-LU) zu mehreren Cut-offs (D-3, D-2 und D-1 von 07:00 bis 12:00 Uhr).

- **Hypothese A:** Wie stark verbessert jede neue Information zwischen den Cut-offs die Prognose?
- **Hypothese B:** Neuronales Netz vs. LEAR bei gleichen Eingangsdaten; Eisers Original-LEAR
  läuft unverändert als Referenz.

Grundlage ist die Prognose-Pipeline von Eiser (LEAR + SQRA, Abgabe an die Energy Arena).
Variablen je Cut-off: `Variablen_je_Cutoff.md` im Claude-Projekt bzw. Notion
„Input-Variablen je Cut-off (Übersicht)“.

## Ordner

| Ordner / Datei | Inhalt | Herkunft |
|---|---|---|
| `scripts/data/` | Download der Trainingsdaten (ENTSO-E, JAO, ECMWF IFS, Open-Meteo) | eigen |
| `data/training/` | gesicherte Trainingsdaten mit Manifesten, Übersicht in `data/training/README.md` | eigen |
| `pipeline/lear/`, `pipeline/sqra/` | LEAR-Punktprognose und SQRA-Quantile | Eiser |
| `pipeline/operational/` | täglicher Live-Betrieb inkl. Abgabe an die Energy Arena | Eiser |
| `preprocessing/` | Aufbereitung ICON-D2 und ERA5 zu Cluster-Merkmalen | Eiser |
| `evaluation/` | Fehlermaße, Benchmarks, Vollständigkeitsprüfung | Eiser |
| `data/clustering/`, `data/icon/`, `data/shapefile/` | Regionen (K-Means), aufbereitete ICON-D2-Daten, Ländergrenzen | Eiser |
| `tests/` | Tests für Pipeline, Bewertung und Download-Skripte | beides |
| `experiment_config.py`, `experiment_manifest.py`, `market_cache.py` | Einstellungen aus `.env`, Modellvarianten, ENTSO-E-Zwischenspeicher | Eiser |

## Starten

Einrichtung: `pip install -r requirements.txt`, dann `.env.example` nach `.env` kopieren und
`ENTSOE_API_KEY` eintragen.

| Aufgabe | Befehl |
|---|---|
| Preise + EXAA laden (Var. 1, 5) | `python scripts/data/fetch_entsoe_prices.py` |
| Lastprognosen laden (Var. 2–4) | `python scripts/data/fetch_entsoe_load.py` |
| MaxBex laden (Var. 6) | `python scripts/data/fetch_jao_maxbex.py` |
| Wind 120 m ICON-D2 laden (Var. 7) | `python scripts/data/fetch_openmeteo_icond2.py` |
| IFS 00 UTC laden (Var. 14–16d) | `python scripts/data/fetch_ifs_google.py` |
| ICON-D2-Historie vorbereiten | `python prepare_dwd_data.py` |
| Eisers Backtest-Experiment | `python run_full_experiment.py` |
| Bewertung der Prognosen | `python run_full_evaluation.py` |
| Täglicher Live-Betrieb | `python run_pipeline.py` |
| Tests | `python -m pytest tests` |

ICON-D2 (deterministisch und EPS, ab 19.06.2026) liegt im KIT-LSDF und wird dort gelesen,
nicht im Repo gespeichert.
