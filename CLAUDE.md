# CLAUDE.md

Kontext für Claude Code in diesem Repo. Stand: 08.12.2026 (Doku-Ablage; Inhalte der Abschnitte mit eigenem Datum).

Wissenschaftliche Entscheidungen fallen im claude.ai-Projekt "Seminar Day Ahead Forecasting" (Folien, Paper,
`claude/Projektstand.md`) oder hier in Claude Code. **Dokumentiert wird ab 08.12.2026 nur noch im Repo unter
`docs/notion/`** (Notion wird nicht mehr gepflegt; der Ordner ist ein Export der Notion-Seiten vom 08.12. und
behält deshalb den Namen). `docs/notion/` ist der gemeinsame Stand für Chat und Code: vor einer Aufgabe die passende
Datei lesen, neue Entscheidungen und Ergebnisse dort eintragen.
Diese Datei ist die Kurzfassung für die Code-Arbeit. Designentscheidungen (Hypothesen, Modelle, Merkmale,
Fairness-Regeln) nie stillschweigend ändern, sondern vorher mit Teja klären.

Doku (`docs/notion/`, Index `docs/notion/README.md`):
- `input_variablen_je_cutoff.md`: Input-Variablen je Cut-off (Übersicht)
- `datenquellen.md`: Datenquellen (Inhalte, Pakete, Taktung, Vorlauf)
- `regionen.md`: Regionen (Land-Cluster und Offshore)
- `umsetzung_d3_d2.md`: Umsetzung D-3/D-2 (Übersicht)
- `umsetzung_d1.md`: Umsetzung D-1 (Cut-offs 07 bis 12 Uhr)
- `notizen.md`: Notizen (Entscheidungen, u. a. MLP/LSTM 02.12., D-1 06./07.12.)
- `papers/`: Paper-Zusammenfassungen (10)

## Rahmen

- KIT-Seminar Energiewirtschaft: Real-Time Day-Ahead Electricity Price Forecasting Challenge (DE-LU,
  15-Minuten-Preise, Energy Arena). Ziel: Note 1,0, also gründlich, nachvollziehbar, Aussagen hinterfragen.
- Ausgangspunkt: Eiser et al. (2026), LEAR + SQRA; Upstream-Repo github.com/philipprisk/DA_Price_Forecasting_Pipeline_DE_LU.
  Dieses Repo ist Tejas eigener, operativer Stand (origin: TejaChilakala/A-Real-Time-Day-Ahead-Electricity-Price-Forecasting-Challenge).
- Termine: Zwischenpräsentation 02.12.2026; bis 07.12. nur Cut-off D-3 (erste Live-Einreichung), weitere Cut-offs
  danach in der Reihenfolge D-2, dann D-1; NN im Backtest bis ca. 09.12.; Challenge-Einreichungen
  07.12.2026 bis 09.01.2027 (Prognosetage 10.12. bis 10.01.); Abbruchkriterium NN am 21.12.; Abgabe der Arbeit 20.01.2027.

## Arbeitsweise

- Mit Teja auf Deutsch sprechen. Code, Kommentare, Docstrings und Commit-Messages auf Englisch (die Arbeit ist englisch).
  Ältere Skripte unter `scripts/data/` haben noch deutsche Docstrings; beim nächsten Anfassen umstellen.
- **Begründungsstil:** statistisch, logisch, wissenschaftlich. Jede Aussage mit Kennzahl, Test, Stichprobe (n) und
  Quelle bzw. Skript belegen; Annahmen und Einschränkungen explizit nennen. Keine schwammigen Formulierungen
  ("eher", "wahrscheinlich hilfreich") ohne Quantifizierung. Teja versteht Fachbegriffe, nicht vereinfachen.
- **Doku im Repo:** Jede Entscheidung und Umsetzung sofort in die passende Datei unter `docs/notion/` einarbeiten
  (D-3/D-2: `umsetzung_d3_d2.md`, D-1: `umsetzung_d1.md`), im selben Commit wie der Code, den sie beschreibt.
  Keine chronologische Liste, sondern thematische Übersicht (Stand, Merkmale, Befunde, Entscheidungen mit Begründung,
  Limitationen, offene Punkte, Referenzen) mit Abbildungen und Tabellen; bei Bedarf umstrukturieren. Dient Teja als
  Grundlage für die Seminararbeit. Zahlen in der Doku nur aus Skripten im Repo (reproduzierbar).
- Abbildungen: PNG/SVG unter `reports/` ablegen und in der Doku per Pfad verlinken (kein Upload); Kennzahlen als JSON daneben.
- Seit 02.12.: D-3 und D-2 werden hier in Claude Code komplett gebaut (Merkmale, LEAR/SQRA, NN, Live-Ablauf),
  Schritt für Schritt. Arbeitsbranch `data_processing`.
- Erst den Plan erklären, dann nach Tejas OK ausführen. Teja schreibt keinen Code selbst, prüft aber und muss alles
  erklären können: Entscheidungen kurz begründen.
- Ungeprüftes als ungeprüft kennzeichnen. Keine Zahlen erfinden, Ergebnisse nur aus tatsächlich ausgeführten Läufen berichten.
- Kleine, nachvollziehbare Commits auf dem Arbeitsbranch. Bestehende Tests nicht brechen: `python -m pytest tests`
  (6 Testdateien importieren `remodels` und laufen nur mit Python 3.9: test_operational_pipeline,
  test_sqra_calibration_modes, test_evaluation_modules, test_lear_modules, test_benchmarks, test_dst_pipeline_integration).
- Was nur lokal geht (ENTSO-E mit Key, Open-Meteo-Tageslimit, LSDF auf der KIT-VM), schreibt Claude als Skript,
  Teja führt es aus und schickt die Ausgabe.

## Sicherheit

- `.env` nie lesen, ausgeben, kopieren oder committen. Keys nur über Umgebungsvariablen (`ENTSOE_API_KEY`,
  `ENERGY_ARENA_API_KEY`). `.env.example` bleibt Vorlage ohne echte Werte.
- Beim Testen immer `--no-submit`. Echte Einreichungen bei der Energy Arena nur nach ausdrücklichem OK von Teja.
- Folien und Paper-Originale nicht ins Repo (Urheberrecht); Zusammenfassungen unter `docs/notion/papers/`.

## Forschungsfrage und Hypothesen

How does information arriving before gate closure sharpen point and probabilistic DE-LU day-ahead price forecasts,
and does a nonlinear neural network exploit this information differently from the linear LEAR/SQRA benchmark?

- Entscheidung 03.12. (Teja): Punktprognose ist im Seminar Pflicht, Quantile optional -> Priorität Punkt, dann Quantile.
  Die Arena bewertet die Punkt-Challenge mit RMSE, also ist der bedingte Mittelwert optimal (nicht der Median).
  Forschungsfrage und Hypothesen A/B gelten für Punkt (primär: RMSE pro Tag) und Quantile (sekundär: Pinball pro Tag),
  jeweils GW-Test mit Holm-Korrektur. Punkt-NN: eigenes MLP mit MSE-Verlust (`Config(loss="mse")`).

