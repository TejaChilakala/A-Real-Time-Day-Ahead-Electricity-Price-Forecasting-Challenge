# Umsetzung D-1: Übersicht (Cut-offs 07:00 bis 12:00)

Thematische Übersicht über alles, was für die sechs D-1-Cut-offs entschieden, umgesetzt und gemessen ist.
Angelegt im Repo (erster Commit `cd76a57a`, 09.12.2026; keine Notion-Seite, siehe `README.md`); Datenstand: Repo `claude/d-1`, Live-Läufe bis
08.12.2026 (Liefertag 09.12.). Wird bei jeder Entscheidung und Umsetzung im selben Commit wie der Code aktualisiert.

Konventionen: Zahlen nur aus Dateien im Repo, Quelle jeweils angegeben. Werte mit 3 Nachkommastellen in der Quelle sind
auf 2 gerundet; Überdeckungen und p-Werte wie in der Quelle. „GW p 0,0“ in einer Quelle steht hier als „< 0,0001“.
Bias = wahr − Prognose (negativ = Überschätzung), außer wo anders vermerkt. Gewinn = 1 − Verlust(neu)/Verlust(alt), > 0
heißt besser; der Gewinn bezieht sich auf den mittleren Tagesverlust (RMSE bzw. Pinball pro Tag), der GW-Test läuft auf
Tages-MSE bzw. Tages-Pinball (zweiseitig, `scripts/analysis/nn_d2_variants.py` `_gw`). „ungeprüft“ = nur in einer
Notiz oder Commit-Nachricht belegt, nicht durch eine Skriptausgabe.

**Wichtigster Vorbehalt:** Alle Backtest-Zahlen (Herbst 01.09.–30.11.2026) haben In-Sample-Charakter. Die Testtage
sind gesehen, und die NN-Konfiguration (E3) wurde bei D-2 auf denselben Herbsttagen gewählt. Für D-1 gibt es keine
Validierungstage (Validierung 04.–31.08. in allen D-1-Läufen leer, `n_days: 0`). Unabhängig ist nur der Live-Test
10.12.2026–10.01.2027.

## 1. Stand

| Baustein | Status | Code / Ergebnis |
| --- | --- | --- |
| LSDF-Extraktion ICON-D2 det 03/06/09 UTC | fertig (VM, 06./07.12.) | `scripts/data/extract_lsdf_icon_d2.py`, `scripts/live/extract_lsdf.ps1` → `data/training/lsdf_icon_d2/det/` |
| LSDF-Extraktion ICON-D2-EPS | Code vorhanden, nur 2 Testläufe (E5) | `data/training/lsdf_icon_d2/eps/` |
| Live-Wetter DWD Open Data | fertig; 08.12. auf `requests` umgestellt | `scripts/data/fetch_icon_d2_dwd.py` |
| Merkmalstabellen 07–12 (Training + Live) | fertig | `pipeline/features/icon_d1.py`, `tests/test_features_icon_d1.py` |
| NN-Backtest Punkt + Quantil, alle 6 Cut-offs, 01.09.–30.11. | fertig | `results/nn_backtest/D-1_<hh>/`, `scripts/analysis/run_d1_backtests.sh` |
| LEAR 56/112/364 + SQRA, 07–09 (01.09.–06.12.) und 10–12 (01.09.–02.12.) | fertig | `results/cutoff_backtest/D-1_<hh>/`, `scripts/analysis/run_d1_late_lear.sh` |
| Auswertungen | fertig | `reports/d1_backtest/summary.json`, `lear_vs_nn.json`, `december.json`, `late_cutoffs_order0812.json` (Reihenfolge 08.12.; neue Reihenfolge folgt in `late_cutoffs.json`), `overview.json`, `wind_variants.json` |
| Windvarianten 120 m / Leistungskurve (vorab registriert) | ausgewertet, nicht übernommen; LEAR-Teil nicht gelaufen | `reports/d1_backtest/wind120_preregistration.md` |
| Live-Ablauf 07/08/09 | im VM-Zeitplan; 08.12.: nur 09 erfolgreich | `pipeline/operational/live_cutoff.py`, `scripts/live/register_tasks.ps1` |
| Rückfälle, globale Sperre, neuer Zeitplan (Phase 1, Abschnitt 7) | live seit 09.12. (`main` `2d8805a9`, Fixes `3b57a402`); erster Tag 8/8 Tracks eingereicht (7.8) | `pipeline/operational/schedule.py`, `live_cutoff.py`, `scripts/live/run_cutoff.ps1`, `tests/test_live_fallbacks.py` |
| Live-Ablauf 11/12 | Code fertig, ab Phase 1 im Zeitplan; 12 einmal manuell gelaufen (08.12.) | `live_cutoff.fetch_d1`, Commit `0acca07d` |
| Live 10 | ab Lauftag 10.12. eigenes Modell 09 + MaxBex (Phase 2: Vorbereitung 09:05, Abschluss 09:53, R0 09:58); am 09.12. nur R0 auf 09 | `schedule.PHASE2`, `live_cutoff --prepare/--finalize` |
| Entscheidung E8 (Punkt-Einreichung Ensemble ja/nein) | **offen** (live wird trotzdem das Ensemble eingereicht) | Abschnitte 5.6, 6, 9 |
| Test Hypothese B | **nicht gerechnet** | Abschnitt 5.5 |

## 2. Informationsstand je Cut-off

Liefertag D, Lauftag R = D − 1, `lead_days` = 1, Preis-Lags d−1, d−2, d−7, Gas (Gastag R − 1, Variante ii), Kalender
(`pipeline/features/icon_d1.py`, Registry `D1`; Tests `test_cutoffs_registered_with_lead_one` für 07–09,
`test_late_cutoffs_add_one_information_each` für 10–12). Δ Wind (dwind) bei allen sechs: NN über `final_config`
(`dwind: true` in `reports/nn_tuning/D-1_<hh>[_point].json`), LEAR über `cutoff_backtest.LEAR_DWIND = {"D-2", *icon_d1.D1}`.

| Cut-off | ICON-D2 live Winter / Sommer | Neu gegenüber Vorgänger | Wochenlast | NN-Merkmale Quantil / Punkt | LEAR-Spalten |
| --- | --- | --- | --- | --- | --- |
| D-1_07 | 03 / 03 UTC | – | nein | 41 / 37 | 1 090 |
| D-1_08 | 03 / 03 UTC | Wochenlast (Merkmals-Ablation, E2) | ja | 43 / 39 | 1 092 |
| D-1_09 | 06 / 03 UTC | neuerer Wetterlauf (nur Winter) | ja | 43 / 39 | 1 092 |
| D-1_10 | 06 / 03 UTC | ENTSO-E-Day-Ahead-Last von D: DE-LU (`load_de`), FR+NL+AT summiert (`load_nb`), im NN je mit Tagesmittel (`*_daymean`) | ja | 47 / 43 | 1 284 |
| D-1_11 | 06 / 06 UTC | JAO Core: `maxbex_imp` (Σ X→DE), `maxbex_exp` (Σ DE→X) über AT, BE, CZ, FR, NL, PL; `netpos_min/max` | ja | 51 / 47 | 1 380 |
| D-1_12 | 06 / 06 UTC | EXAA-Preis von D (Auktion 10:15 an D-1), `exaa_lag0` (NN zusätzlich `exaa_lag0_daymean`) | ja | 53 / 49 | 1 476 |

Quellen: NN `results/nn_backtest/D-1_<hh>/{final,point/final}/meta.json` (`n_features`); LEAR
`results/cutoff_backtest/D-1_<hh>/meta.json` (`members.56.X_shape[1]`; D-1_09 hat dort kein `X_shape`, 1 092 wie D-1_08).

- Sommer- oder Winterzeit richtet sich nach der Uhrzeit des Cut-offs am Lauftag (`icon_d1.live_hour`).
- **Entscheidung 08.12. (Teja, Docstring `icon_d1.py`):** 10, 11 und 12 behalten den 06-UTC-Lauf. Damit unterscheiden
  sich 09 → 10 → 11 → 12 im Winter um genau einen Datensatz (saubere Ablation für Hypothese A). Der 09-UTC-Lauf bei
  12:00 wird bewusst nicht genutzt, weil er den EXAA-Schritt (Hypothese B) um eine zweite Änderung erweitern würde.
  D-1_10 nimmt im Sommer 03 UTC; im Code begründet mit „06 UTC erst gegen ca. 10:05 MESZ vollständig“. Diese Angabe
  ist nicht gemessen und passt nicht zu den Messungen in 3.3 (06 UTC vollständig 07:05 bzw. 07:20 UTC, im Sommer also
  ca. 09:05–09:20 MESZ, n = 1 je) — zu prüfen, bevor der Sommer relevant wird (nach dem Live-Test). Im Sommer ändert
  sich bei 10 → 11 deshalb zusätzlich der Lauf (03 → 06 UTC); dafür gibt es eine Winter-Auswertung (Abschnitt 5.4).
- Abweichung von der Cut-off-Tabelle in CLAUDE.md (Stand 02.12.): dort MaxBex schon bei 10:00 (Entscheidung Teja
  02.12.) und ICON-D2 09 UTC bei 12:00 (Winter). Der Code führt MaxBex erst bei 11:00 ein, begründet mit „published
  ~10:45“ (Docstring `scripts/data/fetch_jao_maxbex.py`, seit 01.12.). Eine Entscheidung von Teja dafür ist nicht
  dokumentiert (der Docstring nennt für 08.12. nur „eine neue Information je Schritt“ und die Laufwahl). Dem widerspricht die Messung in `input_variablen_je_cutoff.md`
  (JAO `lastModifiedOn` 09:50–09:52, Liefertage 24.11.–01.12.). Klärung offen (Abschnitt 8).
- Folge von E1/E2: Die Trainingstabellen von 08 und 09 sind identisch (Prefit 08.12.: `n_train_rows` 33 696 und gleiche
  `best_epochs` [30, 40, 27, 18, 21] beim Punkt-NN, `results/live/D-1_0{8,9}/2026-12-09/prefit_log.json`); 08 und 09
  unterscheiden sich nur in der Zielzeile im Winter. Nulltest: an den Sommertagen 01.09.–24.10. (n = 54) liefern 08 und
  09 gleiche Tagesverluste (`summary.json` → `{point,quantile}.neighbours_descriptive["D-1_08->D-1_09_winter_only"].summer_days_identical_input = true`,
  geprüft per `np.allclose`). Für LEAR/SQRA ist die Gleichheit konstruiert (`assemble_d1_09.py` übernimmt D-1_08 bis 24.10.), kein eigener Test.

## 3. Datengrundlage

### 3.1 Abdeckung der Trainingsdaten

Nach Liefertag, Bereich 01.10.2025–08.12.2026 (`scripts/analysis/plot_d1_data_coverage.py` → `reports/d1_backtest/data_coverage.json`,
`data_coverage.png`, erzeugt 07.12.):

| Quelle | Liefertage n | erster / letzter | Lücken |
| --- | --- | --- | --- |
| SDAC-Preis 15 min | 433 | 01.10.2025 / 07.12.2026 | keine |
| THE-Gastagesindex | 432 | 03.10.2025 / 08.12.2026 | keine |
| ENTSO-E-Wochenlast (08–12) | 427 | 01.10.2025 / 08.12.2026 | 23.–29.03.2026 |
| ICON-D2 10 m, 03 UTC | 170 | 20.06.2026 / 06.12.2026 | keine |
| ICON-D2 10 m, 06 UTC (Trainingslauf aller Cut-offs) | 405 | 26.10.2025 / 06.12.2026 | 22.01.2026, 19.06.2026 |
| ICON-D2 10 m, 09 UTC | 427 | 05.10.2025 / 06.12.2026 | 22.01.2026 |
| ICON-D2-EPS | 2 | 11.11.2026 / 06.12.2026 | 12.11.–05.12.2026 |
| Open-Meteo 120 m, 03 / 06 UTC | 239 / 240 | 03.04.2026 / 01.12.2026 | 4 bzw. 3 Einzeltage |

- Trainingstabelle: 405 Liefertage (26.10.2025–06.12.2026); am 08.12. durch die DWD-Läufe 408
  (`results/live/D-1_09/2026-12-09/run_log.json`, Schritt `features`, `n_days`). Für 22.01. und 19.06. gibt es weder
  06 noch 03 UTC; diese Tage haben kein Wetter und fallen aus dem Training.
- Späte Cut-offs: ENTSO-E-Day-Ahead-Last DE-LU/FR/NL/AT je 41 764 Zeilen (15 min), 01.10.2025–09.12.2026, ohne fehlende
  oder unvollständige Tage (`data/training/entsoe/manifest_load.json`, `day_<Gebiet>`). JAO
  MaxBex und MaxNetPos stündlich, je 10 441 Zeilen, 30.09.2025 22:00 UTC – 09.12.2026 22:00 UTC
  (`data/training/jao/{maxbex,maxnetpos}_core.csv`). EXAA 20.09.2025–09.12.2026 ohne fehlende Tage.
- Das Fenster ist auf 364 Tage begrenzt; mit Wetter ab 26.10.2025 ist es ab Ende Oktober 2026 voll ausgeschöpft.
- `data_coverage.json` ist vom 07.12. und kennt die Open-Meteo-Daten bis 07.12. (Commit `b6cf29fe`) noch nicht.

### 3.2 ICON-D2 aus dem KIT-LSDF

(Inspektion 05./06.12., `scripts/data/inspect_lsdf.py`; Format im Docstring von `extract_lsdf_icon_d2.py`)

- Ein Ordner je Lauf: `YYYYMMDD_HH` (altes Format) bzw. `YYYYMMDD_HH_new` (DWD-v1-Format ab 17.11.2026), je Modell und
  Variable eine ZIP-Datei. Ikosaedergitter, uuid `c6b12daa91ad64045b26c1b6452a2a20`, 542 040 Zellen (`GRID_UUID`, `N_CELLS`).
- Extrahiert (det): `u_10m`, `v_10m`, `aswdir_s`, `aswdifd_s`, `vmax_10m`, `t_2m` als Regionsmittel für c1, c5, c25,
  N1, N2, N3, O, pop_c1, pop_c5 (`KINDS["det"]`). Vorlaufschritte 21−HH bis 47−HH (`leads_for`), also 27 Stundenschritte;
  Strahlung viertelstündlich (105 Schritte = 26 h × 4 + 1; beim DWD-Abruf `fetch_icon_d2_dwd.wanted_steps`).
- Prüfung je GRIB-Nachricht (Gitter, Lauf, Schritt). Vollständigkeit wird nur an den vollen Stundenschritten gemessen:
  fehlt einer, gilt der Lauf als `incomplete`, und die Merkmalsbildung nimmt den nächstälteren Lauf (`run_status`);
  ein fehlender Viertelstundenschritt der Strahlung markiert den Lauf nicht. Im Manifest sind 2 Läufe `incomplete` (20251025_09, 20251028_09).
- Ausgabe: eine Parquet-Datei je Lauf (`data/training/lsdf_icon_d2/det/YYYY/YYYYMMDD_HH.parquet`) plus `manifest_runs.csv`.
  Dateistand 08.12.: 03 UTC 173 Läufe (ab 20260619), 06 UTC 408 (ab 20251025), 09 UTC 429 (ab 20251004).
- Regionen (`scripts/data/icon_d2_regions.py`): Land c1/c5/c25 nach Flächenanteil der 0,02°-Clusterpunkte je Zelle;
  Offshore: Zellen im Umkreis von 5 km (`OFFSHORE_RADIUS_KM`) um jeden Park, gewichtet mit der Nennleistung;
  Temperatur bevölkerungsgewichtet (Zensus 1 km). Gewichte `data/training/regions/icon_d2_region_weights.csv.gz`.

### 3.3 Live-Wetter von DWD Open Data

(`scripts/data/fetch_icon_d2_dwd.py`)

- Quelle `opendata.dwd.de/weather/nwp/v1/m/icon-d2/p/<VAR>/r/<lauf>/...`; Läufe bleiben dort ca. 24 h.
- Gleiche Regionsmittelung, gleicher Ausgabepfad und gleiches Manifest wie die LSDF-Extraktion (`write_run`,
  `folder = dwd-opendata`). Ein Lauf wird nur geschrieben, wenn alle Dateien gelistet sind (sonst `not-yet`).
  Download parallel, GRIB-Dekodierung seriell (eccodes-Absturz auf der VM am 06.12.).
- Verfügbarkeit (Winter, n = 1 am 07.12.): 03 UTC vollständig um 05:06, 06 UTC um 08:05 Berlin (Docstring). Am 08.12.
  wurde der 06-UTC-Lauf um 08:21:59 geholt (`manifest_runs.csv`, nur Obergrenze). `datenquellen.md` nennt für das
  alte reguläre Gitter (27.11., n = 1) 05:21 / 08:20.

## 4. Merkmale

### 4.1 Wetter und Merkmalsbildung (`pipeline/features/icon_d1.py`)

| Merkmal | Quelle | Aufbereitung | Entscheidung |
| --- | --- | --- | --- |
| `ws_c5_00..04`, `ws_N1/N2/N3/O` | ICON-D2 10 m | Betrag \|u,v\| je Zelle, Regionsmittel, linear auf 15 min | E4 (LSDF hat keine 100 m) |
| `t2m` | `t_2m`, pop_c1 | °C, linear auf 15 min | E4 |
| `rad_c5_00..04` | `aswdir_s + aswdifd_s` | 15-min-Mittel exakt aus DWDs „Mittel seit Laufstart“; nur Stundenwerte → Klarheitsindex wie bei IFS | E4 |
| `price_lag1/2/7` | SDAC | Preis derselben MTU an d−1, d−2, d−7 | – |
| `load_week_min/max` | ENTSO-E-Wochenlast | Min/Max des Liefertags | E2, E6 (ab 08) |
| `load_de`, `load_nb` | ENTSO-E-Day-Ahead-Last | je MTU | ab 10 |
| `maxbex_imp/exp`, `netpos_min/max` | JAO Core | Stundenwert für alle 4 Viertelstunden | ab 11 (Aggregate vorab festgelegt, nicht abgestimmt) |
| `exaa_lag0` | EXAA | wie ein Preis-Lag | 12 |
| Gas, Kalender | THE, `holidays` | wie D-2 | – |
| keine Böen, keine EPS-Streuung | – | – | E4, E5 |

- Strahlung abgesichert durch `test_irradiance_deaccumulation_quarter_hours` und
  `test_irradiance_hourly_fallback_preserves_hourly_means`.
