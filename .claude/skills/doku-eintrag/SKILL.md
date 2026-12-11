---
name: doku-eintrag
description: Arbeitet Entscheidungen, Ergebnisse, Messungen und Umsetzungen thematisch in die Projektdoku unter docs/notion/ ein (umsetzung_d3_d2.md, umsetzung_d1.md, notizen.md, datenquellen.md, input_variablen_je_cutoff.md), mit belegten Zahlen und im selben Commit wie der Code. Immer nutzen, wenn eine Analyse, ein Backtest, eine Variantenprüfung oder eine Live-Messung fertig ist, wenn Teja etwas entscheidet ("machen wir so", "nehmen wir"), wenn Code für Merkmale, Modelle oder den Live-Ablauf geändert wird, oder wenn Teja "trag das ein", "dokumentier das" oder "für die Arbeit festhalten" sagt. Auch nutzen, wenn Widersprüche zwischen CLAUDE.md und docs/notion/ auffallen.
---

# Doku-Eintrag in docs/notion/

Seit 08.12.2026 ist `docs/notion/` die einzige Dokumentation (Notion wird nicht mehr gepflegt; der Ordnername ist
historisch). Teja schreibt daraus die Seminararbeit (Abgabe 20.01.2027) und muss jede Zahl verteidigen können.
Deshalb gelten drei Dinge: thematisch statt chronologisch, jede Zahl mit Quelle im Repo, und die Doku landet im
selben Commit wie der Code, den sie beschreibt.

## 1. Richtige Datei und Stelle finden

| Inhalt | Datei |
|---|---|
| D-3, D-2: Merkmale, LEAR/SQRA, NN, Tests, Live-Betrieb D-3/D-2 | `umsetzung_d3_d2.md` |
| D-1_07 bis D-1_12: Daten, Merkmale, Backtest, Hypothesen A/B, Live-Betrieb, Rückfälle | `umsetzung_d1.md` |
| Quellen, Pakete, Taktung, Vorlauf, gemessene Verfügbarkeit | `datenquellen.md` |
| Welche Information zu welchem Cut-off | `input_variablen_je_cutoff.md` |
| Regionen und Gewichte | `regionen.md` |
| Kurze, Cut-off-übergreifende Entscheidung, die (noch) keinen Platz hat | `notizen.md` |
| Paper | `papers/` (nur Zusammenfassungen, keine Originale) |

Erst die Datei lesen (mindestens die Überschriften mit `grep -n "^#"` und den passenden Abschnitt), dann einordnen.
Ein neues Ergebnis gehört zu dem Thema, das es betrifft, nicht ans Ende. Gibt es kein passendes Thema, einen neuen
Unterabschnitt dort anlegen, wo er inhaltlich hingehört. Wird eine Datei unübersichtlich, umstrukturieren, aber
vorher Teja sagen, was sich verschiebt.

## 2. Was jedes Mal mit angepasst wird

Ein Ergebnis verändert meist mehrere Stellen. Diese durchgehen:

- **Stand** (Tabelle in Abschnitt 1): Status des Bausteins, Code-/Ergebnispfad.
- **Befunde/Ergebnisse**: der eigentliche Eintrag (Format unten).
- **Entscheidungen**: Zeile mit Inhalt, Datum und wer ("06.12., Teja"), Begründung mit Zahl, Status. Ersetzte
  Entscheidungen nicht löschen, sondern "ersetzt am … (Abschnitt …)".
- **Limitationen**: neue Einschränkung (In-Sample, kleine n, Abweichung von Eiser, Maschinenabhängigkeit …).
- **Offene Punkte**: erledigte abhaken/entfernen, neue aufnehmen.
- **Abweichungen zu anderen Dokumenten**: Widerspricht der neue Stand CLAUDE.md oder einer anderen Datei, dort
  eintragen oder gleich bereinigen.
- **Referenzen**: neues Skript, neue JSON, neue Abbildung.
- **CLAUDE.md**: nur eine Kurzzeile, wenn die Code-Arbeit sie braucht (Konfiguration, Regel, Pfad). Die
  ausführliche Fassung steht in `docs/notion/`.

## 3. Format eines Ergebniseintrags

```
### <Nr.> <Thema> (<vorab registriert DD.MM. | beschreibend>, <übernommen | nicht übernommen>)

<Ein Satz: welche Frage, warum (Problem mit Beleg).>
Liste und Regel: <Commit-Hash der Präregistrierung, Skript>. Mengen: <Name Zeitraum (n = …), gesehen/ungesehen>.

| Modell | Variante | Kennzahl Basis | Kennzahl Variante | Gewinn | GW p (Holm) | Überdeckung 50/95 % | Regel erfüllt |
|---|---|---|---|---|---|---|---|

Folge: <Entscheidung, wer, wann; was im Code bleibt (Standard aus)>.
Vorbehalt: <In-Sample-Charakter, n, Annahmen>.
Quelle: `scripts/analysis/<skript>.py` → `reports/<ordner>/<datei>.json`; Abbildung `reports/<…>.png`.
```

Für eine Messung (z. B. Datenankunft): Größe, Wert(e), n, Zeitraum, Messmethode, Quelle (Log-Pfad oder Skript).

## 4. Regeln für Zahlen und Sprache

- Zahlen nur aus Dateien im Repo, die ein Skript erzeugt hat; Pfad angeben. Eine Zahl, die nur in einer Notiz oder
  Commit-Message steht, heißt "ungeprüft". Keine Zahl schätzen oder runden, um sie passend zu machen.
- Konventionen der Dateien übernehmen (Kopf von `umsetzung_d1.md`): deutsche Dezimalkommas, 2 Nachkommastellen bei
  Verlusten, Gewinn = 1 − neu/alt (> 0 besser), Bias = wahr − Prognose, GW zweiseitig auf Tagesverlusten, p < 0,0001
  statt 0,0.
- Immer n nennen. Pinball nie ohne Überdeckung 50/95 % und Breite 95 %.
- Backtest-Zahlen seit 03.12. als In-Sample kennzeichnen; unabhängig ist nur der Live-Test 10.12.2026–10.01.2027.
- Keine vagen Wörter ("eher", "deutlich", "wahrscheinlich hilfreich") ohne Zahl. Statt "deutlich besser":
  "−13,7 % RMSE pro Tag, GW p = 0,013, n = 91".
- Abbildungen als PNG/SVG unter `reports/`, Kennzahlen als JSON daneben, in der Doku per Pfad verlinken.
- Alte Dateien aus dem Notion-Export enthalten HTML (`<b>`, `<callout>`, `<table>`); in bestehenden Abschnitten den
  Stil beibehalten, neue Abschnitte dürfen reines Markdown sein.

## 5. Commit

- Doku im selben Commit wie der Code oder das Ergebnis, das sie beschreibt. Bei einer Variantenprüfung: erster Commit
  Präregistrierung (Skript-Docstring), zweiter Commit Ergebnis + Doku.
- Commit-Message englisch, beschreibt den Inhalt: `D-1 docs: DWD 06 UTC arrival times (n = 5)`.
- Vor dem Commit Tejas OK für die Formulierung von Entscheidungen einholen, wenn die Entscheidung in diesem Gespräch
  nicht wörtlich gefallen ist. Was Teja nicht gesagt hat, nicht als Tejas Entscheidung eintragen.