- A: Welche neue Information verbessert die Punkt- und Quantilprognose des NN innerhalb von D-1? Erwartung: Last- und
  EXAA-Ankunft verbessern signifikant, ein neuerer Wetterlauf allein nicht. Benachbarte Cut-offs unterscheiden
  sich um genau eine Information (Cut-off-Folge = Ablation). Test: RMSE pro Tag (Punkt) und Pinball pro Tag (Quantile), drei vorab festgelegte
  Nachbarvergleiche, Giacomini-White, Holm-Korrektur.
- B: Beim EXAA-Schritt (11 -> 12 Uhr) verbessert sich LEAR stärker als das NN. Test: pro Tag
  (Verbesserung LEAR) minus (Verbesserung NN), Mittelwert > 0. B setzt nicht voraus, dass das NN insgesamt besser ist.

## Cut-offs und Informationsstand (Stand 02.12., Details und Begründungen in `docs/notion/input_variablen_je_cutoff.md`)

| Cut-off | Preis-Lags | Wetter | Last (ENTSO-E) | MaxBex (JAO) | EXAA |
|---|---|---|---|---|---|
| D-3 12:00 | d-3, d-7 | IFS 00 UTC D-3 (+ IFS-ENS) | Wochenlast | nein | nein |
| D-2 12:00 | d-2, d-3, d-7 | IFS 00 UTC D-2 (+ IFS-ENS) | Wochenlast | nein | EXAA von D-1 als Lag (entschieden 03.12.) |
| D-1 07:00 / 08:00 | d-1, d-2, d-7 | ICON-D2 03 UTC (EPS 00 UTC) | Wochenlast | nein | nein |
| D-1 09:00 | d-1, d-2, d-7 | ICON-D2 06 UTC (EPS 03 UTC); Sommer 03 UTC | Wochenlast | nein | nein |
| D-1 10:00 | d-1, d-2, d-7 | ICON-D2 06 UTC (Sommer 03 UTC) | Wochenlast | ja (live ab Lauftag 10.12.) | nein |
| D-1 11:00 | d-1, d-2, d-7 | ICON-D2 06 UTC | Folgetag DE-LU, FR, NL, AT | ja | nein |
| D-1 12:00 | d-1, d-2, d-7 | ICON-D2 06 UTC (kein 09 UTC, sauberer EXAA-Schritt) | Folgetag | ja | ja (10:15-Auktion) |

- Stand 09.12. (Teja): Tausch 10 ↔ 11 umgesetzt (Phase 2, `schedule.PHASE2 = True`): D-1_10 = 09 + MaxBex, D-1_11 = 09 +
  MaxBex + Day-Ahead-Last; altes D-1_10 (09 + Last) als Referenz D-1_10L. 10 Uhr live: Vorbereitung 09:05 (`--prepare`),
  Abschluss 09:53 (`--finalize`, nur MaxBex), 09:58 nur R0 auf 09. Rückfälle, Zeitplan und globale Sperre:
  `docs/notion/umsetzung_d1.md` Abschnitt 7, Zeiten zentral in `pipeline/operational/schedule.py`.

- EXAA-Lag bei D-2 (entschieden 03.12., Teja): die EXAA-Auktion am Tag D-2 um 10:15 betrifft den Liefertag D-1 und liegt
  zum Cut-off D-2 12:00 vor (laut Teja liefert ENTSO-E rechtzeitig; nicht gemessen). Merkmal: EXAA-Preis D-1 je MTU + Tagesmittel.
  Für Hypothese A unverändert: EXAA des Liefertags D selbst kommt erst bei D-1 12:00.
  Bei D-3 kein EXAA-Lag (Teja 03.12.: D-3 arbeitet nur mit Wetter, plus Preis-Lags und Kalender).
- Verfügbarkeitsregel: ein Datensatz zählt, wenn er mindestens 10 min vor dem Cut-off (gelockert von 20 min am 02.12.) vollständig vorliegt,
  identisch in Training und live. Gilt nur für Daten, nicht für den Upload: eingereicht wird bis zum Cut-off selbst,
  ohne Puffer (Teja 04.12.). Ausnahme MaxBex bei 10:00 (Entscheidung 02.12.): JAO veröffentlicht täglich
  ca. 09:51; live ab 09:51 abfragen, bis 09:57 mit MaxBex, sonst Rückfall auf das Modell ohne MaxBex.
- Fehlt ein Wetterlauf: nächstälteren Lauf nehmen, nie ein anderes Modell als im Training. Jeder Rückfall wird protokolliert.
- Nulltest: Cut-offs mit identischem Informationsstand müssen identische Quantile liefern.
- Die Arena ordnet den Cut-off-Track über den Einreichzeitpunkt zu (laut Kommentar in `pipeline/operational/energy_arena.py`).

Merkmale D-3/D-2 aus IFS (entschieden 02.12.): Wind 100 m (c5 + Offshore), Strahlung (c5), Temperatur (bevölkerungsgewichtet),
IFS-ENS-Streuung als 3 Aggregate (Wind Land c1, Wind Offshore leistungsgewichtet, Strahlung relativ = Std/Mittel).
Strahlung über Klarheitsindex auf 15 min. Rückfall live: gleicher IFS-Lauf von anderer Quelle (Google -> AWS -> ECMWF),
sonst Modell ohne Wetter. Merkmale als Parquet-Cache in data/features/ (nicht im Git, aus Code + data/training/ reproduzierbar). Gestrichen: Schnee (16) und Böen (16d); Begründung in `docs/notion/umsetzung_d3_d2.md` (Abschnitt 4).
Analyse: `scripts/analysis/explore_ifs_d3_d2.py` -> `reports/ifs_d3_d2/`. Achtung: Preisniveau Nov 2026 = 2,3 x Nov 2025.

## Trainingsdaten (`data/training/`, Übersicht und Lücken in `data/training/README.md`)

| Quelle | Variablen | Zeitraum | Skript (`scripts/data/`) |
|---|---|---|---|
| ENTSO-E Preise SDAC (= EPEX DE-LU), EXAA | 1, 5 | 20.09.2025–02.12.2026 | `fetch_entsoe_prices.py` (lokal, Key) |
| ENTSO-E Lastprognosen DE-LU/FR/NL/AT, Wochenlast | 2–4 | 01.10.2025–02.12.2026 (Wochenlast fehlt 23.–29.03.2026) | `fetch_entsoe_load.py` (lokal, Key) |
| JAO Core: MaxBex, min/max Nettoposition (stündlich) | 6 | 01.10.2025–29.11.2026 | `fetch_jao_maxbex.py` |
| Open-Meteo ICON-D2 Wind 120 m, 29 Punkte | 7 | 02.04.–30.11.2026, 8 leere Läufe | `fetch_openmeteo_icond2.py` (lokal, Tageslimit) |
| LSDF ICON-D2 / -EPS (Wind 10 m, Strahlung, Temperatur, Böen, Streuung; Schnee gestrichen 05.12.) | 8, 9, 11–13 | ab 19.06.2026 vollständig | `extract_lsdf_icon_d2.py` (KIT-VM, Regionsmittel je Lauf), Gewichte `icon_d2_regions.py` |
| ECMWF IFS 0,25° (Google-Spiegel), Regionsmittel IFS-ENS | 14–16d | 01.10.2025–30.11.2026 | `fetch_ifs_google.py`, `fetch_ifs_ens_google.py` |
| Kalender, Feiertage | 17 | – | Paket `holidays` |
| THE Gastagesindex (final + Logger vorläufig) | 18 | 01.10.2025–02.12.2026 | `fetch_the_gas.py` (`--log-preliminary`) |