- **Zwei Tabellen je Cut-off (E1):** `features_<cutoff>.parquet` (Training, Läufe 06 → 03 UTC) und
  `features_<cutoff>_live.parquet` (Lauf des Cut-offs). LEAR und NN trainieren auf der ersten und nehmen die
  Prognosetag-Zeile aus der zweiten, im Backtest und live gleich. `test_train_and_live_tables_differ_only_in_weather`
  prüft das; er braucht den Merkmals-Cache und wird ohne `data/features/` übersprungen (in der Cloud-Kopie ungeprüft).
- Die späten Tabellen sind geschachtelt: jede ist der Vorgänger plus die neuen Spalten (`test_late_feature_columns_nested`;
  Rohwerte `test_load_and_maxbex_values_match_raw`). Beide brauchen die Merkmals-Caches und werden ohne sie übersprungen
  (in der Cloud-Kopie ungeprüft); ohne Cache läuft nur `test_late_cutoffs_add_one_information_each` (Flags, Laufstunden).
- Seit 08.12. (Commit `89e0f870`) kommen die NN-Preistrends (`trend_dm*`, `trend_lag14`) aus der SDAC-Datei statt
  aus den Tabellenzeilen; vorher waren sie nach einem Tag ohne Wetter NaN. Die NN-Backtests liefen vor dieser Änderung;
  laut Commit bleiben definierte Werte gleich (ungeprüft, ob Backtesttage betroffen sind).

### 4.2 LEAR-Designmatrix (`pipeline/lear/cutoff_backtest.py`, `daily_matrix`)

| Block | 07 | 08/09 | 10 | 11 | 12 |
| --- | --- | --- | --- | --- | --- |
| je MTU: Heizgradtage + Strahlung c5 (6 × 96) | 576 | 576 | 576 | 576 | 576 |
| je MTU: Preis-Lags d−1, d−2, d−7 (robust + asinh) | 288 | 288 | 288 | 288 | 288 |
| Wind stündlich, 9 Regionen × 24 | 216 | 216 | 216 | 216 | 216 |
| Gas, dwind Land/Offshore (Tagesspalten) | 3 | 3 | 3 | 3 | 3 |
| Wochenlast Min/Max (Tagesspalten) | – | 2 | 2 | 2 | 2 |
| Day-Ahead-Last je MTU (2 × 96) | – | – | 192 | 192 | 192 |
| MaxBex/Nettoposition je Stunde (4 × 24) | – | – | – | 96 | 96 |
| EXAA von D je MTU (`exaa_d0`, robust + asinh) | – | – | – | – | 96 |
| Wochentag + Feiertag | 7 | 7 | 7 | 7 | 7 |
| **Summe** | **1 090** | **1 092** | **1 284** | **1 380** | **1 476** |

Zerlegung abgeleitet aus dem Code; die Summen decken sich mit `X_shape` in `meta.json`. Die Wochenlast steht als
2 Tagesspalten statt 96 Kopien je MTU, weil `LassoLarsCV` sonst abbrach („exact ties in lars_path“, 07.12.).

### 4.3 NN-Konfiguration (E3, fest)

D-2-Live-Konfiguration ohne `level="exaa"` (`reports/nn_tuning/D-1_<hh>.json`, `D-1_<hh>_point.json`, `final_config`):

- Quantil: `target=level, holdout=last, weight_decay=0.001, conformal, trend, gas=level, dwind`.
- Punkt: `target=level, weight_decay=0.001, loss=mse, bias_shift, dropout=0.1, dwind, gas=level`.
- Backtest: 128-64, 5 Seeds, Fenster 364 Tage; Fit-Median je Seed Punkt 6,22–7,88 s, Quantil 3,72–4,07 s (07–09).
- Die Punkt-NNs haben je 4 Merkmale weniger als die Quantil-NNs (`trend_*`).

## 5. Ergebnisse (Backtest, beschreibend)

### 5.1 Läufe und Zeiträume

| Lauf | Zeitraum | n | Maschine |
| --- | --- | --- | --- |
| NN Punkt + Quantil, alle 6 Cut-offs | 01.09.–30.11.2026 | 91 | Cloud |
| NN Dezember (07–09) | 01.–06.12.2026 | 6 | Cloud (07: `nn_dec.log`; 08/09: `nn_dec2.log`, Neulauf, weil `nn_dec.log` dort nur 2 Tage hat) |
| LEAR D-1_07 | 01.09.–06.12. | 97 | Cloud; Abbruch im SQRA-Schritt (`remodels` fehlte), SQRA danach aus den LEAR-Dateien neu berechnet (`meta.json` `sqra_note`; Skript nicht genannt) |
| LEAR D-1_08 | 01.09.–02.12. (93) + 03.–06.12. angehängt | 97 | Mac; Anhang `append_lear_days.py` (Maschine ungeprüft) |
| LEAR D-1_09 | Sommer bis 24.10. aus D-1_08 (54), Winter ab 25.10. (43 = 39 Winterlauf bis 02.12. + 4 angehängt 03.–06.12.) | 97 | Winterlauf Mac; Anhang `append_lear_days.py` (Maschine nicht vermerkt; CPU-Median Fenster 364 453,26 s spricht eher für die Cloud, ungeprüft); `assemble_d1_09.py` |
| LEAR D-1_10/11/12 | 01.09.–02.12. | 93 | laut Commit-Autor: D-1_10 und D-1_11 Fenster 56/112 Cloud (Claude), D-1_11 Fenster 364 und D-1_12 Teja (vermutlich Mac); nicht in `meta.json` vermerkt |
| SQRA (gepoolt, 60 Kalibriertage) | ab 31.10. | 37 (07–09) / 33 (10–12) | – |

- Entscheidung 07.12. (Teja, Laufzeit; Kommentar in `run_d1_backtests.sh`): LEAR erst ab 01.09., daher SQRA erst ab 31.10.
- LEAR-Schätzer bei 07/08/09 (inkl. Dezember-Anhang) an allen Prognosetagen `LassoLarsCV`, kein Rückfall im Log; für
  10/11/12 sind keine LEAR-Logs im Repo (ungeprüft). CPU-Median je Tag, Fenster 364: Cloud (07) 451,16 s, Mac (08) 261,31 s.
- LEAR-Begrenzung (`clip_forecast`, aus den Logs summiert): 07 Fenster 56: 147 Prognosen an 10 Tagen, Fenster 112: 81 an 3 Tagen;
  08: 167 an 11 / 85 an 4; 09 (Winterlauf): 52 an 2 / 42 an 1.
- D-1_11, Fenster 364: `X_shape` 397 Zeilen statt 391 wie bei 56/112. Die drei Fenster liefen auf verschiedenen
  Merkmals-Commits (laut Git-Historie von `meta.json`: 56 `fe14f230`, 112 `3be9f207`, 364 `8725a03c`; `meta.json`
  behält nur den letzten). Wirkung auf die Prognosen ungeprüft.

### 5.2 D-1_07/08/09: NN gegen naiv und D-2

Herbst, n = 91 (`scripts/analysis/eval_d1.py` → `reports/d1_backtest/summary.json`):

| Modell | RMSE/Tag | RMSE gepoolt | MAE | Bias |
| --- | --- | --- | --- | --- |
| Punkt-NN D-1_07 | 33,32 | 37,65 | 26,86 | −1,36 |
| Punkt-NN D-1_08 | 32,79 | 37,33 | 26,33 | −1,03 |
| Punkt-NN D-1_09 | 32,82 | 37,35 | 26,46 | −0,94 |
| D-2-NN live (Referenz) | 36,78 | 41,14 | 30,50 | −1,59 |
| naiv d-1 | 57,62 | 66,14 | 46,66 | +1,54 |

| Modell | Pinball/Tag | Überdeckung 50 / 95 % | Breite 50 / 95 % |
| --- | --- | --- | --- |
| Quantil-NN D-1_07 | 7,66 | 0,479 / 0,94 | 38,15 / 140,63 |
| Quantil-NN D-1_08 | 7,76 | 0,486 / 0,936 | 38,94 / 142,87 |
| Quantil-NN D-1_09 | 7,79 | 0,486 / 0,937 | 39,01 / 142,99 |
| D-2-NN live (Referenz) | 8,47 | 0,475 / 0,936 | 43,21 / 147,23 |

Nachbarn (beschreibend, ohne Holm; ein Testplan für 07–09 ist nicht festgelegt, Docstring `eval_d1.py`):

| Vergleich | n | Punkt: Gewinn, GW p | Quantil: Gewinn, GW p |
| --- | --- | --- | --- |
| 07 → 08 (Wochenlast; Merkmals-Ablation, keine neue Information) | 91 | +1,61 %, 0,8581 | −1,41 %, 0,6482 |
| 08 → 09 (alle Tage) | 91 | −0,10 %, 1,0 | −0,30 %, 1,0 |
| 08 → 09 nur Winter (06 statt 03 UTC) | 37 | −0,24 %, 1,0 | −0,68 %, 1,0 |
| 07 → 09 | 91 | +1,52 %, 1,0 | −1,71 %, 0,7977 |

Befund: Der 3 h neuere Wetterlauf (08 → 09 im Winter) bringt nichts messbares (−0,24 % / −0,68 %, n = 37); das passt
zur Erwartung in Hypothese A („ein neuerer Wetterlauf allein nicht“), ist aber nur beschreibend.

### 5.3 Alle Cut-offs und Modelle auf gemeinsamen Tagen

(`scripts/analysis/eval_d1_overview.py` → `reports/d1_backtest/overview.json`; LEAR Ø3 = Mittel der Fenster
56/112/364, Ø2 = Mittel 56/112; Ensemble = Mittel NN + SQRA wie live; Quantil-Ensemble quantilweise, sortiert)

**Punkt, Herbst 01.09.–30.11., n = 91** (RMSE pro Tag, Bias in Klammern)

| Cut-off | Punkt-NN | LEAR Ø3 | LEAR Ø2 |
| --- | --- | --- | --- |
| D-1_07 | 33,32 (−1,36) | 33,18 (+7,53) | 36,58 |
| D-1_08 | 32,79 (−1,03) | 32,52 (+6,57) | 34,97 |
| D-1_09 | 32,82 (−0,94) | 32,42 (+6,70) | 34,95 |
| D-1_10 | 31,80 (−0,79) | 31,30 (+1,50) | 34,46 |
| D-1_11 | 32,00 (−1,47) | 31,38 (+1,46) | 34,61 |
| D-1_12 | 21,26 (−0,69) | 17,84 (+1,38) | 18,82 |
| naiv d-1 | 57,62 (+1,54) | | |
| EXAA-naiv (erst ab 12:00 zulässig) | 18,67 (+0,58) | | |

**Punkt, 31.10.–30.11., n = 31** (in `overview.json` „november“)

| Cut-off | Punkt-NN | LEAR Ø3 | SQRA-Median | Ensemble Punkt |
| --- | --- | --- | --- | --- |
| D-1_07 | 31,31 (−3,24) | 30,11 (+12,82) | 28,81 (+5,23) | 26,91 (+0,99) |
| D-1_08 | 30,71 (−3,56) | 30,59 (+10,17) | 29,88 (+3,50) | 26,69 (−0,03) |
| D-1_09 | 30,71 (−3,23) | 30,25 (+10,66) | 29,33 (+3,97) | 26,43 (+0,37) |
| D-1_10 | 30,41 (−4,15) | 28,32 (−2,66) | 27,51 (−2,06) | 26,63 (−3,11) |
| D-1_11 | 31,30 (−4,08) | 28,25 (−2,60) | 27,52 (−2,25) | 26,44 (−3,16) |
| D-1_12 | 22,00 (−3,57) | 18,45 (+2,54) | 18,26 (+2,43) | 19,08 (−0,57) |
| naiv d-1 | 51,15 (−0,53) | | | |
| EXAA-naiv | 18,55 (+3,24) | | | |

**Quantile, Herbst, n = 91 (nur Quantil-NN)**

| Cut-off | Pinball/Tag | Überdeckung 50 / 95 % | Breite 95 % |
| --- | --- | --- | --- |
| D-1_07 | 7,66 | 0,479 / 0,94 | 140,63 |
| D-1_08 | 7,76 | 0,486 / 0,936 | 142,87 |
| D-1_09 | 7,79 | 0,486 / 0,937 | 142,99 |
| D-1_10 | 7,60 | 0,498 / 0,94 | 139,72 |
| D-1_11 | 7,54 | 0,508 / 0,936 | 140,15 |
| D-1_12 | 4,45 | 0,474 / 0,943 | 86,56 |

**Quantile, 31.10.–30.11., n = 31** (Pinball / Überdeckung 50 % / Überdeckung 95 % / Breite 95 %)

| Cut-off | Quantil-NN | SQRA | Ensemble |
| --- | --- | --- | --- |
| D-1_07 | 7,91 / 0,521 / 0,929 / 144,09 | 7,09 / 0,555 / 0,972 / 144,24 | 6,73 / 0,578 / 0,968 / 144,16 |
| D-1_08 | 7,85 / 0,528 / 0,931 / 147,81 | 7,24 / 0,532 / 0,972 / 145,52 | 6,76 / 0,572 / 0,974 / 146,67 |
| D-1_09 | 7,91 / 0,531 / 0,935 / 147,83 | 7,17 / 0,542 / 0,967 / 146,29 | 6,75 / 0,567 / 0,974 / 147,06 |
| D-1_10 | 7,63 / 0,543 / 0,946 / 143,82 | 6,71 / 0,564 / 0,971 / 142,31 | 6,44 / 0,593 / 0,98 / 143,06 |
| D-1_11 | 7,80 / 0,581 / 0,938 / 146,01 | 6,71 / 0,562 / 0,967 / 144,72 | 6,50 / 0,624 / 0,98 / 145,36 |
| D-1_12 | 4,94 / 0,440 / 0,943 / 95,28 | 4,74 / 0,472 / 0,93 / 84,56 | 4,60 / 0,472 / 0,948 / 89,92 |

Befunde (In-Sample):

- 07–11: Punkt-NN und LEAR Ø3 liegen im Herbst 0,14–0,62 €/MWh RMSE/Tag auseinander; NN gegen LEAR Ø3 bei 07/08/09
  −0,42 / −0,81 / −1,22 % (GW p = 1,0 je, n = 91; `lear_vs_nn.json`). LEAR unterschätzt bei 07–09 um +6,57 bis
  +7,53 €/MWh, ab 10 nur noch um ca. +1,5 (die Day-Ahead-Last korrigiert das Niveau). Das NN überschätzt leicht
  (07–11: −0,79 bis −1,47; 12: −0,69).
- Ensemble im November: Punkt bei 07–11 jeweils kleinster RMSE (26,43–26,91), bei 12 nicht (19,08 vs. SQRA-Median 18,26).
  Gegen das Punkt-NN bei 07/08/09 +14,03 / +13,10 / +13,95 % (GW p 0,0901 / 0,1272 / 0,1378; t p 0,0131 / 0,0221 / 0,0224),
  gegen SQRA-Median +6,58 / +10,69 / +9,90 % (GW p 0,5743 / 1,0 / 1,0) (`lear_vs_nn.json`, `sqra_period`).
- Quantil-Ensemble hat an allen sechs Cut-offs den kleinsten Pinball (n = 31). SQRA und Ensemble überdecken bei 07–11
  das 95-%-Intervall zu stark (0,967–0,98), bei 50 % ebenfalls (0,532–0,624). Das Quantil-NN liegt bei 95 % an
  08–11 näher am Soll (0,931–0,946), bei 07 unterdeckt es (0,929; Ensemble 0,968 liegt dort näher an 0,95).
  Schmaler ist nicht besser: Pinball immer mit Überdeckung lesen.

### 5.4 Hypothese A: Nachbarschritte 09 → 10 → 11 → 12

Vorab festgelegt: Schrittliste und Testmethode in `scripts/analysis/eval_d1_late.py` (Commit `76ae3de2`,
08.12. 01:13 UTC, vor dem Commit der NN-Ergebnisse `45e8d497` 01:31 UTC und vor allen LEAR-Läufen; belegt ist nur die
Commit-Reihenfolge). Verlust: Punkt RMSE/Tag, Quantil Pinball/Tag; GW zweiseitig, Holm über die 3 Schritte je Modell,
dazu gepaarter t-Test. Quelle `reports/d1_backtest/late_cutoffs_order0812.json` (`<modell>.steps`).
**Achtung (09.12.):** Die Zahlen in 5.3–5.6 gehören zur Reihenfolge vom 08.12.; das dortige D-1_10 (09 + Last) heißt
seit dem Tausch D-1_10L (Ergebnisse unter `results/*/D-1_10L/`). Die neue Schrittfolge 09 → 10 MaxBex → 11 Last → 12
EXAA ist vorab in `eval_d1_late.py` festgeschrieben (Commit `fffd60b2`, vor dem Backtest des neuen D-1_10).

**Neue Reihenfolge (ab 09.12., gilt für die Arbeit)**, `reports/d1_backtest/late_cutoffs.json`; neues D-1_10 = 09 + MaxBex,
LEAR/SQRA auf dem Mac (01.09.–08.12., 99 Tage, 1 188 Spalten), NN 01.09.–30.11.; In-Sample-Charakter wie oben:

| Modell (Tage, n) | 09 → 10 MaxBex: Gewinn, GW p, Holm p | 10 → 11 Day-Ahead-Last | 11 → 12 EXAA |
| --- | --- | --- | --- |
| Punkt-NN (Herbst, 91) | +0,38 %, 0,1021, 0,2042 | +2,12 %, 0,9063, 0,9063 | +33,57 %, < 0,0001, < 0,0001 |
| Quantil-NN (Herbst, 91) | +1,12 %, 1,0, 1,0 | +2,09 %, 0,238, 0,476 | +40,91 %, < 0,0001, < 0,0001 |
| LEAR Ø3 (Herbst, 91) | +0,07 %, 1,0, 1,0 | +3,14 %, 0,6652, 1,0 | +43,15 %, < 0,0001, < 0,0001 |
| SQRA-Median (Nov., 31) | +0,4 %, 0,3658, 0,7316 | +5,79 %, 1,0, 1,0 | +33,64 %, 0,0401, 0,1203 |
| SQRA Quantil (Nov., 31) | +0,54 %, 0,7643, 1,0 | +5,98 %, 0,9164, 1,0 | +29,31 %, 0,0055, 0,0165 |
| Ensemble Punkt (Nov., 31) | +1,31 %, 1,0, 1,0 | −1,39 %, 0,7186, 1,0 | +27,85 %, 0,0578, 0,1734 |
| Ensemble Quantil (Nov., 31) | +2,42 %, 0,3344, 0,6688 | +1,33 %, 0,4362, 0,6688 | +29,31 %, 0,0396, 0,1188 |

