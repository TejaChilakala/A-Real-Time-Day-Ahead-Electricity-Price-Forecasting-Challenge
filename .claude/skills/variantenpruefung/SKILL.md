---
name: variantenpruefung
description: Vorab festgelegte (präregistrierte) Prüfung von Modellvarianten im Day-Ahead-Projekt, von der Variantenliste über GW-Test und Holm bis zur Ja/Nein-Entscheidung nach der 2-%-Regel. Immer nutzen, wenn eine Änderung an NN oder LEAR (neues Merkmal, Config-Option, Kalibrierung, Ensemble, Ablation) gegen die laufende Konfiguration geprüft werden soll, wenn Teja "probier mal ...", "lohnt sich X?", "Runde N", "Variante", "Ablation" oder "soll das live?" sagt, oder wenn ein Skript unter scripts/analysis/ Varianten vergleicht. Auch nutzen, bevor eine Option in live_config übernommen wird.
---

# Vorab festgelegte Variantenprüfung

Diese Prüfung lief im Projekt schon oft (Gas, D-2-Varianten, Runden 2 und 4, Niveau, Windvarianten 120 m).
Ihr Wert für die Seminararbeit hängt an einem Punkt: Liste und Regel standen fest, **bevor** ein Ergebnis zu
sehen war. Danach wird die Regel nur noch angewendet, nicht nachträglich ausgelegt. Sonst ist jede übernommene
Variante ein Ergebnis von Forking Paths, und der Live-Test ist nicht mehr der einzige saubere Test.

Vorbilder zum Abschauen: `scripts/analysis/nn_d2_round4.py` (Pakete, Kombination, Holm),
`scripts/analysis/nn_d2_variants.py` (Hilfsfunktionen `_daily`, `_gw`, `_holm`, `_read`),
`reports/d1_backtest/wind120_preregistration.md` (Präregistrierung als eigene Datei).

## Ablauf

### 1. Plan erklären, auf Tejas OK warten

Teja schreibt keinen Code, muss aber alles erklären können. Vor jeder Zeile Code kurz und konkret auf Deutsch:

- **Problem**, das die Variante lösen soll, mit Beleg (Kennzahl, Skript, n). Beispiel: "63 % des Punkt-MSE sind
  Tagesniveau-Fehler (`d2_error_anatomy.py`, n = 55)". Ohne belegtes Problem ist eine Variante nur Suchen.
- **Varianten**: je Variante genau *eine* Änderung gegenüber der eingefrorenen Basis (sonst lässt sich der Effekt
  nicht zuordnen). Kürzel wie `P1`, `Q2`, Pakete bei mehreren Ideen zum selben Problem.
- **Basis**: die aktuelle `live_config` bzw. `final_config` aus `reports/nn_tuning/<cutoff>[_point].json`, mit Pfad.
- **Tagesmengen** mit n und Status *gesehen/ungesehen* (siehe unten).
- **Regel** und **Kombinationsregel** (siehe unten).
- **Fairness**: Ändert die Variante den *Informationsstand* (neue Quelle, neues Merkmal aus neuer Information),
  muss LEAR dieselbe Information bekommen (Präzedenzfall Δ Wind: `cutoff_backtest.LEAR_DWIND`). Nur eine andere
  Darstellung vorhandener Information darf NN-spezifisch bleiben. Im Zweifel Teja fragen.
- **Rechenort und Laufzeit**: Cloud, Mac oder VM. Die VM ist geteilt (max. 2 Kerne) und für den Live-Betrieb da;
  lange Läufe dort nur nach Absprache. Was nur lokal geht, wird als Skript geliefert, Teja führt es aus.

Designentscheidungen (Hypothesen, Modelltypen, Fairness-Regeln) werden dabei nie stillschweigend geändert.

### 2. Tagesmengen festlegen

Stand Dezember 2026 sind alle Backtest-Tage gesehen: Sommer 05.06.–31.08., Herbst 01.09.–30.11. (beide schon für
Entscheidungen genutzt), Dezember ab 01.12. teilweise. Jede Zahl daraus hat In-Sample-Charakter und wird so
benannt. Bisher bewährte Aufteilung: Tuning = Herbst 01.09.–31.10. (n = 61), Kontrolle = November (n = 30),
zusätzlich Sommer (n = 88) als Robustheitsprüfung.

Die Live-Tage ab 10.12.2026 sind der **einzige unabhängige Test**. Sie werden nicht zur Modellwahl genutzt. Will Teja
das trotzdem, ist das eine ausdrückliche Entscheidung, die in der Doku als Ausnahme steht (wie 7.9c in
`umsetzung_d3_d2.md`).

### 3. Regel (Standard, Abweichungen nur mit Teja vorab)

- Kriterium: Punkt **RMSE pro Tag**, Quantil **Pinball pro Tag** (gemittelt über die 5 Arena-Quantile), jeweils
  Mittel über Tage. Einheit der Analyse sind Tage.