- Regionen: Eisers K-Means-Cluster c1/c5/c25 plus Offshore N1, N2, N3, O (`scripts/data/regions.py`).
- 15-Minuten-Day-Ahead-Preise erst seit 01.10.2025; Trainingsfenster daher ab 01.10.2025 (D-1 wegen Wetterdaten kürzer).
- SDAC 21.11.2026 fehlt bei ENTSO-E und ist aus energy-charts.info ergänzt (Spalte `source`).

## Modelle

- LEAR/SQRA (vorhanden): LEAR je 15-Minuten-Slot ein LASSO-Modell (`LassoLarsCV`, 5-fach CV), robuste Skalierung
  (Median/MAD) + asinh, tägliche Neuschätzung, rollierendes Fenster bis 364 Tage (`MAX_LEAR_TRAIN_DAYS`).
  SQRA: Quantilregression des realisierten Preises auf die LEAR-Prognose, standardmäßig gepoolt über alle Slots,
  60 Tage (`SQRA_TRAIN_DAYS`). Folge: Intervallbreite hängt nur vom Niveau der Punktprognose ab.
- NN (zu bauen, geplant unter `pipeline/nn/`): Quantil-MLP, PyTorch, CPU.
  - Entscheidung 02.12.: MLP bleibt; LSTM nur als Rückfall. Austauschbare Modellschnittstelle (`fit`, `predict_quantiles`),
    Merkmale je Tag x Slot mit Zeitindex. Wechsel auf LSTM nur, wenn das MLP auf den Validierungswochen (nie Testtage)
    schlechter als der naive Benchmark ist oder nicht stabil trainiert; spätestens 12.12.
  - 2 versteckte Schichten (ReLU), Ausgabe 5 Quantile, Pinball-Loss gemittelt über die Quantile.
  - Quantile = Arena-Vorgabe der Quantil-Challenge (ID 8): 0.025, 0.25, 0.5, 0.75, 0.975 (aus der Arena-API, Log 27.11.).
    Nicht 0.1/0.9 aus Eisers Paper.
  - Ein separat trainiertes Modell pro Cut-off (kein gemeinsames Netz über Cut-offs, sonst wird A unsauber).
  - Ein gemeinsames Netz über alle 96 Slots je Cut-off (ein Beispiel = eine Viertelstunde, Slot-Kodierung z. B. sin/cos).
  - 5 Seeds, Mittel berichten. Quantile zeilenweise sortieren (Monotonie).
  - Training: Adam, Mini-Batches, Early Stopping auf den letzten Wochen des Trainingsfensters, Weight Decay.
  - Feste Architektur, kein Hyperparameter-Search; nur kleines, vorab festgelegtes Tuning auf Validierungsdaten, nie auf Testtagen.
  - Entscheidungsregel Validierung (entschieden 03.12.): Standard ist die einfachere/billigere Variante (kompakt, MLP,
    wöchentlich); Wechsel nur, wenn die Alternative im mittleren Pinball-Verlust pro Tag mindestens 2 % besser ist.
    Ausnahme: MLP schlechter als naiver Benchmark -> LSTM ohne Toleranz. 2 % ist gesetzt, nicht hergeleitet.
  - Ausgabe im selben Format wie SQRA, damit Auswertung und Einreichung (`energy_arena.py`) unverändert funktionieren.
  - Entschieden 03.12. (vorab festgelegt, kein Vergleich auf der Validierung): kompakte Merkmale (34, `pipeline/nn/features.py`),
    tägliches Neutraining (Fit ca. 2 s je Seed), 5 Seeds -> Prognose = quantilweiser Mittelwert, Streuung über Seeds berichten.
    Naive Quantil-Benchmark: später. Gebaut: `pipeline/nn/` (model, backtest), Ergebnisse `results/nn_backtest/`.
    Einheitlich (03.12.): `final/` (Quantil) und `point/final/` (Punkt) enthalten nur den Test 01.09.–30.11. (n = 91);
    Prognosen auf den Tuningtagen 05.06.–31.08. (inkl. August) stammen aus `tune/` bzw. `point/tune/`.
  - Priorität (Teja, 03.12.): maximale Performance beider Modelle, primär NN; Fairness-Regel nur Orientierung.
    Unverändert: kein Datenleck, kein Tuning auf Testtagen (01.09.–30.11.).
  - Tuning D-3 (03.12., greedy, vorab gelistete Varianten, Tage 05.06.–31.08.2026, n = 88,
    `scripts/analysis/nn_tuning.py` -> `reports/nn_tuning/D-3.json`): Pinball 7,392 -> 6,943 (−6,1 %).
    Endkonfiguration `{"target":"level","holdout":"last","weight_decay":0.001,"conformal":true}`
    (Ziel relativ zum Tagesniveau des letzten veröffentlichten Tages, 128-64, CQR auf den letzten 28 Tagen).
  - Punkt-NN D-3 (03.12., gleiche Tage, Kriterium RMSE pro Tag, `scripts/analysis/nn_point_tuning.py`
    -> `reports/nn_tuning/D-3_point.json`): RMSE 30,71 -> 29,34 (−4,5 %), Bias +7,8 -> +3,4 €/MWh.
    Konfiguration `{"target":"level","weight_decay":0.001,"loss":"mse","bias_shift":true,"dropout":0.1}`.
    Punkt-NN allein, ohne Mittelung mit dem Quantil-Median (Teja 03.12.: nur 0,15 % besser, unter der 2-%-Regel).
    Live (`live_cutoff.py --model nn`): Punkt-Payload (Challenge 2) aus dem Punkt-NN, Quantil-Payload aus dem Quantil-NN;
    beide unabhängig, ein Ausfall des Quantil-NN trifft die Punktprognose nicht.
  - Niveau-Tuning D-3 (03.12., vorab gelistet, Tuningtage, Mac, `scripts/analysis/nn_level_tuning.py`
    -> `reports/nn_tuning/D-3_level.json`, Abb. `level_D-3.png`): V1 7-Tage-Niveau, V2 Verhältnis zum 7-Tage-Niveau,
    V3 Trend-Lags (d-4..d-6, d-14). Keine Variante >= 2 % besser (Punkt: −1,3 / −6,4 / −3,3 %; Quantil: +0,2 / −2,5 / −0,2 %)
    -> Endkonfigurationen unverändert. Optionen bleiben im Code (`Config(level=, target="ratio", trend=)`), Standard aus.
  - Explorativ auf den (gesehenen) Testtagen, 04.12., Regeln vorab (`scripts/analysis/nn_level_test_explore.py`):
    Quantil-NN V3 Pinball 13,48 -> 12,24 (−9,2 %, p = 0,0009), Punkt-NN keine Variante besser.
    Entscheidung Teja 04.12.: Quantil-NN live mit `trend=True` (`live_config` in `reports/nn_tuning/D-3.json`,
    `pipeline/nn/live.py` liest `live_config` vor `final_config`); Punkt-NN unverändert. Bewertung nur im Live-Test.