RMSE/Tag Punkt-NN 09/10/11/12: 32,82 / 32,69 / 32,00 / 21,26; Pinball/Tag Quantil-NN 7,79 / 7,70 / 7,54 / 4,45 (Überdeckung
95 % 0,937 / 0,937 / 0,936 / 0,943). Befund: MaxBex bringt in keinem Modell messbar etwas (0,07–2,42 %, Holm p ≥ 0,20), die
Day-Ahead-Last 2–6 % ohne Signifikanz, EXAA bleibt der einzige große Schritt. Die Erwartung von Hypothese A für die Last
ist auch in der neuen Reihenfolge nicht bestätigt. Die Tabelle darunter ist die Reihenfolge vom 08.12. (Referenz).

| Modell (Tage, n) | 09 → 10 Day-Ahead-Last: Gewinn, GW p, Holm p | 10 → 11 MaxBex | 11 → 12 EXAA |
| --- | --- | --- | --- |
| Punkt-NN (Herbst, 91) | +3,12 %, 0,1216, 0,2432 (t p 0,0383) | −0,65 %, 0,264, 0,264 | +33,57 %, < 0,0001, < 0,0001 |
| Quantil-NN (Herbst, 91) | +2,42 %, 0,8167, 1,0 | +0,78 %, 1,0, 1,0 | +40,91 %, < 0,0001, < 0,0001 |
| LEAR Ø3 (Herbst, 91) | +3,46 %, 0,546, 0,662 | −0,26 %, 0,331, 0,662 | +43,15 %, < 0,0001, < 0,0001 |
| SQRA-Median (Nov., 31) | +6,2 %, 1,0, 1,0 | −0,04 %, 1,0, 1,0 | +33,64 %, 0,0401, 0,1203 |
| SQRA Quantil (Nov., 31) | +6,51 %, 0,7858, 0,8334 | −0,03 %, 0,4167, 0,8334 | +29,31 %, 0,0055, 0,0165 |
| Ensemble Punkt (Nov., 31) | −0,76 %, 0,3549, 0,7098 | +0,7 %, 1,0, 1,0 | +27,85 %, 0,0578, 0,1734 (t p 0,0143) |
| Ensemble Quantil (Nov., 31) | +4,7 %, 0,4872, 0,9744 | −1,03 %, 1,0, 1,0 | +29,31 %, 0,0396, 0,1188 (t p 0,0035) |

- 10 → 11 nur Wintertage ab 25.10. (gleicher Wetterlauf, n = 37): Punkt-NN −2,51 % (GW p 1,0), Quantil-NN −2,04 %
  (0,3941), LEAR −0,43 % (1,0) (`D-1_10->D-1_11_winter_only`).
- 09 → 12 gesamt (n = 91): Punkt-NN +35,23 %, Quantil-NN +42,79 %, LEAR +44,97 % (GW p < 0,0001).

Befund:
- **EXAA** ist der einzige große Schritt; nach Holm signifikant für Punkt-NN, Quantil-NN, LEAR (n = 91) und SQRA
  Quantil (n = 31), nicht für SQRA-Median und die Ensembles (n = 31; Holm p 0,1203 / 0,1734 / 0,1188).
- **Day-Ahead-Last** verbessert alle Modelle außer dem Ensemble Punkt um 2,4–6,5 %, aber in keinem nach Holm signifikant
  (Holm p ≥ 0,2432). Die Erwartung von Hypothese A („Last-Ankunft verbessert signifikant“) ist im Backtest nicht bestätigt.
- **MaxBex** ändert nichts messbar (−1,03 bis +0,78 %; im Winter −2,51 bis −0,43 %).
- Auffällig: Der GW-Test meldet oft p = 1,0 und weicht teils stark vom t-Test ab (z. B. Ensemble Punkt EXAA 0,0578
  vs. 0,0143). Die zweiseitige Kappung `min(1, 2·min(p))` erklärt nur einen Teil; Implementierung methodisch ungeprüft.

### 5.5 Hypothese B: LEAR gegen NN am EXAA-Schritt (nicht getestet)

Der vorgesehene Test (pro Tag Verbesserung LEAR minus Verbesserung NN, Mittelwert > 0) ist **nicht gerechnet**.
Abgeleitet aus den Tagesmitteln (gleiche Tage, daher Differenz der Mittel = Mittel der Tagesdifferenzen; ohne Signifikanz):

| Vergleich | Verbesserung LEAR-Seite | Verbesserung NN | Differenz |
| --- | --- | --- | --- |
| Punkt, Herbst n = 91 (LEAR Ø3 vs. Punkt-NN) | 31,38 → 17,84 = 13,54 €/MWh (43,15 %) | 32,00 → 21,26 = 10,74 (33,57 %) | +2,80 €/MWh, Richtung B |
| Punkt, Nov. n = 31 (LEAR Ø3 vs. Punkt-NN) | 28,25 → 18,45 = 9,79 (34,67 %) | 31,30 → 22,00 = 9,30 (29,72 %) | +0,49 €/MWh |
| Quantil, Nov. n = 31 (SQRA vs. Quantil-NN) | 6,71 → 4,74 = 1,97 (29,31 %) | 7,80 → 4,94 = 2,85 (36,60 %) | −0,89, gegen B |

Differenzen aus den ungerundeten Mitteln berechnet (z. B. LEAR Nov. 28,2457 → 18,4535; Quantil-NN 7,7984 → 4,9440);
aus den gerundeten Anzeigewerten ergeben sich teils ±0,01 abweichende Werte. Punkt zeigt in Richtung B, Quantil (nur n = 31) dagegen. Ein SQRA-Vergleich über den ganzen Herbst ist nicht möglich
(SQRA erst ab 31.10.).

### 5.6 Benchmark EXAA-naiv bei 12:00

(`late_cutoffs_order0812.json` → `benchmarks_point`)

| Modell bei D-1_12 | n | RMSE/Tag EXAA-naiv → Modell | Gewinn | GW p |
| --- | --- | --- | --- | --- |
| Punkt-NN | 91 | 18,67 → 21,26 | −13,85 % | 1,0 (t p 0,5431; an 25,3 % der Tage besser) |
| LEAR Ø3 | 91 | 18,67 → 17,84 | +4,44 % | 0,634 |
| SQRA-Median | 31 | 18,55 → 18,26 | +1,55 % | 0,7635 |
| Ensemble Punkt | 31 | 18,55 → 19,08 | −2,85 % | 1,0 |

Kein Modell schlägt EXAA-naiv signifikant; Punkt-NN (−13,85 %) und Punkt-Ensemble (−2,85 %) sind im Mittel schlechter. Für E8 bei 12:00 relevant.

Variante `level="exaa"` bei D-1_12 (Anker = EXAA-Tagesmittel von D statt letzter SDAC-Tag; nicht vorab gelistet,
nur Herbst, `variant_level_exaa_D-1_12`): Punkt RMSE 21,26 → 20,53 (+3,43 %, GW p 0,5472), Quantil Pinball 4,45 → 4,46
(−0,2 %, GW p 1,0). Laut Commit `7e3e6748` nicht übernommen; eine Entscheidung von Teja dazu ist nicht dokumentiert
(der Punkt-Gewinn liegt über 2 %, aber die Variante war nicht vorab festgelegt und lief nur auf gesehenen Tagen).

### 5.7 Dezember-Check 07–09 (01.–06.12.2026, n = 6)

(`scripts/analysis/eval_d1_december.py` → `december.json`; Abb. `reports/d1_backtest/december_mtu.png`, `autumn_daily.png`,
`scripts/analysis/plot_d1_december.py`; keine Tests wegen n = 6. Für LEAR/SQRA echte Out-of-Sample-Tage der D-1-Modelle;
die Tage wurden vorher in der D-3/D-2-Analyse angesehen.)

| RMSE/Tag (Bias) | D-1_07 | D-1_08 | D-1_09 |
| --- | --- | --- | --- |
| Punkt-NN | 108,34 (+17,90) | 101,30 (+5,79) | 100,45 (+5,23) |
| SQRA-Median | 80,12 (+26,43) | 83,74 (+25,98) | 81,82 (+23,62) |
| LEAR Ø3 | 80,21 (+35,10) | 83,25 (+33,38) | 81,43 (+32,00) |
| Punkt-Ensemble | 83,54 (+22,16) | 82,19 (+15,89) | 81,01 (+14,42) |
| naiv d-1 | 148,50 (+1,16) | 148,50 (+1,16) | 148,50 (+1,16) |

| Pinball/Tag; Überdeckung 50/95 %; Breite 95 % | D-1_07 | D-1_08 | D-1_09 |
| --- | --- | --- | --- |
| Quantil-NN | 30,40; 0,340/0,811; 259,19 | 30,05; 0,342/0,812; 259,44 | 29,39; 0,359/0,826; 262,92 |
| SQRA | 23,75; 0,408/0,847; 182,13 | 24,44; 0,389/0,849; 182,37 | 23,86; 0,382/0,858; 183,71 |
| Quantil-Ensemble | 26,49; 0,373/0,809; 220,66 | 26,59; 0,351/0,809; 220,91 | 25,89; 0,332/0,812; 223,32 |

- Preisspitze 03.12.: Tagesmittel 558,0, Maximum 994,2 €/MWh; alle Modelle unterschätzen stark (D-1_08 Tagesbias
  Prognose − wahr: NN −200,08, SQRA −199,03). Am 05.12. (Tagesmittel 272,4) überschätzt das Punkt-NN deutlich
  (D-1_08: RMSE 161,95, Bias Prognose − wahr +153,50; SQRA 54,00 / +46,57). Achtung: `december.json` → `per_day` nutzt
  Prognose − wahr.
- Alle Modelle unterdecken (95 %: 0,809–0,858). SQRA hat in den Quantilen an allen drei Cut-offs den kleinsten Pinball.

### 5.8 Windvarianten 120 m (vorab registriert 07.12., nicht übernommen)

Liste und Regel vor jedem Ergebnis festgelegt (`reports/d1_backtest/wind120_preregistration.md`, Commit `24cf6e29`
22:07 UTC; Auswertungsskript `7832b487` 22:09; erste Ergebnisse `bbb93bf9` 22:22; Präregistrierung und Skript haben
je nur einen Commit).

- Varianten je Cut-off 07/08/09: `a` 10 m (Referenz; Trainingsläufe 06 → 03 → 09 UTC, dadurch ab 05.10.2025),
  `w` 120 m (Open-Meteo, sonst 10 m × festes Verhältnis Region × Monat × UTC-Stunde, Entscheidung B, Teja 07.12.),
  `p` wie `w`, aber Kapazitätsfaktor einer generischen Leistungskurve (Einschalt 3, Nenn 12, Abschalt 25 m/s;
  `pipeline/features/wind120.py`).
- Regel: Herbstgewinn ≥ +2 % und Dezembergewinn ≥ −2 % (Verluste über die Cut-offs gemittelt), beim Quantil-NN
  zusätzlich Herbst-Überdeckung 95 % ≥ 0,90 (`eval_d1_wind_variants.py`).
- Verhältnis B (`reports/d1_backtest/wind120_ratio.json`, `scripts/analysis/fit_wind120_ratio.py`): angepasst auf
  03.04.–30.11.2026 (06 UTC), Dezember–März übernehmen den November. Spannweite Land 1,3277–2,886, Offshore 1,058–1,6727;
  Prüfung In-Sample (2 185 Stunden) RMSE Land 0,67–0,90 m/s, Offshore 0,88–1,15 m/s. Variante A (ein Verhältnis je
  Region × Stunde) war außerhalb der Stichprobe offshore um +1,02 bis +1,53 m/s verzerrt und wurde verworfen.

Ergebnis gepoolt über 07/08/09 (`reports/d1_backtest/wind_variants.json`; Herbst n = 91 je Cut-off, Dezember n = 6):

| Modell | Variante | Gewinn Herbst | Gewinn Dezember | Überdeckung 95 % Herbst | Regel erfüllt |
| --- | --- | --- | --- | --- | --- |
| Punkt-NN | `w` | +0,87 % | −8,03 % | – | nein |
| Punkt-NN | `p` | −1,86 % | −7,42 % | – | nein |
| Quantil-NN | `w` | −1,87 % | −5,40 % | 0,939 | nein |
| Quantil-NN | `p` | −3,26 % | −4,14 % | 0,937 | nein |
| LEAR D-1_08 | `a`/`p` | nicht gelaufen | – | – | keine Auswertung |

Folge: alle Modelle bleiben bei 10 m (E4). Die Varianten-Cut-offs `D-1_0<h>{a,w,p}` bleiben im Code, Standard aus;
live nutzt weder Open-Meteo noch `wind120`. Vorbehalt: Verhältnis B ist auf dem Wetter der Herbst-Testtage angepasst,
ein Vorteil von `w` im Herbst wäre eher überschätzt.

### 5.9 Optimierung D-1_12: EXAA-Alter, EXAA-Niveau, Vortags-Spread (vorab registriert 15.12., Branch `claude/optimization`)

Ziel (Teja 15.12.): D-1_12 ist das Flaggschiff und wird zuerst optimiert; Ziel RMSE pro Tag < 10 im Challenge-Zeitraum.

**Motivation** (Live-Analyse 15.12., Arena-Daten und Backtest-Dateien; die Auswerteskripte liegen noch nicht im Repo,
Zahlen daher im Sinne der Konventionen vorläufig):
- Live D-1_12, Liefertage 10.–15.12. (n = 6), Mittel der Tages-RMSE (= Arena-Wertung, nachgerechnet): EXAA-naiv 18,41,
  BigG (SQRA) 20,18, EnergyMaxxer (Ensemble) 23,13, dryButter (NN) 27,85. Ohne Montag 14.12. (n = 5): EXAA-naiv 9,22,
  BigG 12,18, EnergyMaxxer 13,99, dryButter 17,78.
- Montag 14.12.: EXAA-Preis aus der Freitagsauktion, Tagesmittel 256 gegenüber SDAC 200; RMSE BigG 60,19, dryButter 78,19.
- Backtest Herbst (n = 91, je Wochentag n = 13), Punkt-NN RMSE pro Tag: Montag 37,76, Di–Fr 12,9–14,7;
  mit `level="exaa"` Montag 36,77, gesamt 21,26 → 20,53. Das EXAA-Niveau allein hilft den Montagen kaum.
- Tagesspread SDAC − EXAA-Preis am Montag gegen den Sonntag: r = 0,48, Steigung 0,84 (n = 63); Sonntag gegen Samstag
  r = 0,43; Dienstag 0,24, Mittwoch −0,08.

**Neue Merkmale** (`pipeline/nn/features.py`, `pipeline/features/exaa.py`; nur NN, nur wenn `exaa_lag0` vorhanden ist,
d. h. D-1_12; Standard aus, `Config.as_dict` lässt die neuen Schalter im Standard weg, damit gespeicherte Nachtmodelle
weiter passen):

| Schalter | Eingänge | Bedeutung |
| --- | --- | --- |
| `exaa_age=True` | `exaa_age`, `exaa_stale` | Tage zwischen Auktion und Liefertag (Di–Sa 1, So 2, Mo 3, nach Feiertagen mehr); Dummy Alter ≥ 2 |
| `exaa_spread=True` | `exspread1`, `exspread1_daymean` | SDAC(D-1) − EXAA-Preis(D-1) je Viertelstunde und Tagesmittel; zum Cut-off bekannt |
| `level="exaa_fresh"` | – | Niveau = EXAA-Tagesmittel von D, wenn Alter = 1, sonst SDAC-Tagesmittel D-1 |

Auktionskalender (`exaa.auction_age`): Auktion an österreichischen Werktagen (Mo–Fr, kein Feiertag laut `holidays.Austria`),
die letzte Auktion ≤ D-1 deckt D. **Annahme, ungeprüft** (exaa.at aus der Cloud nicht erreichbar): Der Werktag vor einem
Feiertag versteigert alle Tage bis zum nächsten Werktag; 24.12. und 31.12. zählen als Werktage. Beispiele: 09.12.2026 Alter 2
(08.12. Feiertag AT), 26.12. 2, 27.12. 3, 28.12. 4. Tests: `tests/test_features_exaa.py`.

**Varianten** (je Punkt- und Quantil-NN, Basis = `final_config` aus `reports/nn_tuning/D-1_12[_point].json`):

| Variante | Inhalt |
| --- | --- |
| V0 | aktuelle Konfiguration |
| V1 | V0 + `level="exaa"` |
| V2 | V1 + `exaa_age` |
| V3 | V2 + `exaa_spread` |
| V4 | V3, aber `level="exaa_fresh"` |

**Regel** (vor jedem Ergebnis, `scripts/analysis/nn_d1_12_exaa_age.py`): Tagesmengen Sommer 05.06.–31.08.2026 (n = 88,
bisher für keine D-1_12-Entscheidung benutzt), Herbst 01.09.–30.11. (n = 91, gesehen), Dezember 01.–14.12. (n = 14, Kontrolle,
teils live gesehen). Übernahme live, wenn (Sommer ≥ +2 % und Herbst ≥ −2 %) oder (Herbst ≥ +2 % und Sommer ≥ −2 %), zusätzlich
Dezember ≥ −2 % und beim Quantil-NN Herbst-Überdeckung 95 % ≥ 0,90; unter mehreren zulässigen gewinnt der größere
Mittelwert aus Sommer- und Herbstgewinn. GW zweiseitig mit Holm über 4 Vergleiche je Modell und Tagesmenge. Beschreibend
(ohne Entscheidung): Tage mit veraltetem EXAA (Alter ≥ 2) gegen frische Tage. LEAR bekommt dieselbe Information erst, wenn
eine NN-Variante übernommen wird (Fairness-Regel).

**Läufe:** auf Tejas Mac (`python scripts/analysis/nn_d1_12_exaa_age.py run`, dann `evaluate`), Ergebnisse
`results/nn_backtest/D-1_12/[point/]exaa_age/V0–V4/`, Auswertung `reports/nn_tuning/D-1_12_exaa_age.json` (Mac-Lauf,
Commit `4e007e5`). Sommer n = 86: 19./20.06. fehlen in allen Läufen (Lücke der Trainingstabelle).

**Ergebnis** (Gewinn gegenüber V0; Punkt RMSE pro Tag, Quantil Pinball pro Tag; GW zweiseitig, Holm über 4 Vergleiche):