- Gewinn = 1 − Verlust(Variante) / Verlust(Basis); > 0 heißt besser.
- Zulässig, wenn Tuning-Gewinn ≥ +2 % **und** Kontrolle ≥ −2 % (und Sommer ≥ −2 %, falls mitgeprüft).
  Quantil zusätzlich: Überdeckung 95 % ≥ 0,90 in allen Mengen. Die 2 % sind gesetzt, nicht hergeleitet; so berichten.
- Bei Gleichstand gewinnt die einfachere Variante (die Basis).
- Kombination: je Paket höchstens eine Variante (die zulässige mit dem größeren Tuning-Gewinn). Haben ≥ 2 Pakete eine,
  läuft "combo"; sie wird genommen, wenn sie zulässig ist und ihr Tuning-Gewinn ≥ dem der besten Einzelvariante.
- Tests: Giacomini-White zweiseitig auf Tagesverlusten (Punkt: Tages-MSE = RMSE², Quantil: Tages-Pinball) gegen die
  Basis, Holm über die Varianten je Modell und Menge. Die Entscheidung folgt der 2-%-Regel, die p-Werte werden
  berichtet. Ein nicht signifikanter, aber zulässiger Gewinn wird als solcher benannt.
- Immer mitberichten: Überdeckung 50/95 %, Breite 95 % (Quantil); Bias (Punkt). Schmaler ist nicht besser.

### 4. Präregistrierung committen, bevor ein Lauf startet

Liste, Basis, Mengen, Regel und Kombinationsregel kommen in den Docstring des neuen Skripts
`scripts/analysis/<name>.py` (oder eine `*_preregistration.md` unter `reports/`). Dann committen, *bevor* ein
Ergebnis existiert, und den Commit-Hash in der Doku zitieren. Das ist der Nachweis für die Arbeit.

Das Skript bekommt die Unterbefehle `run` (Backtests, `--jobs`, `--only point|quantile`) und `evaluate`. Hilfsfunktionen
aus `nn_d2_variants.py` importieren statt neu schreiben, damit GW und Holm überall gleich gerechnet werden. Neue Optionen
kommen als Felder in `pipeline.nn.model.Config` (bzw. als Flag in `cutoff_backtest.py`), **Standard aus**, damit
bestehende Läufe und Tests bitgleich bleiben. Die Basis läuft auf demselben Merkmals-Cache neu wie die Varianten
(Round 4: der neu gebaute Cache verschob die Basis um bis zu 2,2 €/MWh).

Tests: `python -m pytest tests` darf nicht brechen. Für eine neue Option ein kurzer Test, dass "aus" bitgleich zur
alten Ausgabe ist.

### 5. Auswerten und entscheiden

`evaluate` schreibt `reports/nn_tuning/<cutoff>_<name>.json` mit den Schlüsseln `rules` (Docstring wörtlich),
`base_config`, `variants` und je Modell den Kennzahlen pro Menge (Verlust, Gewinn, n, GW p, Holm p, Überdeckung,
Breite, `eligible`). Abbildungen als PNG/SVG daneben, Kennzahlen als JSON.

Ergebnis an Teja als Tabelle: Variante | Gewinn Tuning | Gewinn Kontrolle | (Sommer) | Überdeckung 95 % | GW/Holm p | Regel erfüllt.
Dann die Entscheidung so, wie die Regel sie vorgibt. Ein knappes Verfehlen (z. B. +1,8 %) bleibt ein Nein; auf Wunsch
nennen, was eine neue, wieder vorab festgelegte Runde wäre.

### 6. Übernahme und Doku

- Live-Übernahme nur mit Tejas OK: Option in `live_config` der passenden JSON unter `reports/nn_tuning/` eintragen
  (`pipeline/nn/live.py` liest `live_config` vor `final_config`). Rückfall definieren, falls das neue Merkmal live
  fehlen kann (wie "Δ Wind fehlt → ohne dwind"), und in `live_cutoff.py` mit Flag protokollieren.
- Auf `main` pushen nur nach Ansage an Teja: die VM pullt `main` vor jedem Lauf.
- Doku im selben Commit (Skill `doku-eintrag`): Abschnitt in `umsetzung_d3_d2.md` bzw. `umsetzung_d1.md` mit
  Präregistrierungs-Commit, Regel, Ergebnistabelle, Entscheidung, Vorbehalt In-Sample; nicht übernommene Optionen
  "bleiben im Code, Standard aus". CLAUDE.md nur kurz ergänzen, wenn die Code-Arbeit es braucht.
- Commit-Messages englisch, z. B. `D-2 round 5: pre-register variants and rule` und danach
  `D-2 round 5: results, no variant eligible`.

## Typische Fehler

- Eine Variante mit zwei Änderungen. Das sind zwei Varianten.
- Regel oder Mengen nach dem ersten Blick auf Zahlen anpassen. Lieber eine neue Runde präregistrieren.
- Gewinn auf dem gepoolten Viertelstunden-RMSE statt auf dem Mittel der Tages-RMSE berechnen.
- Live-Tage zur Auswahl nutzen, ohne es als Ausnahme festzuhalten.
- Zahlen aus einem Lauf nennen, der nicht im Repo reproduzierbar ist.