- Benchmarks: Naive (d-1, ggf. d-7 an Montagen/Feiertagen), EXAA-Naive (vorhanden: `build_exaa_naive_forecast`).
- Ensemble: quantilweiser Mittelwert NN + LEAR/SQRA, nur als Tabellenzeile und für die Challenge.
- Gestrichen: Foundation Models, Conformal Prediction, LightGBM, Hyperparameter-Suche.

## Fairness-Regeln (gelten für jeden Vergleich)

- Vergleich NN vs. LEAR (gelockert 02.12.): Pflicht ist nur gleicher Input je Cut-off (gleiche Quellen und
  Informationsstand; Darstellung darf sich unterscheiden). Trainingsfenster und Vorverarbeitung dürfen sich unterscheiden.
  Ausgewertet wird trotzdem auf denselben Testtagen (gepaarter GW-Test).
- Kein Datenleck: nur Daten, die zum Cut-off öffentlich waren; Skalierung nur auf dem jeweiligen Trainingsfenster.
- Eisers Original-LEAR läuft zusätzlich unverändert als Referenz.
- Trainings- und Kalibrierfenster enden bei D-lead (letzter veröffentlichter SDAC-Tag), nicht bei D-1
  (Leck gefunden und behoben 03.12., `tests/test_cutoff_backtest_leakage.py`).
- SQRA bleibt wie bei Eiser (entschieden 03.12.), Unterdeckung auf der Validierung wird als Befund berichtet.
- LEAR-Begrenzung (entschieden 03.12.): jede LEAR-Prognose auf Min/Max der realisierten Preise ihres Trainingsfensters
  begrenzt (`cutoff_backtest.clip_forecast`, auch live). Grund: sinh-Rücktransformation extrapolierter asinh-Werte
  lieferte bis 5e15 €/MWh, SQRA brach an 60 Testtagen ab. Betroffen D-3: 59 (LEAR 56) + 32 (LEAR 112) + 0 (LEAR 364)
  von je 17 376 Prognosen; Rohwerte in `lear_d<w>_raw.csv`. Abweichung von Eiser, als Befund berichten.
- LEAR-Merkmale (entschieden 03.12. abends): Temperatur (t2m) und IFS-ENS-Streuung aus LEAR entfernt (LASSO-Auswahl
  0–4 % bzw. 6–25 % der Modelle), Heizgradtage bleiben. Wind stündlich (Mittel der 4 Viertelstunden) wie bei Eiser,
  Strahlung bleibt viertelstündlich (`scripts/analysis/lear_feature_redundancy.py`). 991 statt 1 738 Spalten. NN unverändert.
  Neulauf LEAR D-3 v2 (+ Gas) erledigt 04.12. (`results/cutoff_backtest/D-3/v2`); v1 bleibt im Hauptordner.
  Alte Testauswertung in `reports/test_d3_v1/`.
- LEAR-Schätzer (entschieden 03.12.): `LassoLarsCV` für alle Fenster. Eiser nutzt für 364 Tage `LassoCV`
  (`experiment_manifest.py`, `runner.py`); das dauerte > 25 min je Prognosetag (1 Kern) statt ca. 7,5 min. Gleiches
  LASSO-Ziel, nur anderer CV-Pfad. Abweichung mit Laufzeitbegründung berichten. An LEAR sonst nichts ändern, optimiert wird das NN.

## Gas (Variable 18, Nachtlauf 04.12., Details `docs/notion/umsetzung_d3_d2.md` Abschnitt 8)

- Gastag = Run-Tag − 1 (Variante ii; endet 06:00, 6 h vor Cut-off). Vorläufig vs. final noch nicht prüfbar
  (API liefert nur den laufenden Gastag); Logger sammelt, später ggf. Umstellung auf (i).
- NN: `Config(gas="level"|"level+chg")`; LEAR: `LEAR_GAS = True` (`cutoff_backtest.py`, Tagesspalte).
- Regel (vorab, `scripts/analysis/nn_gas_tuning.py` -> `reports/nn_tuning/D-3_gas.json`): live zulässig bei
  (Tuning >= +2 % und Test >= −2 %) oder (Test >= +2 % und Tuning >= −2 %).
  Quantil-NN G1 gas: Tuning +0,4 %, Test +9,1 % (11,17 vs 12,29; t p = 0,012, GW p = 0,081) -> live mit trend + gas.
  Punkt-NN G1: Tuning +3,2 %, Test −2,7 % -> nicht zulässig, unverändert.
- LEAR v2 + Gas (991 + 1 Spalten, `results/cutoff_backtest/D-3/v2`, `reports/test_d3_v2`): SQRA-Median RMSE/Tag
  43,60 -> 42,65, SQRA Pinball 11,44 -> 11,07; Gas in 10–46 % der LASSO-Modelle. Reduktion und Gas nicht getrennt.

- P1 Punkt-Ensemble (04.12., Regel vorab, `scripts/analysis/point_ensemble_d3.py` -> `reports/test_d3_v2/point_ensemble.json`):
  Mittel aus Punkt-NN und SQRA-Median (v2): RMSE/Tag Tuning 27,57 vs bestes Einzelmodell 29,07 (+5,2 %, n = 28),
  Test 41,61 vs 42,65 (+2,4 %, n = 91; GW p = 0,27) -> übernommen: Einreichung mit `live_cutoff --model ensemble`.
- Runde 2 (Mac, `nn_gas_tuning.py 9 --round 2` -> `reports/nn_tuning/D-3_gas2.json`), keine Variante übernommen:
  Punkt P2 gas="rel": Tuning +1,5 %, Test +1,8 % (unter 2 %). Quantil (Start trend+gas) QB bias_shift: Tuning +0,5 %,
  Test −6,6 % (GW p = 0,003); QB ohne Gas: +0,8 % / −11,9 %. Optionen bleiben im Code, Standard aus.

## Testergebnis D-3 (01.09.–30.11.2026, n = 91, einmalig ausgewertet 03.12., `scripts/analysis/test_d3.py` -> `reports/test_d3/`)

- Punkt (RMSE pro Tag): SQRA-Median 43,60; Punkt-NN 48,31; naiv d-7 82,17. NN vs. SQRA GW zweiseitig p = 0,245 (n. s.);
  beide besser als naiv (Holm p < 1e-5).