| Modell | Variante | Sommer | Herbst | Dezember | GW Herbst p (Holm) | Regel |
| --- | --- | --- | --- | --- | --- | --- |
| Punkt-NN | V1 | −1,74 % | +3,45 % | +21,8 % | 0,54 (1,0) | ja |
| Punkt-NN | V2 | −0,42 % | +3,72 % | +17,1 % | 0,56 (1,0) | ja |
| Punkt-NN | V3 | −1,60 % | +3,11 % | +16,4 % | 0,31 (0,92) | ja |
| Punkt-NN | **V4** | +0,74 % | +4,08 % | +11,0 % | 0,039 (0,16) | **ja, gewählt** |
| Quantil-NN | V1 | +3,18 % | −0,26 % | +11,9 % | 1,0 (1,0) | ja |
| Quantil-NN | V2 | +4,92 % | +2,47 % | +9,5 % | 0,82 (1,0) | ja |
| Quantil-NN | V3 | +4,23 % | +0,72 % | +7,8 % | 0,99 (1,0) | ja |
| Quantil-NN | **V4** | +4,81 % | +4,40 % | +9,3 % | 0,052 (0,21) | **ja, gewählt** |

Absolut: Punkt-NN V0 → V4 Sommer 18,28 → 18,15, Herbst 21,24 → 20,38, Dezember 48,05 → 42,77; Quantil-NN Pinball Sommer
3,86 → 3,68, Herbst 4,47 → 4,27, Dezember 10,46 → 9,49; Überdeckung 50/95 % Herbst V4 0,479/0,942 (V0 0,471/0,943),
Breite 95 % 86,6 → 77,5. Kein Vergleich ist nach Holm signifikant.

Veraltetes EXAA (Alter ≥ 2) gegen frische Tage, gepoolt über alle drei Mengen (59 / 132 Tage): Punkt-NN V0 25,42 / 20,29,
V4 24,12 / 19,62; Quantil-NN V0 5,45 / 4,27, V4 5,18 / 4,03. Die Lücke zwischen veralteten und frischen Tagen bleibt
fast gleich: Die neuen Merkmale verbessern beide Tagesarten etwas, lösen das Montagsproblem aber nicht (Herbst Montag
Punkt-NN 37,8 → 36,7, n = 13). Liefertag 14.12. (Montag): Punkt-NN 74,7 → 69,0, Quantil-Median 58,4 → 49,4, EXAA-naiv 64,3.

Einordnung gegen Benchmarks (beschreibend, `scripts/analysis/nn_d1_12_exaa_age.py` liefert nur die NN-Zahlen; Rest aus
den Backtest-Dateien nachgerechnet, Skript folgt): Herbst EXAA-naiv 18,67, LEAR Ø3 17,84, Quantil-NN-Median V4 18,51,
Punkt-NN V4 20,38, (Quantil-Median V4 + LEAR Ø3 + EXAA-naiv)/3 17,01. Das Punkt-NN bleibt schlechter als EXAA-naiv,
im Sommer deutlich (18,15 gegen 15,51).

Auffällig, ungeprüft: Liefertag 09.12. (Alter 2 wegen Feiertag 08.12. in AT) verschlechtert sich mit V4 (Punkt 18,3 → 34,2),
EXAA-naiv trifft den Tag aber gut (10,5). Möglich ist, dass die EXAA am 08.12. doch eine Auktion hatte und die
Kalenderannahme dort falsch ist; mit dem EXAA-Handelskalender prüfen.

Entscheidung live: offen, wartet auf Tejas OK (Regel wählt V4 für beide NNs).

### 5.10 Nachtrunde D-1_12 (vorab registriert 15.12., Cloud, Herbst + Dezember)

Teja 15.12.: über Nacht weitere Versionen testen, zur Zeitersparnis nur 01.09.–14.12.2026 (Herbst n = 91 gesehen,
Dezember n = 14). Liste und Regel vor jedem Ergebnis in `scripts/analysis/nn_d1_12_night.py` (Docstring):
Basis V4 aus 5.9; Punkt-NN P1 ohne Bias-Shift, P2 ohne Bias-Shift und Dropout, P3 Residualziel y − EXAA-Preis je
Viertelstunde (`level="exaa_mtu"`), P4 dasselbe mit geglättetem EXAA (`level="exaa_smooth"`), P5 `half_life=90`;
Quantil-NN Q1 `exaa_mtu`, Q2 `exaa_smooth`, Q3 `half_life=90`; Einreichungsmischungen B0–B7 aus Punkt-NN,
Quantil-Median, LEAR Ø3 (Dezember aus einem LEAR-Lauf 03.–14.12. in der Cloud, `results/cutoff_backtest/D-1_12/dec`)
und EXAA-naiv. Regel: Herbst ≥ +2 % und Dezember ≥ −2 %, Quantil zusätzlich Überdeckung 95 % ≥ 0,90; Mischungen
gegen B2 (Struktur des Live-Ensembles). Ergebnis: `reports/nn_tuning/D-1_12_night.json`. Keine Live-Änderung ohne Teja.

**Ergebnis (Lauf 15.12. abends, Cloud, alle Läufe rc = 0; `reports/nn_tuning/D-1_12_night.json`).** Alle Tage gesehen,
In-Sample-Charakter; kein Vergleich nach Holm signifikant.

Punkt-NN, RMSE pro Tag (Gewinn ggü. P0 = V4):

| Variante | Herbst (n = 91) | Gewinn | GW p (Holm) | Dezember (n = 14) | Gewinn | Herbst stale (n = 27) / frisch (n = 64) |
|---|---|---|---|---|---|---|
| P0 V4 | 20,29 | – | – | 42,71 | – | 28,60 / 16,79 |
| P1 ohne Bias-Shift | 19,90 | +2,0 % | 0,92 (1,0) | 42,75 | −0,1 % | 28,51 / 16,26 |
| P2 ohne Bias-Shift, Dropout 0 | 20,95 | −3,2 % | 0,18 (0,71) | 42,17 | +1,3 % | 29,80 / 17,22 |
| P3 Residual y − EXAA | 19,26 | +5,1 % | 0,90 (1,0) | 35,43 | +17,0 % | 28,65 / 15,31 |
| **P4 Residual, EXAA geglättet** | **18,71** | **+7,8 %** | 0,46 (1,0) | **35,46** | **+17,0 %** | 27,44 / 15,03 |
| P5 `half_life=90` | 21,01 | −3,5 % | 0,046 (0,23) | 42,71 | 0,0 % | 29,78 / 17,31 |

Zulässig P3, P4 (P1 knapp unter +2 %) → Regel wählt **P4**. Der Gewinn kommt fast nur von Tagen mit frischem EXAA
(16,79 → 15,03); an Tagen mit veraltetem EXAA kaum (28,60 → 27,44).

Quantil-NN, Pinball pro Tag: Q0 4,279 (Herbst) / 9,461 (Dezember); Q1 −0,2 % / −11,3 %, Q2 +2,4 % / −10,2 %,
Q3 −1,6 % / −3,3 % → **keine Variante zulässig, Q0 bleibt**. Auffällig: Q1/Q2 haben im Dezember 95-%-Breiten von
544 bzw. 482 €/MWh (Q0 121) bei Überdeckung 0,90/0,89; das Residualziel bläht die konforme Kalibrierung (CQR) auf
einzelnen Dezembertagen auf. Ursache nicht untersucht.

Mischungen, RMSE pro Tag (Gewinn ggü. B2):

| Mischung | Herbst (n = 91) | ggü. B2 | Dezember (n = 14) | ggü. B2 | Herbst stale / frisch |
|---|---|---|---|---|---|
| B0 Punkt-NN | 20,29 | −14,7 % | 42,71 | −15,7 % | 28,60 / 16,79 |
| B1 Quantil-Median | 18,52 | −4,6 % | 38,16 | −3,4 % | 26,62 / 15,10 |
| B2 (P0 + LEAR)/2 | 17,70 | – | 36,92 | – | 25,97 / 14,21 |
| B3 (Q0 + LEAR)/2 | 17,09 | +3,5 % | 35,04 | +5,1 % | 25,22 / 13,66 |
| B4 (Q0 + LEAR + EXAA)/3 | 17,02 | +3,8 % | 33,55 | +9,1 % | 26,02 / 13,23 |
| B5 (P0 + LEAR + EXAA)/3 | 17,29 | +2,3 % | 34,61 | +6,3 % | 26,36 / 13,46 |
| **B6 wie B4, an stale-Tagen ohne EXAA** | **16,78** | **+5,2 %** | **33,37** | **+9,6 %** | 25,22 / 13,23 |
| B7 (LEAR + EXAA)/2 | 17,26 | +2,5 % | 34,27 | +7,2 % | 26,89 / 13,19 |

B3–B7 erfüllen die Regel, B6 ist in beiden Zeiträumen am besten (GW gegen B2 Herbst p = 0,20, Holm 1,0). Die
Mischungen nutzen noch P0, nicht P4 → Runde 2. Dezember-Niveau (33–43) ist deutlich höher als im Herbst; die ersten
Dezembertage hatten große Fehler bei allen Modellen.

### 5.11 Nachtrunde 2 D-1_12 (vorab registriert 15.12. nach Runde 1, vor jedem Ergebnis)

Liste und Regel im Docstring von `scripts/analysis/nn_d1_12_night2.py`: Punkt-NN auf Basis P4: P6 ohne Bias-Shift,
P7 `level="exaa_smooth_fresh"` (geglätteter EXAA-Anker nur bei eintägigem EXAA, sonst SDAC-Niveau; neue Option in
`pipeline/nn/features.py`); Mischungen mit P4 gegen B6: C1 (P4 + LEAR)/2, C2 (P4 + LEAR + EXAA)/3,
C3 (Q0 + P4 + LEAR + EXAA)/4, C4 wie C3 ohne EXAA an stale-Tagen. Regel wie 5.10. Ergebnis
`reports/nn_tuning/D-1_12_night2.json`.

**Ergebnis Runde 2 (15.12. abends, rc = 0).** RMSE pro Tag:

| Variante | Herbst (n = 91) | ggü. Referenz | GW p | Dezember (n = 14) | ggü. Referenz | Herbst stale / frisch |
|---|---|---|---|---|---|---|
| P4 (Referenz) | 18,71 | – | – | 35,46 | – | 27,44 / 15,03 |
| **P6 = P4 ohne Bias-Shift** | **18,29** | **+2,3 %** | 0,18 | **34,39** | **+3,0 %** | 27,24 / 14,51 |
| P7 `exaa_smooth_fresh` | 20,01 | −6,9 % | 0,46 | 39,49 | −11,4 % | 30,90 / 15,41 |
| B6 (Referenz) | 16,78 | – | – | 33,37 | – | 25,22 / 13,23 |
| C1 (P4 + LEAR)/2 | 17,34 | −3,3 % | 0,29 | 35,09 | −5,2 % | 26,03 / 13,67 |
| C2 (P4 + LEAR + EXAA)/3 | 17,29 | −3,0 % | 0,75 | 34,24 | −2,6 % | 26,64 / 13,34 |
| C3 (Q0 + P4 + LEAR + EXAA)/4 | 17,14 | −2,1 % | 0,94 | 33,60 | −0,7 % | 26,08 / 13,37 |
| C4 wie C3, stale ohne EXAA | 16,98 | −1,2 % | 0,37 | 33,29 | +0,2 % | 25,53 / 13,37 |

Punkt-NN: Regel wählt **P6** (P4 ohne Bias-Shift). P7 ist schlechter, vor allem an stale-Tagen (30,90): das SDAC-Niveau
als Anker an diesen Tagen ist schlechter als der alte EXAA-Preis. Mischungen: keine schlägt B6, **B6 bleibt**; das
bessere Punkt-NN bringt der Mischung nichts, weil der Quantil-Median schon die Rolle des NN übernimmt.

Dezember je Tag (beschreibend): der Mittelwert wird von 03./04.12. (Tagesmittel 558 / 491 €/MWh; B6 160 / 82) und den
Montagen 07./14.12. (B6 36,5 / 54,2) bestimmt; an den übrigen 10 Tagen liegt B6 bei 7,9–18,4.

### 5.12 Nachtrunde 3 D-1_12 (vorab registriert nach Runde 2, vor jedem Ergebnis)

`scripts/analysis/nn_d1_12_night3.py`: Q5 = Q2 (`level="exaa_smooth"`) ohne CQR (`conformal=False`), gegen Q0, Regel
wie 5.10; zusätzlich beschreibend B6 mit dem Q5-Median. Ergebnis `reports/nn_tuning/D-1_12_night3.json`.

**Ergebnis Runde 3 (rc = 0).** Q5 Pinball Herbst 4,187 (+2,2 % ggü. Q0, GW p = 0,95), Überdeckung 50/95 % 0,442/0,924,
Dezember 10,414 (−10,1 %, Überdeckung 95 % 0,894) → nicht zulässig, **Q0 bleibt**. Die Dezember-Breiten sind auch ohne
CQR riesig (95 %: 482 €/MWh; am 04.12. im Mittel 5 309 €/MWh): Ursache ist also nicht die Kalibrierung, sondern das
Residualziel auf dem EXAA-Anker an Extremtagen (03.–05.12.). Für die Quantile bleibt der Tagesmittel-Anker (V4).
B6 mit Q5-Median: Herbst 16,95, Dezember 33,48 (B6 mit Q0: 16,78 / 33,37).

**Stand nach der Nacht (Empfehlung, wartet auf Tejas OK, nichts live geändert):**
- Punkt-NN (Account dryButter): P6 = V4 + `level="exaa_smooth"` ohne Bias-Shift; Herbst 20,29 (V4) → 18,29, Dezember
  42,71 → 34,39. Eigenständig weiter schlechter als B6 (Herbst 16,78).
- Quantil-NN: V4 (Q0) unverändert.
- Ensemble (Account EnergyMaxxer): B6 = (Quantil-Median + LEAR Ø3 + EXAA-naiv)/3, an Tagen mit veraltetem EXAA
  (Alter ≥ 2) (Quantil-Median + LEAR Ø3)/2; Herbst 17,70 (heutige Struktur B2) → 16,78 (+5,2 %), Dezember 36,92 → 33,37.
- Alle Gewinne in Runde 1–3 sind nach Holm nicht signifikant; In-Sample-Charakter, der Live-Test entscheidet.

### 5.13 Live-Umsetzung D-1_12 (Teja 16.12.2026: „bereite P6 und B6 live vor“; Branch `claude/optimization`, noch nicht auf `main`)

- Punkt-NN (Account dryButter): `live_config` in `reports/nn_tuning/D-1_12_point.json` = P6.
- Quantil-NN: `live_config` in `reports/nn_tuning/D-1_12.json` = V4 (Teil von B6; ändert auch die Quantil-Einreichung
  von dryButter und, über den Quantil-Mittelwert mit SQRA, von EnergyMaxxer).
- Ensemble-Punkt (EnergyMaxxer): B6 in `pipeline/operational/live_cutoff.py` (`B6_CUTOFFS = {"D-1_12"}`,
  `ensemble_point_b6`): (Quantil-NN-Median + LEAR Ø3 + EXAA-Preis je Viertelstunde)/3, bei EXAA-Alter ≥ 2
  (Quantil-NN-Median + LEAR Ø3)/2. LEAR Ø3 = Mittel der drei (begrenzten) LEAR-Fenster des Laufs, nicht der SQRA-Median.
  Die Ensemble-Quantile bleiben der quantilweise Mittelwert aus SQRA und Quantil-NN. Andere Cut-offs unverändert.
- Rückfälle: EXAA-Preis einer Viertelstunde fehlt (bei D-1_12 greift vorher schon R0) oder LEAR-Mittel unvollständig →
  alte Ensemble-Regel (SQRA-Median + Punkt-NN)/2 mit Flag; Quantil-NN fällt aus → keine Ensemble-Punktprognose (wie bisher);
  Vortags-Spread des Prognosetags fehlt → NN ohne die zwei Spread-Merkmale (`pipeline/nn/live.without_spread`, wie dwind).
  Die Nachtmodelle (`--prefit`) übernehmen die neue Konfiguration automatisch (gleiche `tuned_config`).
- Tests: `tests/test_live_b6.py` (5 Tests: B6 frisch/veraltet, fehlendes EXAA/LEAR, Spread-Rückfall).
- Probelauf 17.12. (Cloud, ohne Einreichung, Ausgaben im Scratchpad; SQRA durch einen Platzhalter ersetzt, weil
  `remodels` in der Cloud nicht installierbar ist, B6 nutzt SQRA nicht): Replay Run 14.12. → Liefertag 15.12. (Alter 1,
  B6 aus drei Bestandteilen, Mittel 166,3) und Run 13.12. → 14.12. (Montag, Alter 3, B6 ohne EXAA). Für 14.12. sind
  Punkt-NN, Quantil-Median und LEAR-Mittel bitgleich mit dem Backtest (max. Differenz 0,0); RMSE P6 65,43, B6 54,23
  wie im Backtest. Beobachtung (vorbestehend): beim Replay holt `resolve_targets` die Arena-Frist des nächsten offenen
  Liefertags (17.12.); die Payload-Dateien eines Replays sind deshalb nicht wörtlich zu nehmen, live passt es.

### 5.14 Wetteränderung seit der EXAA-Auktion (vorab registriert 29.12., Cloud, Branch `claude/clever-cray-xtv8d4`)

**Anlass.** Live 09.–28.12. (n = 20 Liefertage) entfallen 62 % des RMSE von D-1_12 auf die 8 Tage, an denen der EXAA-Preis
2 bis 4 Tage alt ist (Auktionen nur an österreichischen Werktagen).

**Merkmal** (`pipeline/features/exaa_surprise.py`, Tests `tests/test_exaa_surprise.py`): aktuelle ICON-D2-Prognose minus
IFS-Prognose vom Morgen der EXAA-Auktion (Alter 2: IFS lead 2, Alter ≥ 3: lead 3; bei Alter 4 also unterschätzt), Tagesmittel
für Wind Land, Wind Offshore, Strahlung; IFS → ICON über eine expandierende Regression auf früheren Tagen, in Standardabweichungen,
0 an frischen Tagen. **Niveaukorrektur:** Ridge (λ = 5, nur frühere alte Tage, mindestens 15) von SDAC − EXAA (Tagesmittel) auf die
drei Änderungen und den Vortags-Spread; ergibt einen korrigierten EXAA-Preis an alten Tagen.

**Varianten und Regel** (Liste vor jedem Ergebnis committet, `scripts/analysis/nn_d1_12_exaa_surprise.py` →
`reports/nn_tuning/D-1_12_exaa_surprise.json`): NN zulässig bei ≥ +2 % im Sommer oder Herbst und ≥ −2 % im jeweils anderen und im
Dezember; Ensemble bei ≥ +2 % im Herbst und ≥ −2 % im Dezember (kein LEAR-Backtest im Sommer). GW zweiseitig, Holm je Gruppe.
Sommer 05.06.–31.08. (n = 86, 27 alt), Herbst 01.09.–30.11. (n = 91, 27 alt), Dezember 01.–27.12. (n = 27, 9 alt).
Verlust: RMSE/Tag (Punkt), Pinball/Tag (Quantil).