- Quantile (Pinball pro Tag): Ensemble 11,25; SQRA 11,44; Quantil-NN 13,46 (NN vs. SQRA zweiseitig p = 0,038).
  Überdeckung 50/95 %: SQRA 0,389/0,879, NN 0,480/0,921, Ensemble 0,480/0,929.
- Testtage sind jetzt gesehen: weitere Modellwahl nur noch auf Validierung; der Live-Test 10.12.–10.01. ist der neue unabhängige Test.

## Live-Betrieb D-3 (KIT-VM, Stand 04.12.)

- VM `iip-vcomp125` (Windows, Python 3.13, Repo `C:\Users\ukgmb\Documents\dayahead`), geteilt: höchstens 2 Kerne (`run_cutoff.ps1 -Jobs 2`).
  VM pullt `main` vor jedem Lauf und pusht nur `results/live` und `data/training` nach `main`. Claude pusht auf `main` nur nach Ansage an Teja.
- Zeitplan ab 09.12. (Teja) für alle Cut-offs: `pipeline/operational/schedule.py` (Nacht D-3 02:00, D-2 02:30, D-1-Kette
  03:00; D-1_07 06:00/06:15, 08 07:05/07:20, 09 08:15/08:30, 10 Vorbereitung 09:05, 09:53/09:58 (Abschluss / R0), 11 10:30/10:45, dann
  ab 11:00 erst die Hauptläufe D-3 11:00, D-2 11:10, D-1_12 11:20, dann die Wiederholungen D-1_12 11:30, D-2 11:40, D-3 11:50;
  Teja 11.12., weil der D-1_12-Hauptlauf um 11:00 nie EXAA hatte), registriert mit `register_tasks.ps1 [-Submit]` (Standard `-Cutoff all`).
  Globale Sperre für alle Läufe (ersetzt die Sperrdatei je Cut-off), Mail/Push nach jedem Lauf mit Rückfall-Grund.
- Zeitplan bis 08.12. (Teja 04.12., `scripts/live/register_tasks.ps1`): 02:00 Nachttraining (`--prefit`: LEAR 3 Fenster + Punkt-/Quantil-NN,
  Modelle in `data/models/`, nicht im Git), 11:30 Prognose + Einreichung, 11:45 Wiederholung. Prognose nutzt ein Modell nur bei
  unverändertem Fingerprint der Trainingszeilen, sonst Training am Cut-off (Flag). Identität geprüft (`tests/test_prefit.py`, max. Diff 0,0).
- VM-Uhr läuft in Pacific Time; `register_tasks.ps1` rechnet Berlin -> lokal um (nach Zeitumstellung in nur einer Zone neu
  registrieren). Stand 04.12. (Teja): D-3 train 17:00 PT (= 02:00 Berlin), main 02:30 PT (= 11:30), retry 02:45 PT (= 11:45).
  D-2 (geplant, `register_tasks.ps1 -Cutoff D-2 [-Submit]`): train 02:30, main 11:00, retry 11:15 Berlin (= 17:30, 02:00, 02:15 PT),
  damit D-2 und D-3 nie gleichzeitig laufen. 05.12.: D-3 mit Einreichung, D-2 erste Einreichung (Liefertag 07.12., Teja OK).
- Drei Arena-Accounts: Ensemble, SQRA, NN (`ACCOUNT_KEYS` in `live_cutoff.py`, Keys in der VM-`.env`). Kein Abgabepuffer (Teja 04.12.).
- Datenverfügbarkeit (gemessen, n = 60): IFS HRES 00 UTC ab ca. 08:35 Berlin, IFS-ENS ab ca. 09:00 (max. 09:10); Ausreißer 01.12. HRES erst 12:23.
- Behoben 04.12.: Preisabruf überschrieb die SDAC-Historie (jetzt Zusammenführen), Wetter-Cache je IFS-Lauf (`data/features/weather_lead<L>.parquet`,
  Merkmalsbau 90 s -> 2 s), Gesundheitscheck-Tests ohne Frischeprüfung, Sperrdatei gegen überlappende Läufe.
- 06.12.: IFS-ENS-Download auf der VM nativ abgestürzt (0xC0000409, eccodes in 12 Threads; 2 von 3 Läufen, seriell ok, 728 s).
  Fix: eccodes hinter einer Sperre (`fetch_ifs_google.ECCODES_LOCK`), HTTP parallel; `live_cutoff.fetch_weather` wiederholt
  einen abgestürzten Wetterabruf einmal mit 1 Thread und setzt ein Flag. Nachweis auf der VM mit Sperre steht aus.
- Maschinenabhängigkeit: LEAR Cloud vs. VM für 07.12. bis 12 €/MWh in einzelnen Slots (2 von 96 > 1 €/MWh), SQRA-Median max. 1,6 €/MWh;
  Ursache numerisch (kollineare Merkmale, LARS-Pfad). Live zählt nur die VM.

## D-2 (Bau ab 04.12., Entscheidungen Teja 04.12.)

- Unterschied zu D-3: IFS-Lauf von D-2, Lag d-2 und **EXAA-Preis des Liefertags D-1** (`exaa_lag1`, Auktion 10:15 an D-2).
  Code in `pipeline/features/exaa.py` (setzt auf `build_features` auf); `build.py` bewusst unverändert, weil seine
  Prüfsumme den Wetter-Cache schlüsselt (Änderung würde D-3 neu rechnen). D-3-Tabelle und D-3-NN-Merkmale bitgleich geprüft.
  Cache: `python -m pipeline.features.exaa --cutoff D-2`. Tests `tests/test_features_exaa.py`, `tests/test_prefit.py` (D-2).
- LEAR: `exaa_d1_mtu_*` (robust + asinh wie Preis-Lags), 1 184 Spalten. NN: `exaa_lag1` + Tagesmittel (39 Merkmale).
- NN-Konfiguration: D-3 übernommen, fest in `reports/nn_tuning/D-2.json` / `D-2_point.json` (keine eigene Abstimmung).
  Vorab festgelegt: Variante `Config(level="exaa")` nur bei >= 2 % besser auf den Tuningtagen.
- LEAR-Backtest D-2 nur für die SQRA-Kalibrierung (07.10.–03.12., `results/cutoff_backtest/D-2/v2`), kein LEAR-Test
  über 01.09.–30.11. -> Ablation mit/ohne EXAA nur für das NN (2 Vergleiche, GW + Holm).
- Rückfall live: EXAA(D-1) fehlt -> nur NN ohne EXAA, keine SQRA/Ensemble-Einreichung, Flag im Log.
  Neu (Teja 07.12.): fehlt EXAA im Hauptlauf 11:00, reicht er nichts ein; erst die Wiederholung (seit 09.12. 11:40, `schedule.py`)
  (`-Retry` -> `--final-attempt`) reicht alles mit EXAA oder den NN-Rückfall ein (`umsetzung_d3_d2.md` 10.3n). Ein späterer Lauf
  überschreibt nie ein eingereichtes Payload (`payload_*.unsent.json`), Marker speichern das Payload.
  09.12. (D-2): NN-Account ohne EXAA, Ensemble mit EXAA-NN -> in der Live-Auswertung kennzeichnen.
  Abrufzeit und Vollständigkeit von EXAA werden je Lauf protokolliert (ENTSO-E-Verfügbarkeit bisher ungemessen).