| Variante | Sommer | Herbst | Dezember | GW p (Holm) Herbst | zulässig |
| --- | --- | --- | --- | --- | --- |
| Quantil Q0 (= V4, live) | 3,68 | 4,28 | 6,66 | – | Basis |
| Q0S: + Wetteränderung als Eingabe | 3,62 (+1,5 %) | 4,28 (+0,1 %) | 6,44 (+3,3 %) | 1,00 | nein |
| Punkt P6 (live) | 14,89 | 18,29 | 24,37 | – | Basis |
| P6S: + Wetteränderung als Eingabe | 14,81 (+0,5 %) | 18,05 (+1,3 %) | 23,67 (+2,9 %) | 0,35 | nein |
| P6C: korrigierter EXAA-Preis an alten Tagen | 14,75 (+0,9 %) | 17,79 (+2,7 %) | 24,03 (+1,4 %) | 0,44 | **ja** |
| Ensemble B6 (live) | – | 16,78 | 23,74 | – | Basis |
| S1: B6 mit Q0S-Median | – | 16,68 (+0,6 %) | 23,56 (+0,7 %) | 1,00 | nein |
| S2: alte Tage (Q0-Median + LEAR + korrigierter EXAA)/3 | – | 16,88 (−0,6 %) | 23,60 (+0,6 %) | 0,69 | nein |
| S3: S1 und S2 | – | 16,80 (−0,1 %) | 23,41 (+1,4 %) | 0,60 | nein |

**Nur alte Tage, P6 → P6C** (mittlere Verringerung des RMSE in €/MWh, 95-%-t-Intervall, nachträglich berechnet, beschreibend):
Sommer 0,71 [0,29; 1,13], Herbst 1,26 [−0,03; 2,55], Dezember 1,63 [−1,03; 4,28]. EXAA allein: Herbst 29,48 → 28,09,
Dezember 30,04 → 28,49. 95-%-Überdeckung Q0S 0,945 im Herbst (Q0 0,942).

**Einordnung.**
- Die Wetteränderung erklärt einen Teil des Niveaufehlers (Korrelation mit SDAC − EXAA −0,39 an 137 alten Tagen, −0,07 an frischen),
  aber die Prognosen gewinnen kaum. Mögliche Erklärung (nicht getestet): NN und LEAR sehen das aktuelle Wetter bereits, und B6
  lässt EXAA an alten Tagen ohnehin weg.
- P6C besteht die Regel, der Unterschied ist aber nicht signifikant. P6C (17,79) bleibt im Herbst schlechter als B6 (16,78) und
  beträfe nur die Punkt-Einreichung des NN-Accounts.
- Der große Fehler vom 14.12. bleibt (B6 54,2, S2 58,0): Die Windprognose hatte sich dort kaum geändert.
- Einschränkungen: alle Tage waren gesehen (In-Sample-Charakter), nur 9 alte Tage im Dezember, die LEAR-Werte ab 15.12. sind
  Live-Werte der VM.

**Status:** live unverändert. Über P6C entscheidet Teja; dafür bräuchte der 12-Uhr-Lauf zusätzlich die IFS-Merkmale von D-2 und D-3
samt Rückfall. Verbleibende alte Liefertage bis 10.01. nach dem
offiziellen EXAA-Handelskalender: 01., 02., 03., 04. und 10.01. (korrigiert 29.12., siehe 7.12).

## 6. Entscheidungen

| Nr. | Inhalt | Datum / wer | Begründung | Status |
| --- | --- | --- | --- | --- |
| E1 | Laufmix wie Eiser: Training auf der 06-UTC-Historie (ab 25.10.2025; 03 UTC, wo 06 fehlt, sonst Tag ohne Wetter weglassen), live der Lauf des Cut-offs | 06.12., Teja | Mit 03 UTC allein am 01.09. nur 74 Trainingstage, SQRA erst ab 13.10. (n ≈ 49) (`notizen.md`; nachgezählt 20.06.–31.08. = 73 Liefertage vor Lag-Verlusten) | umgesetzt; bewusste Abweichung von „identisch in Training und live“ bei 07/08 (und 09/10 im Sommer) |
| E2 | 07 ohne, 08 mit Wochenlast | 06.12., Teja | Merkmals-Ablation (Wochenlast liegt zu beiden Cut-offs vor) | umgesetzt |
| E3 | NN-Konfiguration = D-2 live ohne EXAA, fest | 06.12., Teja | keine eigene Abstimmung | umgesetzt für alle 6 Cut-offs |
| E4 | Wind 10 m (c5 + Offshore), Strahlung direkt + diffus (c5, 15 min), Temperatur pop_c1 (LEAR: Heizgradtage), keine Böen | 06.12., Teja | LSDF hat keine 100 m | umgesetzt; keine der vorab gelisteten Alternativen erfüllt die Regel (5.8; Punkt-NN `w` im Herbst +0,87 %, unter 2 %) |
| E5 | zuerst ohne EPS-Streuung, später vorab festgelegte Ablation | 06.12., Teja | – | offen (EPS-Historie nicht extrahiert) |
| E6 | Wochenlast ohne Abwarten des Loggers | 06.12., Teja | Revisionsrisiko ungeprüft | umgesetzt; Logger-Auswertung offen |
| E7 | Slot-MLP | 06.12., Teja | – | umgesetzt |
| E8 | Punkt-Einreichung (Ensemble ja/nein) erst nach dem Backtest | 06.12., Teja | – | **offen**; live wird bereits das Ensemble eingereicht (`live_cutoff --models` Standard `ensemble,sqra,nn`) |
| – | LEAR-Backtest D-1 erst ab 01.09. | 07.12., Teja | Laufzeit | umgesetzt (SQRA ab 31.10.) |
| – | Windvarianten a/w/p mit Regel vorab | 07.12., Teja | 120 m ist die Nabenhöhe | keine Variante zulässig, 10 m bleibt |
| – | VM-Zeitplan 07/08/09: Hauptlauf 06:00/07:00/08:20, Wiederholung 06:15/07:15/08:35 | 08.12., Teja | 09 Uhr erst 08:20, weil 06 UTC erst gegen 08:05 vollständig ist | ersetzt am 09.12. (7.4) |
| – | Rückfallregeln R0, R2 (MaxBex und Last vom Vortag), Wetter 06 → 03 → 00 UTC, Nachtmodell-Regel, globale Sperre mit Mail/Push je Lauf, Zeitplan 7.4 (ab 11:00 erst Hauptläufe D-3, D-2, D-1_12; seit 11.12.), Phasen 1–3, Hypothese A live „wie eingereicht“ | 09.12., Teja | Abschnitt 7 | Phase 1 gebaut |
| – | Tausch 10 ↔ 11 (10 = MaxBex, 11 = Day-Ahead-Last) | 09.12., Teja | MaxBex 09:50–09:52 verfügbar, Last erst bis 10:00 fällig | Phase 2 |
| – | Wochenlast fehlt bei 09–12: Cut-off ohne Wochenlast rechnen (R1) statt Rückfall auf 07 | 09.12., Teja | 07 hätte auch das neuere Wetter und die späten Informationen nicht | Phase 3 |
| – | D-1_10/11/12: je Schritt genau eine neue Information, 06-UTC-Lauf (D-1_10 im Sommer 03 UTC), kein 09-UTC-Lauf bei 12:00 | 08.12., Teja (Docstring `icon_d1.py`) | Ablation für Hypothese A, sauberer EXAA-Schritt für B | umgesetzt |
| – | MaxBex erst ab 11:00 (statt ab 10:00 wie am 02.12. entschieden) | nicht dokumentiert (nur Code, Begründung „published ~10:45“) | widerspricht der Messung 09:50–09:52 | aufgelöst 09.12.: Tausch 10 ↔ 11 (Phase 2) |

## 7. Live-Betrieb (KIT-VM, Stand 09.12.2026)

Entscheidungen Teja 09.12.2026 (Konzept vorab besprochen, Umsetzung Phase 1). Zeiten und Rückfallkette stehen an
einer Stelle: `pipeline/operational/schedule.py`; `live_cutoff.py`, `scripts/live/run_cutoff.ps1`,
`scripts/live/register_tasks.ps1` und die Monitor-App lesen sie von dort. Tests: `tests/test_live_fallbacks.py`.

### 7.1 Umsetzung in Phasen

| Phase | Inhalt | Stand |
| --- | --- | --- |
| 1 | globale Sperre, R0, 00-UTC-Rückfall, R2 (MaxBex/Last vom Vortag), Nachtmodell-Regel, neuer Zeitplan (07/08/09, 11, 12, D-2/D-3), 11 und 12 live, 10 vorläufig nur R0 auf 09, Mail/Push mit Rückfall, App mit 10/11/12 | live seit 09.12. (`main` `2d8805a9`, Fixes `3b57a402`); erster Tag 8/8 Tracks eingereicht (7.8) |
| 2 | Tausch 10 ↔ 11: 10 = 09 + MaxBex, 11 = 09 + MaxBex + Day-Ahead-Last (= bisheriges D-1_11); altes 10 als Referenz `D-1_10L`; Hypothese-A-Schritte 09 → 10 MaxBex → 11 Last → 12 EXAA vorab festgeschrieben (`eval_d1_late.py`, Commit `fffd60b2`); neuer NN- und LEAR-Backtest für 10 (Cloud, 01.09.–08.12.); Live in drei Teilen: **09:05 Vorbereitung** (Abruf, Tabellen, SQRA-Historie, LEAR/NN nur nachtrainieren, wenn das Nachtmodell fehlt oder nicht passt; Teja 09.12.), **09:53 Abschluss** (ohne git pull und Gesundheitscheck, holt nur MaxBex, prognostiziert, reicht ein), **09:58** nur R0 auf 09 | fertig; Backtest (Mac, 09.12.) und Auswertung 5.4; `schedule.PHASE2 = True` seit 09.12. (live ab Lauftag 10.12.) |
| 3 | R1: fehlt die Wochenlast bei 09–12, derselbe Cut-off ohne Wochenlast (Variante im Nachttraining, SQRA-Näherung mit Flag) statt Rückfall auf 07 | offen; bis dahin greift R0 |

Der Tausch in Phase 2 folgt der Datenverfügbarkeit (MaxBex `lastModifiedOn` 09:50–09:52, n = 8 Liefertage; die
Day-Ahead-Last ist gesetzlich erst bis 10:00 fällig, Eiser: typisch ca. 10:30, ungemessen) und stellt die Entscheidung
vom 02.12. (MaxBex bei 10:00) wieder her. Die Backtest-Ergebnisse der alten Reihenfolge (5.4) waren dabei bekannt; das
wird in der Arbeit so berichtet. Das heutige D-1_10 (09 + Last) bleibt nur als beschreibende Referenz.

### 7.2 Rückfallregeln

| Regel | Wann | Was | Code |
| --- | --- | --- | --- |
| R0 | die eigene neue Information des Cut-offs fehlt oder ein Eingang lässt sich nicht auffüllen | Hauptlauf reicht nichts ein (Flag „waiting for the retry“, Exit 0); die letzte Chance (Wiederholung oder ein Lauf nach der Wiederholungszeit) reicht die Payloads des nächsten Vorgängers mit Payload für denselben Liefertag ein: D-2 → 07 → 08 → 09 → 10 → 11 → 12 | `fallback_submit`, `schedule.chain` |
| R0 je Modell | ein Modell/Payload ließ sich nicht rechnen (z. B. NN-Fehler) oder nicht einreichen | an der letzten Chance nur für dieses Modell/diese Art die Vorgänger-Payload | `main` (nach `forecast`) |
| R2 | 11: MaxBex fehlt; 12: MaxBex und/oder Day-Ahead-Last fehlen | Werte des Vortags (Liefertag R) je MTU einsetzen, Flag | `fill_from_previous_day` |
| R1 Wochenlast (28.12.) | 09–12: beim Nachttraining keine Wochenlast für den Zieltag veröffentlicht (08: R0, ohne Wochenlast = 07) | Modelle ohne die zwei Wochenlast-Spalten trainieren und anwenden; spätere Läufe folgen dem Nachtmodell; Flag (7.11) | `without_week_load` |
| R2 Wochenlast (27.12.) | 11, 12: Wochenlast des Liefertags fehlt (08–10: R0) | Wert des letzten veröffentlichten gleichen Wochentags ohne Feiertag, höchstens 4 Wochen alt; an bundesweiten Feiertagen der letzte Sonntag; Flag. Kein Referenztag → R0 (7.10) | `fill_week_load`, `week_load_reference` |
| Wetter | Lauf des Cut-offs fehlt | nächstälterer Lauf desselben Modells: 06 → 03 → 00 UTC von R (00 UTC wird nur dann von DWD geholt); kein Lauf von R → R0 (bei 07: D-2) | `icon_d1.live_hours`, `fetch_d1` |
| EXAA (12) | EXAA von D fehlt | Hauptlauf wartet, Wiederholung → R0 auf 11 (statt „nur NN ohne EXAA“ wie bei D-2) | `forecast` |
| Nachtmodell | Trainingszeilen nachts ≠ am Cut-off | neu fitten nur, wenn jetzt + 1,5 × erwartete Fit-Dauer vor der Wiederholung (Hauptlauf) bzw. 5 min vor der Frist (letzte Chance) endet, sonst Nachtmodell mit Flag. Erwartet: LEAR 900 s (gemessen 853–878 s, n = 3), NN Punkt 80 s, Quantil 20 s | `refit_allowed`, `schedule.can_refit` |
| D-1_10 (Phase 1) | immer | nur R0: Payload von 09 (sonst 08, 07, D-2) | `schedule.FALLBACK_ONLY` |
| SDAC-Lag | SDAC-Tag (d-1 = Lauftag) fehlt bei ENTSO-E | Ergänzung aus energy-charts im Preisabruf, nur vollständige Tage (92/96/100 MTU), nie der Folgetag; fehlt er auch dort → R0 (seit 19.12., 7.9) | `fetch_entsoe_prices.fillable_gaps`, `fill_from_energy_charts` |

- R0 kopiert die Vorgänger-Payload nach `results/live/<cut-off>/<D>/payload_<m>_<k>.json`; `fallback_<m>_<k>.json` und
  der Marker `submitted_<m>_<k>.json` (`fallback_from`, `fallback_reason`) dokumentieren die Herkunft. Eine eigene
  spätere Payload ersetzt eine R0-Kopie aus einem Probelauf.
- D-2 und D-3 haben keine R0-Kette (unverändert: D-2 EXAA-Rückfall „nur NN“, sonst Abbruch).
- Warum die Nachtmodelle „veralten“: Der Fingerprint der Trainingszeilen ändert sich, wenn zwischen Nacht und Cut-off
  neue Wetterläufe dazukommen (08.12.: nächtlicher DWD-Abruf gescheitert, 405 statt 408 Liefertage), Daten revidiert
  werden (Gas vorläufig → final, Lastrevisionen; JAO fragt die letzten 2 Tage neu ab) oder neuer Code die Konfiguration
  ändert. Ein Leck entsteht nie (nachts öffentliche Daten); dem Nachtmodell fehlen höchstens die jüngsten Tage.
- Hypothese A im Live-Test (Teja 09.12.): primär „wie eingereicht“ (an einem Rückfalltag ist der Cut-off gleich seinem
  Vorgänger, Gewinn 0), Rückfalltage ausgeschlossen als Sensitivität.

### 7.3 Ablauf eines Laufs (`pipeline/operational/live_cutoff.py --cutoff D-1_<hh>`)

1. **Abruf** (`fetch_d1`): SDAC (10 Tage), ICON-D2 03/06 UTC der Tage R und R−1 von DWD (R−1: Trainingszeile von R
   und Vortagswetter für dwind), 00 UTC von R nur wenn der Lauf des Cut-offs fehlt, Wochenlast (ab 08), Gas final +
   vorläufig; ab 10 Day-Ahead-Last der 4 Gebiete, ab 11 JAO MaxBex/MaxNetPos (`--merge`), bei 12 EXAA bis R+1, jeweils
   mit Abrufzeit.
2. **Tabellen**: Trainings- und Live-Tabelle; Vortagswetter für dwind (`fill_previous_day`); R2; Cache schreiben.
3. **Eingangsprüfung**: Wetter von R (Rückfall 06 → 03 → 00), EXAA bei 12, vollständige Zielzeile; sonst NeedFallback → R0.
   `missing_inputs` nennt die fehlende Quelle (Wochenlast, Day-Ahead-Last, MaxBex, EXAA, Preis-Lags, Gas, Wetter).
4. **Modelle**: LEAR 56/112/364 (Nachtmodell oder Fit, Regel oben), SQRA, NN Punkt + Quantil, Ensemble.
5. **Payloads und Einreichung**: drei Accounts, Marker je Modell/Art, nie doppelt; an der letzten Chance R0 für alles,
   was fehlt.
6. **Frist** = Uhrzeit des Cut-offs (`schedule.DEADLINE`), kein Abgabepuffer.

### 7.4 VM-Zeitplan (`pipeline/operational/schedule.py`, Berlin; Teja 09.12.2026)

| Lauf | Hauptlauf | Wiederholung | Frist |
| --- | --- | --- | --- |
| Nacht | D-3 02:00, D-2 02:30, D-1-Kette ab 03:00 (07 → 08 → 09 → 11 → 12, nacheinander) | – | – |
| D-1_07 | 06:00 | 06:15 | 07:00 |
| D-1_08 | 07:05 | 07:20 | 08:00 |
| D-1_09 | 08:15 | 08:30 | 09:00 |
| D-1_10 | Vorbereitung 09:05, Abschluss 09:53 (nur MaxBex) | 09:58 (nur R0 auf 09) | 10:00 |
| D-1_11 | 10:30 | 10:45 | 11:00 |
| D-3 | 11:00 | 11:50 | 12:00 |
| D-2 | 11:10 | 11:40 | 12:00 |
| D-1_12 | 11:20 | 11:30 | 12:00 |