- Live ab ca. 10.12. auf der VM, direkt nach D-3 im selben Task (seit 09.12. globale Sperre für alle Läufe, Zeiten in `schedule.py`).
- NN-Varianten D-2 (04.12., Liste und Regel vorab committet `ed4dee5`, Läufe Mac, `scripts/analysis/nn_d2_variants.py`
  -> `reports/nn_tuning/D-2_variants.json`): V0 Basis, V1 ohne EXAA, V2 `level="exaa"`, V3 EXAA nur je MTU;
  Regel wie Gas (Tuning 05.06.–31.08., n = 88 / Herbst 01.09.–30.11., n = 91, gesehen).
  Punkt: keine Variante zulässig -> V0. Quantil: V2 Tuning −1,6 %, Herbst +4,0 % (GW p = 0,75), Überdeckung 50/95 % 0,472/0,935
  vs. 0,479/0,926 -> live `level="exaa"` (`live_config` in `D-2.json`); Rückfall ohne EXAA setzt `level="d"` (= V1).
  Ablation ohne EXAA (V1), Herbst: Punkt RMSE 41,67 -> 45,23 (GW p = 0,050, Holm 0,15), Quantil 9,33 -> 9,72 (p = 0,52).
  D-2 V0 vs. D-3 gleiche Konfiguration (beschreibend, 3 Informationen verschieden), Herbst: Punkt RMSE 41,67 vs 48,31
  (−13,7 %, GW p = 0,013), Quantil Pinball 9,33 vs 11,17 (−16,5 %, p = 0,005).
- November (beschreibend, `scripts/analysis/plot_november_quantiles.py` -> `reports/nn_tuning/d2_variants/november_*`):
  D-2 Quantil-NN V2 vs D-3 Quantil-NN, 95-%-Breite 155,8 vs 209,8 (−25,7 %), Überdeckung 50/95 % 0,509/0,907 vs 0,428/0,921.
- Runde 2 (Teja 04.12.: Tuning auf Herbst 01.09.–31.10., n = 61, Kontrolle November, n = 30; Live-Test einziger
  unabhängiger Test, Backtest-Zahlen ab jetzt In-Sample; `scripts/analysis/nn_d2_round2.py` -> `reports/nn_tuning/D-2_round2.json`).
  Diagnose vorab: 63 % des Punkt-MSE ist Tagesniveau-Fehler, korreliert mit der Wind-Änderung zum Ankertag D-1 (r = −0,38).
  Übernommen: `Config(dwind=True)` (Δ Wind Land/Offshore ggü. Vortag): Punkt P4 RMSE 41,84 -> 37,48 (+10,4 %, Holm p = 0,020),
  November +4,1 %; Quantil Q3 Pinball 8,71 -> 8,20 (+5,9 %), November +4,9 %. Ohne Effekt bzw. schlechter: ohne Bias-Shift,
  weniger Regularisierung, half_life 60, 10 Seeds, ohne CQR (Überdeckung 95 % 0,84–0,87). Live-Rückfall: Δ Wind fehlt -> ohne dwind.
- LEAR D-2 bekommt Δ Wind ebenfalls (Fairness, Teja 04.12.): `cutoff_backtest.LEAR_DWIND = {"D-2"}`, 2 Tagesspalten, 1 186 Spalten;
  Backtest `results/cutoff_backtest/D-2/v3` (Cloud), live liest D-2 v3 (`LEAR_BACKTEST_TAG`), D-2 v2 bleibt als Referenz.
- Fehleranalyse D-2 (05.12., `scripts/analysis/d2_error_anatomy.py` -> `reports/d2_error_anatomy/`, Herbst 07.10.–30.11., n = 55):
  Niveau 60–65 % des MSE, Amplitude 14–17 %, Form 18–26 % (Sommer, NN V0: 24/44/32 %). Mincer-Zarnowitz-Steigung Niveau ≈ 1
  (NN 0,98, LEAR 1,03) -> keine systematische Unterreaktion, Restfehler kaum aus vorhandenen Merkmalen erklärbar.
  NN dämpft Spitzen (Amplitude 0,78), LEAR übertreibt (1,19, Tagesform-MZ 0,80), Ensemble trifft die Form (0,99).
  Sommerläufe P4/Q3/LEAR: `scripts/analysis/run_d2_summer.sh` (Mac, offen).
- Gas im Punkt-NN D-2 (05.12., Liste/Regel vorab `f5407ef`, `scripts/analysis/nn_d2_gas_point.py` -> `reports/nn_tuning/D-2_point_gas.json`):
  G1 `gas="level"` Tuning +5,2 %, November +0,8 % (n. s., GW p = 1,0, t p = 0,25) -> live (`live_config` in `D-2_point.json`).
- Runde 4 D-2 (05.12., Liste/Regel vorab `771df67`, `scripts/analysis/nn_d2_round4.py` -> `reports/nn_tuning/D-2_round4.json`):
  4 Pakete gegen die Schwächen (`reports/d2_live_nn/`): Spitzengewicht, Abendwind/Tagesmaxima, Punkt-Nachkalibrierung
  (Amplitude, Niveau, Werktags-Anker), CQR je Stundenblock. Regel Tuning >= +2 %, November und Sommer >= −2 %, Quantil cov95 >= 0,90:
  keine Variante zulässig -> beide D-2-NNs unverändert; Optionen im Code, Standard aus (`umsetzung_d3_d2.md` 10.3l).
- Wochenlast-Logger (05.12., `scripts/data/log_week_load.py`, VM alle 30 min über `scripts/live/register_logger.ps1`):
  misst Erstveröffentlichung und Revisionen der Wochenlast (VO 543/2013 Art. 6.1.c: freitags, Revision bei wesentlicher Änderung).
  Erst nach >= 1 Woche Log entscheiden, ob die Wochenlast in die Modelle darf.

## D-1 (Bau ab 05.12., Branch `claude/d-1`)

- Teja 06.12.: D-1 07:00, 08:00, 09:00 mit ICON-D2 (+ EPS) aus dem LSDF und ENTSO-E-Wochenlast (Wochenlast-Logger
  läuft seit 05.12.; Revisionen/Erstveröffentlichung noch nicht ausgewertet). Schnee gestrichen (05.12.).
- LSDF (Inspektion 05.12., `scripts/data/inspect_lsdf.py`): Ordner `JJJJMMTT_HH` (ab 17.11.2026 auch `_new`), je Modell
  und Variable eine ZIP mit 49 `.grib2.bz2` (Vorlauf 0–48 h), Ikosaedergitter (uuid c6b12daa…, 542 040 Zellen, ICON-D2 = EPS).
  Ordnerzählung: 09 UTC 478 Tage (ab 27.07.2025), 06 UTC 388, 00/03 UTC 153 (ab ca. 19.06.2026); Lücken noch ungeprüft (`--coverage`).