- Ab 11:00 (Teja 11.12., ersetzt Variante B vom 09.12.): erst alle Hauptläufe in der Reihenfolge D-3 11:00, D-2 11:10,
  D-1_12 11:20, dann die Wiederholungen in umgekehrter Reihenfolge D-1_12 11:30, D-2 11:40, D-3 11:50.
  - Grund: Der D-1_12-Hauptlauf um 11:00 (Variante B) hatte an allen drei Lauftagen 09.–11.12. kein EXAA (n = 3) und
    wartete; eingereicht hat jeweils die Wiederholung (11:40:03, 11:38:14, 11:37:21). D-2 fand EXAA um 11:12:21,
    11:12:04 und 11:11:15 vollständig vor; das ist eine Obergrenze für die Verfügbarkeit, gemessen ist nur der Abruf.
  - D-3 braucht kein EXAA und läuft mit Nachtmodell ca. 3–4 min, deshalb zuerst und mit der spätesten Wiederholung.
  - D-1_12 ist die zeitkritischste Wiederholung (voller Lauf ca. 7 min, ab 11:54 nur noch R0 auf 11), deshalb zuerst.
  - Ungeprüft: Bekommt der D-1_12-Hauptlauf um 11:20 EXAA in der Regel vollständig? Bisher n = 3 mit Abruf ≤ 11:12.
  - Vorher (Variante B, 09.12.): D-1_12 11:00/11:30, D-2 11:10/11:40, D-3 11:20/11:50.
- Während des Live-Tests gilt nur Winterzeit; nach einer Zeitumstellung `register_tasks.ps1` neu ausführen.

### 7.5 Globale Sperre und Benachrichtigung

- **Eine Sperre für alle Läufe** (`%TEMP%\dayahead_global.lock`, atomar angelegt, mit PID): Es läuft immer nur ein Lauf
  (höchstens 2 der 4 Kerne). Wartezeit: Nachttraining bis 4 h, Hauptlauf bis 1 min vor seiner Wiederholung, Wiederholung
  bis 3 min vor der Frist. Ein Hauptlauf ohne Sperre endet (Exit 3, Mail/Push „Sperre belegt“), eine Wiederholung ohne
  Sperre schaltet auf `-FallbackOnly` (R0). Veraltete Sperren (Prozess beendet, leere Datei > 1 min, älter als 120 min)
  werden entfernt. Anlass: am 08.12. liefen D-1_12 und D-3 gleichzeitig (bis zu 4 Kerne).
- **`-FallbackOnly`** (R0 ohne Rechnung, wenige Sekunden): ohne Sperre, ohne git und Gesundheitscheck; die Ausgaben
  committet der nächste reguläre Lauf. Log `results/live/vm_logs/<cut-off>_<zeit>_r0.log`.
- **Mail und Push nach jedem Lauf** wie bisher (`scripts/live/notify.py`), neu mit Rückfall-Zeile (R0/R2, älterer
  Wetterlauf, Nachtmodell statt Neufit, „wartet auf Wiederholung“), Wartezeit auf die Sperre und Hinweisen von
  `run_cutoff.ps1`. Einstufung seit 10.12. als Ampel, siehe nächster Punkt.
- **Ampel für Mail, Push und Monitor-App** (10.12.2026, nach unabhängiger Prüfung durch 2 Agenten; Entscheidungen Teja
  10.12.). Eine gemeinsame Einstufung `pipeline/operational/run_status.py` (`classify`, nur Standardbibliothek), die
  `notify.py` und `webapp/build_data.py` beide nutzen; vorher hatten Mail und App eigene, voneinander abweichende Regeln.
  Grün = lief normal, Gelb = Warnung, Auftrag trotzdem erfüllt, Rot = fehlgeschlagen.

  | Stufe | Fälle | Mail-Betreff | Push (ntfy) |
  |---|---|---|---|
  | Grün | Abgabe vollständig ohne Warnung; Training fertig; Info-Flags: „prefit training rows changed; fit now“, „prefit model does not match“ (Neufit am Cut-off ist Normalbetrieb), R0 planmäßig (Cut-off ohne eigenes Modell) | OK | Abgabe 3, Training 2 (still) |
  | Gelb | jede andere Rückfallregel (R0 ungeplant, R2, älterer Wetterlauf, Nachtmodell statt Neufit, EXAA), „no prefit model; fit now“ (Nachttraining ausgefallen), Hauptlauf wartet auf Wiederholung, Teilabgabe mit folgender Wiederholung, Gesundheitscheck oder git pull/push fehlgeschlagen, Hauptlauf wegen Sperre übersprungen | WARNUNG | 4 |
  | Rot | Exit-Code ≠ 0, kein Log, Lauf abgebrochen, letzter Versuch (Wiederholung, R0) mit weniger Payloads als erwartet (z. B. D-2 2/6), Wiederholung wegen Sperre übersprungen, solange der Cut-off noch nicht vollständig ist (sonst kein Push) | FEHLER | 5 |

  Vorher meldete jede Abweichung „PROBLEM“ mit Priorität 4, auch ein vollständiger Lauf mit Neufit (am 09.12. 3 von 9
  Abgaben mit 6/6). Rot enthält in der Mail jetzt die Ursache (letzte Fehlerzeile) und die letzten 25 Zeilen des
  Transcripts. `run_cutoff.ps1` übergibt `--retry` bzw. `--r0`, damit `notify.py` den letzten Versuch erkennt.
  Abgleich mit 32 echten VM-Läufen 07.–09.12. (`--dry-run`, nichts versendet): Stufen wie in der Tabelle.
  Bewusst nicht gebaut (Teja 10.12.): ein eigener Fristwächter-Task auf der VM. Ein Lauf, der abbricht oder nie startet,
  pusht daher nichts; die Monitor-App zeigt dann rot „Frist verpasst“.
  Monitor-App: „heute“ nach Berliner Uhr (vorher letzter Tag mit Daten); Cut-off nach seiner Frist (`schedule.DEADLINE`,
  in `data.js`) unvollständig → rot „Frist verpasst“; laufender Lauf blau, ohne Exit-Code länger als 60 min (Training)
  bzw. 20 min (Abgabe) → rot „hängt“; Tagesbilanz gelb, wenn alles eingereicht ist, es aber gelbe oder rote Läufe gab;
  Überschrift nennt nur offene Cut-offs plus „k von n komplett“; Hinweisliste rot zuerst; Kachelkopf mit Symbol
  (zweites Signal neben der Farbe); Info-Flags grau in der Detailansicht; Gelb in Hell/Zeitung/KIT dunkler
  (Kontrast zur Kartenfarbe vorher 2,7–3,3:1, jetzt 5,0–5,1:1), in Hell auch Grün und Rot (vorher 3,5 bzw. 3,9:1, jetzt je 5,0:1).
  Nebenbei behoben: der Windows-Benutzername stand in `data.js`, wenn Pfade mit `/` geschrieben waren.
- **Prognose-Tab neu** (11.12.2026, Wunsch Teja): Auswahl in vier Stufen: Zeitraum (Tag / Woche / Monat), Zeitpunkt
  (ohne Cut-off-Liste im Auswahlfeld), Cut-offs und Modelle, beide mehrfach wählbar. Das Diagramm ist eine durchgehende
  Viertelstunden-Zeitreihe über den Zeitraum (Sommer-/Winterzeittage mit 92/100 Werten behalten ihren Abstand); Punkt
  als Linie, Quantil als 50- und 95-%-Band plus Median, dazu der Ist-Preis. Bei mehreren Cut-offs Farbe je Cut-off
  (feste, gut unterscheidbare Farbe je Cut-off statt Abstufungen eines Blaus) und Linienart je Modell, sonst Farbe je
  Modell. Zoom-Regler unter dem Diagramm (Fenster verschieben, an beiden Rändern ziehen, Doppelklick: alles), Hover
  bzw. Tippen zeigt alle Werte der Viertelstunde. Kennzahlen je Cut-off × Modell über den ganzen Zeitraum, Einheit Tag:
  RMSE je Tag (Punkt), Pinball je Tag (Quantil), Überdeckung 50/95 %, mittlere Breite 50/95 %, Δ Fehler und Δ Breite
  95 % gepaart gegen den frühesten gewählten Cut-off desselben Modells (n gemeinsame Tage). Bei n < 20 nur beschreibend.
  Übersicht: „Hinweise heute“ nur für die Läufe des Tages; ohne Hinweise entfällt der Kasten.
- **Gesundheitscheck ohne Fehlalarm durch Lastrevisionen** (11.12.2026, Teja OK). `test_late_feature_columns_nested`
  verglich die gespeicherten Live-Tabellen von D-1_09 bis D-1_12 auf allen gemeinsamen Tagen ab 01.11. Die Tabellen
  entstehen aber zu verschiedenen Zeiten (D-1_11 10:30, D-1_12 11:00/11:30), und ENTSO-E revidiert die neueste
  Lastprognose dazwischen: 10.12. Nachbarlast für 11.12. 80 392,8 → 80 071,8 MW (−321 MW, −0,4 %). Folge: Test
  fehlgeschlagen ab dem D-1_12-Lauf bis zum Neubau beider Tabellen im Nachttraining (04:14/04:36), 13 gelbe Läufe am
  10./11.12., jeweils mit dem Code von `live-ok` (identisch mit dem aktuellen, also ohne Wirkung auf die Prognosen).
  Jetzt vergleicht der Test nur Liefertage, die mindestens 2 Tage älter sind als der neueste Tag aller vier Tabellen.
  Nachgestellt (Tabellen hier gebaut, −321 MW auf `load_nb` in D-1_12): Revision am neuesten Tag mit Last (11.12.)
  alter Test fehlgeschlagen, neuer bestanden; Abweichung am 10.12. oder 07.12. schlägt weiter fehl.
  Die Web-App zählte fehlgeschlagene Tests als 0 („1 failed, 46 passed“ beginnt mit „failed“); behoben.
- **Monitor-App** (`webapp/`): alle acht Cut-offs, Zeitplan aus `schedule.py` (in `data.js`), Rückfall-Grund je Kachel.
  Korrekturen nach unabhängiger Prüfung der D-1-Anzeige (09.12.2026, Daten 08./09.12., 26 D-1-Logs):
  - `build_data.py` liest das JSON-Log (`run_log.json`, `prefit_log.json`, `prepare_log.json`, `run_log_r0.json`)
    auch dann, wenn das PowerShell-Transcript keine Schrittzeile enthält (bei einigen D-1-Tasks kommt die Python-Ausgabe
    nicht im Transcript an). Zuordnung zum Lauf: gleicher Lauftag und letzter Schritt innerhalb der Transcript-Dauer
    (höchstens 10 min Abstand). Vorher stand z. B. D-1_12 08.12. 11:24 auf „fehlgeschlagen, 0/6“, obwohl 6
    `submitted_*`-Marker vorliegen.
  - Flags kommen aus dem JSON-Log (die Transcript-Zeile bricht je nach Konsolenbreite bei 120 oder 165 Zeichen um,
    die Breite wird jetzt je Log bestimmt). Läufe mit Transcript-Ende ohne Exit-Code heißen „abgebrochen“ (Fehler)
    statt „läuft“. Rolle je Lauf: Training, Vorbereitung, Abgabe, Wiederholung, Abgabe (R0).
  - Soll-Anzahl je Cut-off: 2 Payloads bei „NN only“ (kein LEAR-Backtest), sonst 6; die Tagesbilanz zählt gegen diese
    Zahl. Fehlgeschlagene Trainingsläufe werden getrennt von Abgabe-Fehlversuchen gezählt.
  - Rückfall-Text je Grund (R0: „alle Payloads von D-1_09 übernommen“, Nachtmodell statt Neufit, EXAA fehlte);
    D-1_10 zeigt „Training entfällt (R0)“. Von R0 kopierte Payloads (`fallback_*.json`) sind im Prognose-Tab
    gestrichelt und als „= D-1_09, R0“ gekennzeichnet.
  - Wochen-/Monatstabelle: Mittel je Cut-off über seine eigenen Tage (n je Zelle, nicht gepaart, beschreibend);
    Δ gepaart zwischen frühestem und spätestem Cut-off über gemeinsame Tage (n Δ). Vorher verlangte die Tabelle alle
    Cut-offs am selben Tag und blieb leer (n = 0).
  - Mini-Charts und Lauf-Filter mit D-1, eigene Farbe je D-1-Cut-off.
  - GitHub Pages: Build und Deploy in getrennten Jobs plus zweiter Deploy-Versuch nach 30 s. Grund: 7 von 47
    Deploys (06.–09.12.) scheiterten mit „No artifacts named github-pages“, die Abfrage kam 0,3–0,5 s nach dem Upload.
    Ein Neustart eines solchen Laufs scheitert ebenfalls („Multiple artifacts“), daher Aufteilung statt Rerun.
  - Aktualität (10.12.2026): Die offene App fragt alle 2 min und beim Zurückkehren `version.json` ab (nur die
    Build-Zeit, von `build_data.py` geschrieben) und lädt neu, sobald ein neuerer Build online ist (höchstens ein Reload
    je 2 min). Vorher lud sie nur beim Zurückkehren nach mehr als 5 min. Kopfzeile: „Stand HH:MM · vor X min“, dazu
    „veraltet: <Cut-off> HH:MM fehlt“, wenn ein geplanter Lauf laut `schedule.py` seit 60 min (Training) bzw. 20 min
    (Abgabe) online sein sollte, der Build aber älter ist (längste Läufe 08./09.12.: Training 49 min, Abgabe 9 min).
    Wiederholungen und R0-Läufe zählen nicht: sie pushen nicht, wenn nichts fehlt, R0 nie (bleibt ohne git, Teja 10.12.).
    R0-Abgaben erscheinen daher erst mit dem nächsten regulären Lauf (D-1_10 09:53 etwa mit D-1_11 gegen 10:40).
    Knopf „Neu laden“ in der Kopfzeile: lädt Seite und Daten sofort mit neuer Adresse (umgeht auch eine bis zu 10 min
    zwischengespeicherte `index.html`), der Zusatz in der Adresse wird danach wieder entfernt.
    Glocke = reine Info-Seite (10.12.2026): Die Schalter des ersten Entwurfs waren nie angebunden (nicht gespeichert,
    zwei Optionen gab es in `notify.py` gar nicht). Jetzt zeigt sie, was die VM tatsächlich je Lauf pusht (seit der Ampel Priorität 2/3 grün, 4 gelb, 5 rot,
    kein Push bei einer Wiederholung ohne Neues), wo man es ändert (`.env`: `NTFY_LEVEL`, `NOTIFY_MAIL`; ntfy-App) und
    die Läufe des Tages aus `schedule.py` mit ihrem Stand. Die App selbst kann nichts einstellen (statische Seite).
- **iPhone-Widget** (`webapp/widget/widget.js`, 26.12.2026): Home- und Sperrbildschirm-Widget der Claude-App, dunkles Design.
  Zeigt vollständige Cut-offs von 8, Zustand je Cut-off (gleiche Regeln wie das Dashboard), nächsten Lauf und die eingereichte
  Punktprognose (Ensemble, SQRA oder NN) des jüngsten D-1-Cut-offs. Quelle: `widget.json` der Pages-Seite (`build_data.py`,
  ca. 10 KB), Rückfall `data.js`. Grund für die eigene Datei: `data.js` ist 2,3 MB groß und wächst um ca. 0,1 MB je Liefertag,
  ein Widget darf höchstens 4 MB laden. Fehlt 20 min nach einer Frist ein neuerer Datenstand, meldet das Widget „Keine Daten“
  statt „verpasst“. iOS bestimmt den Abrufzeitpunkt (Ziel 30 min), als Alarm dienen weiter Mail und Push.

### 7.6 Absicherungen aus der Code-Prüfung (09.12.2026)

Unabhängige Prüfung von Phase 1 (3 Prüfer, jeder Befund gegengeprüft): 29 Befunde, 25 bestätigt, alle behoben.
Die wichtigsten Regeln, die dadurch dazukamen:
- **Keine Doppel-Einreichung:** jede Einreichung reserviert `submitting_<m>_<k>.lock` atomar (auch zwischen einem
  sperrfreien R0-Lauf und einem noch laufenden Hauptlauf desselben Cut-offs); eine Reservierung ohne Marker, älter als
  10 min, gilt als verwaist.
- **R0 schreibt nur, was eingereicht wurde:** die Kopie ersetzt `payload_*.json` erst nach erfolgreicher Einreichung,
  die eigene, nicht eingereichte Prognose bleibt als `.unsent.json`; ein Probelauf schreibt nur `payload_*.r0.json`.
- **Zeitregel auch für die SQRA-Historie und fehlende Nachtmodelle:** reichen die nötigen LEAR-Fits nicht bis zur
  Wiederholung bzw. Frist − 5 min, werden SQRA und Ensemble in diesem Lauf ausgelassen (Hauptlauf: Wiederholung
  versucht es erneut; letzte Chance: R0 für diese Accounts), das NN wird eingereicht.
- **Sperre:** ein Eigentümer wird nur entfernt, wenn sein Prozess (PID und Startzeit) nicht mehr läuft; das Entfernen
  prüft den Inhalt unter einem eigenen Dateihandle. Nachttrainings warten höchstens bis 05:50 (danach übersprungen).
  Eine D-1-Wiederholung, die die Sperre erst 6 min vor der Frist bekommt, macht nur R0; eine D-2/D-3-Wiederholung
  ohne Sperre rechnet ohne Sperre voll (sie hat keinen Vorgänger).
- **Kleinigkeiten:** 00 UTC nur, wenn auch 03 UTC fehlt; fehlendes Vortagswetter für dwind wird als Grund genannt; ein
  Widerspruch zwischen LEAR-Backtest und Live-Einstellungen löst R0 aus statt eines Abbruchs; Kettentraining meldet
  den ersten Fehlercode; nur ASCII in den PowerShell-Meldungen (PS 5.1 liest UTF-8 ohne BOM falsch); leere Argumente
  an `notify.py` werden vermieden (PS 5.1 verwirft sie); Aufgabenlimits 480/300/80 min (Kette/Nachttraining/sonst).

### 7.7 Erster Live-Tag 08.12.2026 (Liefertag 09.12.)

(`results/live/vm_logs/D-1_*_2026-12-08_*.log`, `results/live/D-1_<hh>/2026-12-09/`, Commits „VM live …“)

| Lauf (Berlin) | Exit | Ergebnis |
| --- | --- | --- |
| Training 07/08/09 (03:00/03:30/04:00) | 0 | DWD-Abruf rc 1 ohne Flag (03-UTC-Lauf von R noch nicht da, dazu der urllib-Fehler); LEAR 878,0 / 853,9 / 853,3 s |
| D-1_07 06:00, 06:15 | 1 | „ICON-D2 run of 2026-12-08 missing or incomplete (wanted 20261208_03); no fallback; stop.“ Ursache: jeder urllib-Listing-Aufruf schlug auf der VM sofort fehl |
| D-1_08 07:00, 07:15 | 1 | wie oben |
| D-1_08 07:44 (manuell, mit DWD-Fix) | 1 | Log ohne Python-Ausgabe; laut Commit `89e0f870` dwind/trend des Ziels NaN (ungeprüft) |
| D-1_09 08:20 | 0 | 6/6 Payloads eingereicht um 08:56:48 (3 min 12 s vor der Frist), Arena-IDs 242247–242252 |
| D-1_12 11:24 (manuell, `-Retry -Submit`) | 0 | 6/6 eingereicht um 11:48:15, Arena-IDs 242979–242984 |