- Extraktion auf der VM (Worktree `dayahead-d1`, `scripts/live/extract_lsdf.ps1` -> `scripts/data/extract_lsdf_icon_d2.py`):
  Regionsmittel je Lauf nach `data/training/lsdf_icon_d2/{det,eps}/`, Gewichte `data/training/regions/icon_d2_region_weights.csv.gz`
  (Offshore: Zellen im 5-km-Umkreis der Parks).
- Eiser live (Code gelesen 06.12.): SQRA aus LEAR d56 c1/c5/c25, ICON-D2 06 UTC live, Training auf 09-UTC-Historie (Laufmix);
  nur u/v 10 m + Strahlung direkt/diffus; ERA5 nur im Backtest (lange Fenster). DWD Open Data liegt jetzt unter
  `/weather/nwp/v1/m/<modell>/p/<VAR>/r/<lauf>/...`; der alte Pfad in `pipeline/operational/config.py` liefert 404.
- Extraktion gemessen (VM, 06.12.): det je Lauf 38 s (alt) / 28 s (neu), EPS 276 s / 168 s; Strahlung det viertelstündlich
  (Spalte `step_min`). det 03/06/09 UTC ab 04.10.2025 läuft (Nacht 06./07.12.), EPS später.
- Modellentscheidungen Teja 06.12. (Plan vorher erklärt):
  - E1 Laufmix wie Eiser: 07/08 Uhr trainieren auf der ICON-D2-06-UTC-Historie (ab 25.10.2025), live 03 UTC.
    Bewusste Abweichung von "identisch in Training und live" (Trainingsläufe 3 h frischer -> Modell vertraut dem Wetter
    eher zu stark); als Limitation berichten. Fehlt 06 UTC an einem Trainingstag: 03 UTC (ab 19.06.), sonst Tag ohne Wetter weglassen.
  - E2 07 Uhr ohne, 08 Uhr mit ENTSO-E-Wochenlast (zwei Modelle). Achtung: die Wochenlast liegt zu beiden Cut-offs vor,
    07 -> 08 ist damit eine Merkmals-Ablation, keine neue Information; Nulltest 07 = 08 entfällt.
  - E3 NN-Konfiguration = D-2 live ohne EXAA, fest (Quantil: level, holdout last, wd 1e-3, CQR, trend, gas, dwind;
    Punkt: level, mse, bias_shift, dropout 0.1, dwind, gas). Varianten nur vorab gelistet, 2-%-Regel.
  - E4 Wetter: Wind 10 m (c5 + Offshore; LSDF hat keine 100 m), Globalstrahlung = direkt + diffus (c5, 15 min),
    Temperatur pop_c1 (LEAR: Heizgradtage), keine Böen.
  - E5 zuerst ohne EPS-Streuung; Streuung später als vorab festgelegte Ablation.
  - E6 Wochenlast ohne Abwarten des Loggers (Revisionsrisiko ungeprüft, Logger läuft weiter).
  - E7 Slot-MLP. E8 Punkt-Einreichung (Ensemble ja/nein) erst nach dem Backtest.
- Umsetzung 06.12. (`pipeline/features/icon_d1.py`, Tests `tests/test_features_icon_d1.py`): Cut-offs `D-1_07`, `D-1_08`,
  `D-1_09` (lead 1, Lags 1/2/7) werden beim Import in `build.CUTOFFS` registriert (build.py unverändert, Wetter-Cache D-3/D-2 bleibt).
  Je Cut-off zwei Tabellen: `features_<cutoff>.parquet` (Training, 06 UTC) und `features_<cutoff>_live.parquet` (Lauf des Cut-offs);
  LEAR (`cutoff_backtest`) und NN (`nn.backtest`) trainieren auf der ersten und nehmen die Prognosetag-Zeile aus der zweiten.
  Strahlung: Viertelstundenmittel exakt aus DWDs "Mittel seit Laufstart"; Läufe nur mit Stundenwerten -> Klarheitsindex wie IFS
  (Test 10.11.: Tagesmittel gleich, max. 1,9 W/m2 Abweichung je Slot). LEAR D-1 mit dwind (wie NN), 1 090 Spalten (07) / 1 092 (08/09; Wochenlast als 2 Tagesspalten, 07.12.: als 96 identische
  Kopien je MTU brach LassoLarsCV ab, Rückfall `lear_model.fit_lasso` auf LassoCV nur bei diesem sklearn-Fehler).
  Cache: `python -m pipeline.features.icon_d1 --cutoff all` (ca. 15 s).
- Extraktion fertig 07.12.: det 03 UTC 170 Läufe (19.06.–05.12.2026), 06 UTC 403 (ab 25.10.2025, fehlt 21.01./18.06.), 09 UTC 425;
  Trainingstabelle 405 Liefertage (26.10.2025–06.12.2026). 242 KB je Lauf, ca. 240 MB auf `claude/d-1`.
- NN-Backtest D-1 (07.12., Cloud, `scripts/analysis/run_d1_backtests.sh nn`, Auswertung `scripts/analysis/eval_d1.py`
  -> `reports/d1_backtest/summary.json`, 01.09.–30.11., n = 91, beschreibend): Punkt RMSE/Tag 07: 33,32, 08: 32,79, 09: 32,82
  (D-2-NN live 36,78; naiv d-1 57,62). Quantil Pinball/Tag 07: 7,66, 08: 7,76, 09: 7,79 (D-2 8,47), Überdeckung 50/95 %
  0,48/0,94, Breite 95 % 141–143. Nachbarn: 07 -> 08 Punkt +1,6 % (GW p = 0,86), Quantil −1,4 % (p = 0,65);
  08 -> 09 Winter (n = 37) Punkt −0,2 %, Quantil −0,7 % (p = 1,0). Nulltest erfüllt: 08 und 09 an Sommertagen bitgleich.
  Konfiguration von D-2 übernommen, die auf denselben Herbsttagen ausgewählt wurde -> In-Sample-Charakter, Live-Test zählt.
- Live D-1 (07.12., Branch `claude/d-1`, noch nicht auf `main`): `scripts/data/fetch_icon_d2_dwd.py` holt ICON-D2 03/06 UTC
  von DWD Open Data (v1-Pfad, ca. 50 s je Lauf) im LSDF-Format (`extract_lsdf_icon_d2.write_run`, Manifest `folder=dwd-opendata`);
  `live_cutoff --cutoff D-1_07|08|09`: Abruf SDAC, Gas, DWD (Lauf R und R-1), Wochenlast (08/09); Trainings- und Live-Tabelle,
  Zielzeile aus der Live-Tabelle (LEAR `X_live`, NN `f_live`), Rückfall Live-Lauf 06 -> 03 UTC mit Flag, Frist 07/08/09 Uhr,
  NN-Konfigurationen `reports/nn_tuning/D-1_0x[_point].json` (E3). Replay 29.11. -> 30.11. gleich dem Backtest (max. Diff 0,0).
  Ohne LEAR-Backtest (`meta.json`) nur NN. VM-Zeiten seit 09.12.: siehe Live-Betrieb oben (`schedule.py`).
  DWD-Verfügbarkeit (n = 1, Winter): 03 UTC 05:06, 06 UTC 08:05.
- Optimierung D-1_12 (Branch `claude/optimization`, 15.–17.12., `docs/notion/umsetzung_d1.md` 5.9–5.13): Quantil-NN V4
  (`level="exaa_fresh"`, EXAA-Alter, Vortags-Spread), Punkt-NN P6 (V4 + `level="exaa_smooth"`, ohne Bias-Shift),
  Ensemble-Punkt B6 = (Quantil-Median + LEAR Ø3 + EXAA)/3, bei EXAA-Alter ≥ 2 ohne EXAA. Backtest Herbst RMSE/Tag:
  B6 16,78 vs. heutige Struktur 17,70; Probelauf bitgleich mit Backtest. Live erst nach Merge auf `main` (Teja OK).
- Rückfälle D-1 (Teja 09.12., `umsetzung_d1.md` 7.2, `tests/test_live_fallbacks.py`): R0 = fehlt die eigene neue
  Information, reicht die Wiederholung die Payloads des nächsten Vorgängers ein (D-2 → 07 → … → 12), der Hauptlauf
  wartet; R2 = MaxBex (11/12) und Day-Ahead-Last (12) vom Vortag; Wetter 06 → 03 → 00 UTC; Nachtmodell statt Neufit,
  wenn die Zeit bis zur Wiederholung bzw. Frist nicht reicht. Phase 3: Wochenlast fehlt → Cut-off ohne Wochenlast (R1).

## Auswertung

- Aufteilung (entschieden 02.12.): Training ab 04.10.2025 rollierend (nur Daten bis Cut-off, max. 364 Tage);
  Validierung fest 04.–31.08.2026 (28 Tage, nur für vorab festgelegte Ja/Nein-Entscheidungen); Backtest-Test
  01.09.–30.11.2026 (91 Tage); LEAR-Vorlauf ab 03.07.2026 für SQRA-Kalibrierung; Live-Test 10.12.26–10.01.27 separat.
  Testtage vor der Auswertung nicht ansehen. NN-Neutraining täglich vs. wöchentlich: nach Laufzeitmessung entscheiden.

- Einheit der Analyse sind Tage, nicht die 96 Viertelstunden.
- Pinball-Loss immer zusammen mit Intervallbreite und Überdeckung (50 %- und 95 %-Intervall). Schmaler ist nicht besser.
- Giacomini-White-Test auf Tagesverlusten, Holm-Korrektur für die vorab festgelegten Vergleiche.
- Vorhandene Werkzeuge: `evaluation/` (MAE, Kupiec, GW-Test, Pinball), `run_full_evaluation.py`.

## Monitor und Benachrichtigung (Branch `claude/notifyapp`, Details `docs/notion/umsetzung_d1.md` 7.5, offene Punkte 9.13)

- Web-App (GitHub Pages, `webapp/index.html`, Daten `webapp/build_data.py` -> `data.js`, nur Standardbibliothek):
  baut bei jedem VM-Push auf `main` (`.github/workflows/pages.yml`, Build und Deploy getrennt); App lädt neuen Stand
  selbst (`version.json`), Kopfzeile zeigt Alter und „veraltet“. Tabs: Übersicht, Läufe, Logs, Prognosen (Zeitraum,
  Cut-offs, Modelle, Benchmarks, Zoom, Kennzahlen), Auswertung (Informationsgewinn, Hypothese A/B).
- Ampel einheitlich für Mail, Push und App (`pipeline/operational/run_status.py`): grün = normal (Training Prio 2,
  Abgabe 3), gelb = Warnung, Auftrag erfüllt (Prio 4), rot = fehlgeschlagen oder Frist verpasst (Prio 5).
  Teja 11.12.: Neufit ohne Nachtmodell gelb, sonst Neufit grün; R0 bei D-1_10 Phase 1 grün; letzte Wiederholung mit
  nur 2/6 rot; kein Fristwächter. R0-Läufe pushen nicht (Teja 11.12.). Nie `notify.py` ohne `--dry-run` testen.
- Live-Auswertung `scripts/analysis/live_eval.py` -> `reports/live_eval/summary.json`, dieselbe Rechnung in der App;
  bis Ende Live-Test nur beschreibend (Stand 22.12.: n = 16 Liefertage).

## Energy Arena

- API `https://api.energy-arena.org`, Header `X-API-Key`. Challenges: ID 2 Punkt (bewertet mit RMSE), ID 8 Quantile.
- Payload je Challenge: Werte je physischer Viertelstunde des Liefertags (92/96/100), Quantile aufsteigend, gerundet
  auf die Arena-Nachkommastellen. Code: `pipeline/operational/energy_arena.py` (wiederverwenden).

## Repo-Überblick

- `run_pipeline.py` -> `pipeline/operational/runner.py` (täglicher Ablauf, CLI: `--exaa-only`, `--exaa-enriched`,
  `--fundamental`, `--target-date`, `--no-submit`, `--check-setup`, `--dry-run`, `--force-*`).
- `pipeline/operational/config.py` (Umgebungsvariablen, Defaults), `energy_arena.py` (Arena-Challenges, Payloads).
- `pipeline/lear/lear_model.py` (Datenabruf ENTSO-E, Merkmale, LEAR), `pipeline/sqra/sqra_model.py` (SQRA).
- `scripts/data/` (Download der Trainingsdaten), `data/training/` (gesicherte Rohdaten mit Manifesten).
- `pipeline/dwd_*.py`, `prepare_dwd_data.py`, `dwd_icon_downloader.py` (ICON-D2 live, nur ca. 24 h bei DWD).
- `run_full_experiment.py`, `experiment_config.py` (Eisers Backtest), `run_full_evaluation.py` (Bewertung).
- `tests/`.

## Nächste Schritte

0. Stand 02.12. abends: Merkmalsbildung fertig (`pipeline/features/build.py`, Tests `tests/test_features_ifs.py`).
   Cache erzeugen: `python -m pipeline.features.build --cutoff D-3` (bzw. D-2), ca. 90 s je Cut-off.
   Nächster Schritt: LEAR/SQRA-Backtest D-3 auf dem Merkmals-Cache (Aufteilung siehe Auswertung).
1. D-3: Merkmalsbildung aus `data/training/` mit Cut-off als Parameter, LEAR/SQRA-Backtest, Live-Ablauf
   (IFS 00 UTC von D-3 holen, Prognose, Einreichung vor 12:00), Probelauf mit `--no-submit`; erste Einreichung 07.12.
2. D-2 (gleiche Quellen, anderer IFS-Lauf), dann D-1-Cut-offs.
3. LSDF-Skript (Variablen 8–13) für die KIT-VM; volle JAO-Monitoring-Historie zur Absicherung von MaxBex bei 10:00.
4. NN-Modul `pipeline/nn/` nach Klärung der zwei offenen Punkte.