- D-1_09: Wetterlauf 20261208_06, 408 Liefertage, 60 Kalibriertage. Die Nachtmodelle passten nicht (405 → 408 Tage),
  daher LEAR- und NN-Training am Cut-off; zwei fehlende LEAR-Historientage nachgerechnet (bis t = 1 180,6 s);
  Einreichung bei t = 2 160,5 s. Tagesmittel Punkt: Ensemble 212,42, SQRA 228,65, NN 196,2 €/MWh; Breite 95 %:
  Ensemble 203,59, SQRA 171,74, NN 235,45 (Ensemble-Werte aus den Payloads nachgerechnet).
- D-1_12: Day-Ahead-Last rc 0 (11:27:08), MaxBex rc 0 (11:27:14), EXAA(09.12.) vollständig 11:27:45, Wetterlauf
  20261208_06, kein Nachtmodell (alle Modelle am Cut-off, LEAR fertig bei t = 1 266,1 s). Tagesmittel Punkt: Ensemble
  208,32, SQRA 205,67, NN 210,98; Breite 95 %: Ensemble 118,68, SQRA 119,5, NN 117,85. Der Lauf überlappte mit dem
  D-3-Hauptlauf (11:30:05–11:34:02), also kurz bis zu 4 statt 2 Kernen.
- D-1_07/08: nichts eingereicht; D-1_10/11: kein Live-Lauf (nur LEAR-Live-Historie 03.–08.12., Commit `21ae18fb`).

Korrekturen am 08.12.:
1. DWD-Abruf über `requests` statt urllib, Listing-Fehler werden geloggt (`a7b2142f` = `55434b28`). Fehlende Läufe
   07.12. 06 UTC und 08.12. 03 UTC aus der Cloud nachgetragen, 06.12. 03/06/09 und 07.12. 03/09 aus dem LSDF nachextrahiert.
2. Rückfall Vortagswetter für dwind und NN-Preishistorie aus SDAC (`f2d9d63c` = `89e0f870`).
3. Gesundheitscheck: Cache-Tests für 10/11/12 werden übersprungen, wo die Caches fehlen (`c1b378e0`); Anlass: der
   D-2-Hauptlauf 11:00 scheiterte im Check („2 failed, 33 passed“) und lief auf dem `live-ok`-Stand.

### 7.8 Live-Tag 09.12.2026 (Liefertag 10.12., erster Prognosetag der Challenge)

Quellen: `results/live/<cut-off>/<Liefertag>/run_log.json`, `prefit_log.json`, `prepare_log.json`, Marker
`submitted_*.json`, VM-Commits „VM live …“ auf `main`, Transkripte `results/live/vm_logs/`.

**Ergebnis: alle 8 Tracks mit 6/6 Payloads eingereicht.**

| Cut-off | Liefertag | Eingereicht (Berlin) | Arena-IDs | Modelle | Flags |
| --- | --- | --- | --- | --- | --- |
| D-1_07 | 10.12. | 06:04:36 | 244205–244210 | Nachtmodell (LEAR 03:00, NN per `-Prepare` 04:12) | keine |
| D-1_08 | 10.12. | 07:11:09 | 244271–244276 | LEAR Nachtmodell, NN am Cut-off trainiert | „NN … no prefit model; fit now“ (2) |
| D-1_09 | 10.12. | 08:20:20 | 244590–244595 | Nachtmodell aus `-Prepare` 07:18 | keine |
| D-1_10 | 10.12. | 09:53:04 | 244836–244841 | R0: Payloads von D-1_09 (Phase 1) | R0 (1) |
| D-1_11 | 10.12. | 10:38:42 | 244947–244952 | LEAR Nachtmodell trotz geänderter Trainingszeilen (Zeitregel), NN neu | 5 |
| D-1_12 | 10.12. | 11:40:03 (Wiederholung) | 245257–245262 | wie 11; Hauptlauf 11:00 wartete auf EXAA (vollständig 11:34:20) | 5 |
| D-2 | 11.12. | 11:17:55 | 245164–245169 | Nachtmodell; EXAA vollständig 11:12:21 | keine |
| D-3 | 12.12. | 11:23:51 | 245179–245184 | Nachtmodell | keine |

**Ablauf der Nacht und was schiefging** (Phase 1 wurde um 03:25 auf `main` gemergt, `2d8805a9`; die Tasks standen bis
ca. 05:30 noch auf dem alten Zeitplan):

1. **03:00 D-1_07 Nachttraining (alter Code):** SQRA-Historie 07.–09.12. nachgerechnet (2 042 s), LEAR trainiert (874 s),
   dann Abbruch beim NN: „Feature cache D-1_07 is stale“. Ursache: der parallel gestartete alte Task D-1_08 (03:30)
   holte währenddessen neue Daten. Das NN-Training las den Cache von der Festplatte statt der Tabelle des Laufs.
2. **03:30 D-1_08 (Task) von Hand abgebrochen:** hinterließ ein halbes `git pull --rebase` (`.git/rebase-merge`);
   von Hand bereinigt, danach Pull auf den neuen Stand.
3. **04:12–05:17 Trainings von Hand** (Konsole), mit dem neuen Code: D-1_07 `-Prepare` (LEAR behalten, nur NN,
   212 s), dann die Kette D-1_12 (1 270 s) und D-1_11 (2 255 s, 1 Historientag). Der alte Task D-1_09 train (04:00)
   wurde vorher deaktiviert, die neuen Tasks gegen 04:00 registriert.
4. **05:17 D-1_08 in der Kette:** Historie 3 Tage (1 935 s) und LEAR (857 s) fertig, dann wieder Abbruch beim NN
   („stale cache“). Ursache diesmal: der D-1_07-Task um 06:00 entfernte die Sperre des laufenden Trainings als verwaist
   (die Startzeit des Konsolen-Prozesses war für den Task nicht lesbar), lief parallel, holte Daten und brach dabei
   ein `git pull` ab (`could not reset --hard`). D-1_07 reichte trotzdem korrekt ein (Code war bereits neu). D-1_09 in
   der Kette wurde wegen der 05:50-Grenze übersprungen (vorgesehen).
5. **07:18 D-1_09 `-Prepare`** (1 072 s, LEAR und NN neu), danach liefen 08:15 bis 11:50 alle Läufe planmäßig.

**Fixes (beide am 09.12. auf `main`, `3b57a402`):**
- `run_cutoff.ps1`: Ist die Startzeit des Sperr-Eigentümers nicht lesbar, gilt er als lebendig (`90454c68`).
- `live_cutoff.py`: Das NN nimmt die Tabelle, die der Lauf selbst gebaut hat, nicht den Cache von der Festplatte
  (`84306c81`; für D-1_09 und D-1_12 geprüft: identische Merkmale, gleicher Fingerprint, Nachtmodelle bleiben gültig).
- Außerdem (`80cac0b6`): ein `-NoGit`-Probelauf im Worktree setzt den gemeinsamen Tag `live-ok` nicht mehr.

**Befunde:**
- Die Rückfallregeln griffen wie vorgesehen: R0 bei 10 Uhr; EXAA-Warten bei 12 Uhr (Hauptlauf 11:00 ohne Einreichung,
  Wiederholung 11:30 mit EXAA); Zeitregel „Nachtmodell statt Neufit“ bei 11 und 12. Der VM-Probelauf um 03:16
  (Worktree, ohne Einreichung) hatte zusätzlich 00 UTC als Wetter-Rückfall, R2 (MaxBex 384 und Last 192 Werte vom
  Vortag) und R0 bis D-2 bestätigt.
- **Offen:** Bei D-1_11 und D-1_12 änderten sich die Trainingszeilen zwischen Nachttraining (04:17–05:17) und Cut-off
  (10:30 bzw. 11:00), ebenso die NN-Trainingszeilen. Welche Quelle sich ändert (Day-Ahead-Last-Revision, JAO-Neuabfrage
  der letzten 2 Tage, Gas vorläufig → final) ist ungeprüft. Wiederholt sich das täglich, arbeiten 11 und 12 live mit
  einem Nachtmodell, dem der jüngste Datenstand fehlt.
- Konsolenläufe neben Tasks waren die Fehlerquelle dieser Nacht; ab dem Fix koordiniert die Sperre beide.

### 7.9 Live-Tag 19.12.2026 (Liefertag 20.12.): SDAC von D-1 fehlte bei ENTSO-E

**Ablauf** (VM-Logs `results/live/vm_logs/D-1_0*_2026-12-19_*.log`):
- ENTSO-E lieferte die SDAC-Preise des Liefertags 19.12. (Auktion 18.12., 12:00) nicht. Schon das Nachttraining
  (03:00) meldete `SDAC fehlt an ['2026-12-19']`; um 06:00 zusätzlich Gateway-Timeouts (HTTP 599,
  `uu-gateway-router/connectTimeout`). Um 07:05 und 08:15 antwortete ENTSO-E normal (Dezember bis 18.12., derselbe
  Key holte die Wochenlast mit 878 Werten), der 19.12. fehlte weiter. Kein 401/403/429 im Log, also kein Key- oder Limitproblem.
- Folge: `price_lag1` (d-1) und beim NN der Niveau-Anker der Zielzeile 20.12. fehlten → `target 2026-12-20 has incomplete
  inputs: price lags`. Hauptläufe ohne Einreichung, Wiederholungen mit R0:

| Cut-off | Hauptlauf | Wiederholung | eingereicht (R0) | Arena-IDs |
| --- | --- | --- | --- | --- |
| D-1_07 | 06:00 wartet | 06:15 | Payloads von D-2 | 273626–273631 |
| D-1_08 | 07:05 wartet | 07:20 | Payloads von 07 (= D-2) | 273712–273717 |
| D-1_09 | 08:15 wartet | 08:30 | Payloads von 08 (= D-2) | 274018–274023 |

- Das Nachttraining lief trotzdem ohne Flag durch: Tage ohne realisierten Preis fallen in `daily_matrix` still weg,
  also wurde nur bis 18.12. trainiert (D-1_07: 418 statt 419 Merkmalstage). Bei der Prognose ist der 19.12. dagegen
  Eingang der Zielzeile und nicht weglassbar.

**Ursache im Code:** Der energy-charts-Rückfall in `scripts/data/fetch_entsoe_prices.py` (seit 01.12. wegen 21.11.)
füllte nur Tage *vor* dem Lauftag. Für D-3/D-2 reicht das (Lags in der Vergangenheit), für D-1 ist der Lag d-1 der
Lauftag selbst. energy-charts hatte den 19.12. vollständig (96/96 Viertelstunden, Mittel 132,08 €/MWh, abgefragt 08:30).

**Fix** (`8b533f6d`, auf `main` seit 19.12. ca. 08:50, Teja OK): (1) Ergänzung bis einschließlich Lauftag, nie der Folgetag
(`fillable_gaps`); (2) ein energy-charts-Tag wird nur übernommen und zwischengespeichert, wenn er vollständig ist
(92/96/100 MTU), damit keine Teilantwort im Cache bleibt; (3) ein Fehler bei energy-charts bricht den ENTSO-E-Abruf nicht ab.
Liefert ENTSO-E den Tag später, ersetzen dessen Werte beim nächsten Abruf die energy-charts-Werte.
Tests: `tests/test_sdac_energy_charts_fill.py` (5, bestanden). Simulation mit echter energy-charts-Antwort und der Preisdatei
von `main` (ENTSO-E ohne 19.12.): 19.12. mit 96 Werten ergänzt, 20.12. nicht, 21.11. weiter aus dem Cache; danach
`price_lag1` der Zielzeile 20.12. bei D-1_09 bis _12 vollständig (Zielzeile 09 ohne Lücke). Nicht auf der VM vorab getestet.

**Live-Nachweis D-1_10:** erfolgreich. Die VM zog `main` mit dem Fix (Code `2c7162c6` enthält `8b533f6d`). Die Vorbereitung 09:05 ergänzte den 19.12. (Preisdatei: 96 Zeilen `source=energy-charts`), baute 419 Merkmalstage und trainierte LEAR (873 s) und NN neu, weil sich die Trainingszeilen gegenüber der Nacht geändert hatten (fertig ca. 09:23). Abschluss 09:53: eigene Prognose, keine Flags, alle 6 Payloads ohne `fallback_from` eingereicht (Arena-IDs 274530–274535; SQRA-Mittel 190,76, Breite 95 % 149,74; NN-Punkt-Mittel 169,37 €/MWh). Nebenbefund: JAO `maxnetpos` meldete für den Liefertag 19.12. einen Fehler („fehlend 1“), MaxBex für den 20.12. kam vollständig; ohne Auswirkung auf diesen Lauf (keine Flags), Ursache ungeprüft.

**Für die Auswertung:** Liefertag 20.12. ist in den Tracks 07, 08 und 09 R0 (D-2-Payloads). In der Hypothese-A-Auswertung
„wie eingereicht“ ist der Schritt 07 → 08 → 09 an diesem Tag null; kennzeichnen.

**Offen:** Das Nachttraining sollte einen fehlenden letzten Trainingstag als Flag melden (ungebaut). Übereinstimmung
energy-charts = ENTSO-E ist nur an 193 Viertelstunden um den 21.11. geprüft (`fetch_entsoe_prices.py`, Docstring);
für den 19.12. nachprüfen, sobald ENTSO-E den Tag liefert.

### 7.10 Fehlende Wochenlast (27.12.2026, auf `main` seit `7303f968`)

**Vorfall:** ENTSO-E hat ab Liefertag 28.12. keine Wochenlast DE-LU veröffentlicht. Der Logger sah sie am 11.12. und 18.12.
(freitags) um 10:07; am Freitag, dem 25.12., kam nichts (vermutlich wegen des Feiertags, nicht belegt). D-1_08 wartete um
07:05 und reichte um 07:20 per R0 die Payloads von D-1_07 ein. Betroffen sind alle Cut-offs mit Wochenlast (08 bis 12),
nicht D-1_07, D-2 und D-3. Freitag, der 01.01., ist ebenfalls ein Feiertag.

**Umsetzung (R2 Wochenlast, nur 11 und 12):** Ersatz = letzter veröffentlichter Wert desselben Wochentags ohne bundesweiten Feiertag, höchstens
4 Wochen alt; an Feiertagen der letzte Sonntag. Nur die Zielzeile wird gefüllt, der Lauf bekommt ein Flag; ohne Referenztag
gilt weiter R0. Am 27.12. (Liefertag 28.12.) reichten 08 bis 12 alle die Payloads von D-1_07 ein. Abweichung vom R1-Plan vom 09.12. (Modell ohne Wochenlast), weil dafür zusätzliche Nachtmodelle nötig wären.
Tests: `tests/test_live_fallbacks.py`.

**Güte des Ersatzes** (`scripts/analysis/week_load_substitute.py` -> `reports/d1_backtest/week_load_substitute.json`; je Tag gilt die
ganze Veröffentlichung Mo–So als fehlend; mittlerer absoluter Fehler Minimum / Maximum in GW): normale Tage 1,41 / 1,90 (n = 408),
Feiertage 2,56 / 4,61 (n = 10), 24.12.–06.01. ohne Feiertage 5,43 / 8,43 (n = 13).

**Wirkung auf die Prognose** (`scripts/analysis/week_load_sensitivity.py` -> `week_load_sensitivity_<cutoff>.json`; Nachtmodelle für den
27.12., 60 Liefertage bis 27.12., mittlere absolute Änderung in €/MWh, in Klammern die 10 Tage mit mehr als 4 GW Fehler im
Maximum). Nur die Änderung, keine Güte: die meisten Tage sind Trainingstage dieser Modelle.

| Cut-off | LEAR Ø3 | Punkt-NN | Quantil-NN (Median) |
| --- | --- | --- | --- |
| D-1_08 | 5,72 (18,03) | 4,23 (9,24) | 2,35 (5,05) |
| D-1_10 | 5,75 (18,04) | 4,74 (10,72) | 2,64 (6,11) |
| D-1_11 | 0,65 (1,24) | 3,09 (7,13) | 3,04 (4,79) |
| D-1_12 | 0,08 (0,25) | 0,88 (3,19) | 0,85 (2,64) |

D-1_09 ist nicht gemessen (gleiche Eingänge wie 10 ohne MaxBex). Bei 11 und 12 liegt die Day-Ahead-Last vor, die Wochenlast trägt
dort wenig bei; bei 08 und 10 ist sie die einzige Lastinformation.

**Umgesetzt:** Ersatz nur für 11 und 12 (`WEEK_LOAD_FILL`), für 08 bis 10 weiter R0.
R0 ersetzt bei 11 und 12 auch die Day-Ahead-Last und EXAA, bei 08 bis 10 gehen nur Schritte mit kleinem, nicht signifikantem
Gewinn verloren (5.4).

**Nutzen der Wochenlast je Cut-off** (`scripts/analysis/week_load_ablation.py` -> `reports/d1_backtest/week_load_ablation.json`; NN mit
und ohne `load_week_min/max` neu trainiert, 01.09.–30.11.2026, n = 91 Tage, 5 Seeds; 08 = gespeicherte Backtests 07 gegen 08).
Verlust ohne → mit, positiver Gewinn = Wochenlast hilft:

| Cut-off | Punkt RMSE/Tag | Gewinn [95-%-KI] | GW p | Quantil Pinball/Tag | Gewinn [95-%-KI] | GW p |
| --- | --- | --- | --- | --- | --- | --- |
| D-1_08 | 33,32 → 32,79 | +1,6 % [−1,1; 4,3] | 0,86 | 7,65 → 7,76 | −1,4 % [−4,7; 1,9] | 0,65 |
| D-1_09 | 32,87 → 32,74 | +0,4 % [−2,1; 2,8] | 1,00 | 7,89 → 7,86 | +0,4 % [−2,2; 3,0] | 1,00 |
| D-1_10 | 32,53 → 32,71 | −0,6 % [−3,0; 1,9] | 1,00 | 7,82 → 7,71 | +1,4 % [−0,8; 3,6] | 0,69 |
| D-1_11 | 31,40 → 32,09 | −2,2 % [−4,5; 0,2] | 0,038 | 7,68 → 7,58 | +1,4 % [−0,9; 3,6] | 0,18 |
| D-1_12 | 18,21 → 18,29 | −0,4 % [−1,4; 0,5] | 0,80 | 4,24 → 4,28 | −1,0 % [−2,5; 0,6] | 0,76 |

Kein Vergleich zeigt einen signifikanten Nutzen; das kleinste p (11, Punkt) spricht gegen die Wochenlast und hält Holm über
10 Vergleiche nicht (0,38). Korrelation mit dem Tagesmittelpreis (n = 446): Minimum 0,28, Maximum 0,32; nur Mo–Fr (n = 318) 0,19 / 0,21;
Tagesänderungen 0,33 / 0,45. Korrelation der Tagesänderung des Maximums mit dem Niveaufehler des Modells ohne Wochenlast:
0,06 bis 0,21. Einschränkungen: Testtage gesehen, nur NN (LEAR nicht getestet), KI aus gepaartem t ohne Autokorrelation, Herbst ohne
Weihnachtszeit; kein Beleg für Wirkungslosigkeit, das KI lässt einige Prozent in beide Richtungen zu.

**Probe des Vorfalls** (Lauf 27.12. für den 28.12., Container, ohne Einreichung): 11 und 12 laufen mit Exit 0 und Flag, Ersatz vom 21.12.
(43,9 / 69,8 GW), eigene Prognosen aller Modelle. Gegen die Preise von energy-charts (Tagesmittel 32,9 €/MWh) hätte das Ensemble
einen Pinball von 7,42 (11) bzw. 5,60 (12) statt 9,50 (Kopie von 07) erreicht; n = 1, nur beschreibend.

**Für die Auswertung:** Tage mit R0 oder Ersatz wegen der Wochenlast in den Nachbarvergleichen kennzeichnen.

### 7.11 Modelle ohne Wochenlast bei Ausfall (R1, 28.12.2026, auf `main` seit `0d2b8e3f`)

**Regel (Teja 28.12.):** Fehlt beim Nachttraining die Wochenlast des Zieltags, trainieren D-1_09 bis D-1_12 LEAR und beide NN ohne
`load_week_min/max` anstelle der normalen Modelle (keine zusätzliche Trainingszeit, weil die Wochenlast wöchentlich erscheint).
Tagesläufe folgen dem Nachtmodell, auch wenn die Wochenlast nachträglich erscheint (sonst LEAR-Neufit vor der Frist). R2 (Vorwochenwert,
7.10) und R0 bleiben als Reserve. 08 bleibt bei R0. In R1 kein Nachrechnen fehlender SQRA-Historientage (ca. 15 min je Tag und
Cut-off in der Nachtkette). Tests: `tests/test_live_fallbacks.py`.

**Näherung:** Die SQRA-Kalibrierung nutzt gespeicherte LEAR-Prognosen mit Wochenlast.

**LEAR mit und ohne Wochenlast** (`scripts/analysis/week_load_lear_ablation.py` -> `reports/d1_backtest/week_load_lear_ablation_<cutoff>.json`;
Mittel der Fenster 56 und 112, jeder 4. Tag 01.10.–27.12., n = 22, RMSE/Tag): D-1_09 37,69 mit / 37,09 ohne (−1,6 %, 95-%-KI −13,5 bis
+10,3 %, t p = 0,78); D-1_10 37,85 / 36,86 (−2,6 %, KI −15,0 bis +9,8 %, p = 0,67). Kein nachweisbarer Unterschied, aber geringe
Trennschärfe; Fenster 364 sowie 11 und 12 nicht geprüft. Mittlere absolute Differenz der Prognosen 12,5 bzw. 13,2 €/MWh.

**Probe** (Lauf 27.12. für den 28.12., Container, ohne Einreichung, Training und Prognose Exit 0; Pinball Ensemble, n = 1, beschreibend):
Kopie von 07 9,50; ohne Wochenlast 09: 10,67, 10: 8,52, 11: 8,22, 12: 5,29; mit Vorwochenwert 11: 7,42, 12: 5,60.

**Für die Auswertung:** R1-Tage kennzeichnen (Flag `R1:` im `run_log.json`).

### 7.12 EXAA-Preise fehlen bei ENTSO-E (28./29.12.2026; Ersatzquelle und Kalenderkorrektur auf `main` seit 31.12.)

- **Befund:** Für die Liefertage 29. und 30.12. liefert ENTSO-E keine EXAA-Preise (sequence 2), auch am Folgetag nicht
  (`manifest_prices.json`, Abruf 29.12. 11:41: `days_missing` 29. und 30.12.). SDAC kommt normal. An den 20 Lauftagen
  08.–27.12. war EXAA in D-2 und D-1_12 immer vollständig.
- **Die Auktionen fanden statt:** EXAA zeigt auf der eigenen Seite alle 96 Viertelstunden für DE (Auktionstage 28. und 29.12.,
  Tagesmittel Base 58,70 und 78,79 €/MWh). Die Lücke liegt also zwischen EXAA und ENTSO-E, nicht am Markt; Ursache unbekannt.
- **Folge:** D-2 am 28., 29. und 30.12. je 2 von 6 Einreichungen (NN ohne EXAA um 11:40, Regel 10.3n), D-1_12 an diesen Tagen
  6 von 6 als Kopie von D-1_11 (R0).
- **Ersatzquelle exaa.at** (`scripts/data/fetch_entsoe_prices.py`, Tests `tests/test_exaa_site_fill.py`): Jeder EXAA-Abruf sichert die auf
  `https://www.exaa.at/data/trading-results` angebotenen Liefertage (am 29.12. zwei) als Auktionstag + 96 Preise unter
  `data/training/entsoe/raw/exaa_site/<Tag>.json.gz`. Fehlt ein Tag bei ENTSO-E, wird er daraus ergänzt (Spalte `source = exaa.at`), auch als
  Trainingszeile. ENTSO-E hat Vorrang. Gespeichert wird nur bei 96 vollständigen Produkten und Auktionstag vor dem Liefertag; ein Fehler
  der Seite bricht den Abruf nie ab. Das Log zeigt die Quelle, der Lauf bekommt ein Flag (gelb). Tage mit Zeitumstellung sind nicht abgedeckt.
- **Noch ungeprüft:** Gleichheit mit der ENTSO-E-Reihe (kein gemeinsamer Tag; der Abruf protokolliert ab dann die maximale
  Differenz) und die Uhrzeit, ab der die Seite die Preise zeigt. Das Mittel der Viertelstundenpreise entspricht dem Stundenpreis auf 0,005 €/MWh.
- **Datennutzung:** Historische EXAA-Daten vertreibt die Wiener Börse; ob die Ablage im öffentlichen Repo zulässig ist, ist nicht geklärt.
- **Probelauf** (Cloud, Stand `main` plus Änderung, Lauftag 29.12., ENTSO-E-Lücke nachgestellt, Nachttraining und Wiederholung, ohne Einreichung):
  D-2 und D-1_12 Exit 0, alle vier Prognosen (Punkt-NN, Quantil-NN, SQRA, Ensemble) mit je 96 Werten, Nachtmodelle ohne
  Neufit verwendet. D-1_12 rechnet das Ensemble wieder als B6 mit EXAA (Mittel 80,9 €/MWh). Payload-Schritt nicht prüfbar (Arena-API in der Cloud gesperrt).
- **Kalender korrigiert:** `pipeline/features/exaa.py:auction_age` nutzt jetzt den offiziellen EXAA-Handelskalender 2026/2027 (`EXAA_CLOSED`) statt der
  österreichischen Feiertage: keine Auktion am Karfreitag, 24.12. und 31.12., dafür am 06.01., 04.06. und 08.12.2026 eine. Für 2025 ist der
  Kalender nicht mehr online, gleiche Regel, 26.12.2025 als geschlossen angenommen. Vorher falsch: Liefertag 09.12. galt als alt, war
  aber frisch; 25.12. und 01.01. galten als frisch, sind aber 2 Tage alt; 07.01. galt als alt, ist aber frisch.
- **Wirkung der Korrektur** (Branch `claude/clever-cray-xtv8d4`: `scripts/analysis/nn_d1_12_calendar_check.py` → `reports/nn_tuning/D-1_12_calendar_check.json`, Fehlerkorrektur, keine
  Auswahlregel): Quantil-NN Pinball Herbst (n = 91) 4,279 → 4,275, Dezember (n = 27) 6,66 → 6,49 (+2,6 %); Punkt-NN RMSE Herbst
  18,29 → 18,25, Dezember 24,37 → 24,00 (+1,5 %). Alle 95-%-Intervalle enthalten 0. Die Backtests in 5.9–5.14 nutzen noch den alten Kalender.
- **Absturz am Monatswechsel (31.12.):** Der Abruf lädt je Kalendermonat. Für Januar hatte ENTSO-E noch keine EXAA-Preise und keine Last;
  der leere Teil machte aus der Zeitspalte Text, und der Abruf brach ab („EXAA fetch failed“, Last: `Can only use .dt accessor`). Folge am 31.12.:
  D-2 2 von 6, D-1_11 Kopie von D-1_10 (Day-Ahead-Last fehlte), D-1_12 Kopie von D-1_11. Behoben in `scripts/data/entsoe_api.py`
  (`parse_timeseries` liefert leere Tabellen mit festen Datentypen), Test `test_fetch_survives_a_month_without_data` (scheitert ohne die Korrektur).

## 8. Limitationen

- **In-Sample:** E3 auf den Herbsttagen gewählt, Herbsttage gesehen, keine Validierungstage für D-1. SQRA und Ensembles
  nur n = 31, Dezember n = 6.
- **Laufmix (E1):** Bei 07/08 (im Sommer auch 09/10) sind die Trainingsläufe 3 h frischer als der Live-Lauf; das Modell
  vertraut dem Wetter eher zu stark. Nicht quantifiziert.
- **Wind nur 10 m**, Leistungskurve nicht genutzt (5.8). **Keine EPS-Streuung (E5):** Intervallbreite unabhängig von der Wetterunsicherheit.
- **Sommer-Ablation unrein:** 10 → 11 ändert im Sommer auch den Wetterlauf; Winter-Auswertung nur n = 37.
- **Day-Ahead-Last:** Training nutzt die zuletzt abgerufene Version; Revisionen nach 10:00 an D-1 sind ungeprüft
  (mögliches Leck). Veröffentlichungszeit nicht gemessen (gesetzliche Frist 10:00, unsere 10-min-Regel braucht 09:50).
- **MaxBex-Zeit widersprüchlich** (Code „~10:45“, Messung `lastModifiedOn` 09:50–09:52); keine eigene Messung im Repo.
  Nur Obergrenzen: Commit der Rohdatei für den Liefertag 09.12. am 08.12. um 10:50 Berlin (`03f4d65e`; die Datei
  enthält kein `lastModifiedOn`), Live-Abruf D-1_12 am 08.12. um 11:27 mit rc 0. Beides entscheidet nicht zwischen 09:50 und 10:45.
- **Wetter-Verfügbarkeit** nur n = 1–2 (DWD 03 UTC 05:06, 06 UTC 08:05 bzw. vor 08:22); bei 09:00 unter 1 h Puffer.
- **Rückfalltage** (ab 09.12.): An einem R0-Tag ist ein Cut-off identisch mit seinem Vorgänger; R2 setzt Vortageswerte
  ein, die das Modell im Training nie als Ersatz gesehen hat (Wirkung nicht quantifiziert). Bis Phase 3 fällt ein
  Cut-off ohne Wochenlast per R0 bis auf 07 zurück; bis Phase 2 ist der 10-Uhr-Track gleich 09.
- **Maschinenmix LEAR:** 07 Cloud, 08/09 Mac, 10 und 11 (56/112) Cloud, 11 (364) und 12 Teja/Mac (Commit-Autoren,
  5.1); bei D-3 gemessen bis 12 €/MWh je Slot Unterschied zwischen Maschinen. Für D-1 nicht gemessen; die Vergleiche
  07 → 08 und 10 → 11 → 12 (Hypothesen A und B) sind mit der Maschine vermischt, D-1_11 sogar innerhalb des
  Cut-offs. Live zählt die VM.
- **Laufzeit am Cut-off:** Ohne passendes Nachtmodell 2 161 s (D-1_09; davon ca. 1 047 s für das Nachrechnen von
  2 fehlenden SQRA-Historientagen, t = 133,8 → 1 180,6 s) bzw. 1 377 s (D-1_12). Die Nachtmodelle werden
  kaum wiederverwendet, solange sich die Trainingstabelle zwischen Nacht und Cut-off ändert.

## 9. Offene Punkte

1. ~~Phase 1 und 2 live schalten~~ (09.12. erledigt, 7.8). Offen: täglich prüfen, ob Nachtkette und 09:05–09:58 laufen;
   klären, warum sich bei D-1_11/12 die Trainingszeilen zwischen Nacht und Cut-off ändern (7.8).
2. **Phase 2** (Tausch 10 ↔ 11, Backtest 10, Lauf 09:35/09:53/09:58) und **Phase 3** (R1 Wochenlast), siehe 7.1.
3. **Veröffentlichungszeiten** von Day-Ahead-Last, MaxBex und EXAA: jeder Lauf protokolliert die Abrufzeit; ein eigener
   Logger ist zurückgestellt (Teja 09.12.: „schauen wir dann“). DWD-Abruffehler (rc ≠ 0) als Flag melden.
4. **E8 entscheiden** je Cut-off, Regel vorab (bei 12: Ensemble 19,08 vs. SQRA-Median 18,26 vs. EXAA-naiv 18,55, n = 31).
5. **Hypothese B formal testen** (Tagesdifferenzen der Verbesserungen, einseitig, mit n); Testplan für 07–09 festlegen.
6. **Variante `level="exaa"`** bei 12: neu registriert als V1 in 5.9 (15.12.); Entscheidung nach dem Mac-Lauf.
7. **LEAR-Teil der Windvarianten** (D-1_08 a/p) ist nicht gelaufen; nach dem NN-Ergebnis entbehrlich, aber in der
   Präregistrierung vorgesehen — Entscheidung dokumentieren.
8. **E5:** EPS-Historie extrahieren, dann Ablation. **E6:** Wochenlast-Logger auswerten (`log_week_load.py --report`).
9. **GW-Implementierung prüfen** (viele p = 1,0, Abweichung zum t-Test).
10. **Arena-Tracks** (geklärt 15.12., Abgleich über die Arena-API, Skript noch nicht im Repo): je Track zählt die letzte
    gültige Abgabe vor 12:00 − Offset (Offsets 0/60/…/300 min = Tracks 12 bis 07 Uhr); D-3/D-2 haben keine eigenen Tracks
    und erscheinen in allen Tracks, solange nichts Späteres kommt. Liefertage 07.–12.12.: 216 von 216 Track-Werten
    (3 Accounts × 2 Challenges × 6 Tracks × 6 Tage) gleich den lokalen Payloads (max. Abweichung 0,0). Arena-Wertung =
    Mittel der Tages-RMSE.
11. **Live-Auswertung** 10.12.–10.01. über alle Cut-offs (welcher Account wann mit welchem Rückfall; Marker und
    `fallback_*.json` enthalten die Herkunft).
12. Cache-Test `test_train_and_live_tables_differ_only_in_weather` auf der VM ausführen; SQRA-Neuberechnung D-1_07
    dokumentieren; Merkmals-Commit von LEAR D-1_11 Fenster 364 (397 Zeilen) prüfen.

## 10. Abweichungen zu anderen Dokumenten (zu bereinigen)

- ~~CLAUDE.md, Cut-off-Tabelle~~ (09.12. angepasst: 10 MaxBex ab Phase 2, 11 Last, 12 mit 06 UTC); offen: „Wochenlast“
  auch bei 07 (laut E2 nicht).
- CLAUDE.md und `notizen.md` (07.12.): VM-Zeiten 05:20/05:45/08:10 bzw. 06:15/07:00/08:35 und „noch nicht auf `main`“;
  gültig sind seit 09.12. 06:00/07:05/08:15 bzw. 06:15/07:20/08:30 (7.4), D-1 läuft seit 08.12. von `main`.
- CLAUDE.md und `notizen.md`: „06 UTC 403 Läufe (ab 25.10.2025, fehlt 21.01./18.06.)“; das widerspricht dem eigenen
  Zeitraum (25.10.2025–05.12.2026 = 407 Lauftage − 2 = 405) und der dort ebenfalls genannten Trainingstabelle mit 405
  Liefertagen (`data_coverage.json`: 405). Richtig ist 405.
- `input_variablen_je_cutoff.md`: Trainingsfenster D-1 „ab 19.06.2026“; mit E1 ab 25./26.10.2025.
- `datenquellen.md`: für 12:00 ICON-D2 09 UTC.
- CLAUDE.md „Nächste Schritte“: JAO-Monitoring „für MaxBex bei 10:00“.
- `eval_d1_overview.py`, Docstring: „LEAR D-1_11 has only the 56- and 112-day windows“ (seit `6f5e48f5` alle drei).

## 11. Referenzen

| Was | Wo |
| --- | --- |
| Merkmale, Cut-off-Registry, Laufmix | `pipeline/features/icon_d1.py`, `tests/test_features_icon_d1.py` |
| Wind 120 m, Verhältnis, Leistungskurve | `pipeline/features/wind120.py`, `scripts/analysis/fit_wind120_ratio.py`, `run_d1_wind_variants.sh`, `eval_d1_wind_variants.py` |
| LSDF-Extraktion, DWD live, Regionen | `scripts/data/extract_lsdf_icon_d2.py`, `fetch_icon_d2_dwd.py`, `inspect_lsdf.py`, `icon_d2_regions.py`, `scripts/live/extract_lsdf.ps1` |
| LEAR/SQRA D-1 | `pipeline/lear/cutoff_backtest.py`, `scripts/analysis/run_d1_backtests.sh`, `run_d1_late_lear.sh`, `assemble_d1_09.py`, `append_lear_days.py`, `results/cutoff_backtest/D-1_<hh>/` |
| NN D-1 | `pipeline/nn/`, `reports/nn_tuning/D-1_<hh>[_point].json`, `results/nn_backtest/D-1_<hh>/` |
| Auswertungen | `scripts/analysis/eval_d1.py`, `eval_d1_lear.py`, `eval_d1_december.py`, `eval_d1_late.py`, `eval_d1_overview.py`, `plot_d1_december.py`, `plot_d1_data_coverage.py` → `reports/d1_backtest/` |
| Abbildungen | `reports/d1_backtest/data_coverage.png`, `autumn_daily.png`, `december_mtu.png`, `wind_vs_price.png` |
| Live | `pipeline/operational/live_cutoff.py`, `scripts/live/register_tasks.ps1`, `run_cutoff.ps1`, `results/live/D-1_<hh>/`, `results/live/vm_logs/`, `results/live/submissions/` |
| Entscheidungen 06./07.12. | `docs/notion/notizen.md` |
