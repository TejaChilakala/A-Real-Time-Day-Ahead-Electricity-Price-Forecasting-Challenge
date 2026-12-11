---
name: live-lauf-pruefen
description: Prüft Live-Läufe der KIT-VM (D-3, D-2, D-1_07 bis D-1_12, Nachttraining) nach festem Schema - eingereicht ja/nein, Rückfälle R0/R1/R2, Flags, Datenankunft, Plausibilität - und fasst das Ergebnis als Ampel zusammen. Immer nutzen, wenn Teja VM-Ausgabe, ein Transcript, eine Fehlermail oder Push-Nachricht schickt, fragt "ist heute alles durchgelaufen?", "warum ist D-2 gelb/rot?", "was ist bei 10 Uhr passiert?", oder wenn neue Commits "VM live ..." auf main liegen und der Stand eines Lauftags geklärt werden soll.
---

# Live-Lauf prüfen

Die VM läuft im Live-Test 10.12.2026–10.01.2027 täglich bis zu 8 Cut-offs plus Nachttraining. Jeder Lauftag ist
ein Datenpunkt des einzigen unabhängigen Tests. Ziel dieser Prüfung: in wenigen Minuten wissen, ob für jeden
Account und jede Challenge rechtzeitig das richtige Payload eingereicht wurde, und wenn nicht, warum. Außerdem
werden die Rückfälle festgehalten, die die Live-Auswertung später braucht ("wie eingereicht").

## Grundregeln

- Nichts einreichen und nichts neu starten. Echte Einreichungen nur nach ausdrücklichem OK von Teja; zum Testen
  immer `--no-submit`. Die Prüfung liest nur.
- `.env` nie lesen. API-Antworten in den Logs nicht weiter auswerten als bis zur `submission_id`.
- Die Ampel nicht selbst erfinden: `pipeline/operational/run_status.py` (`classify`, `flag_level`) ist die
  Definition, die auch Mail, Push und Monitor (`webapp/build_data.py`) nutzen. Deren Regeln (Teja 10.12.) gelten.

## Quellen

Die VM pusht `results/live` und `data/training` nach `main` (Commits "VM live <cutoff> <datum>_<HHMM> ..."). Zuerst
holen, nicht raten: `git fetch origin main` und mit `git show origin/main:<pfad>` oder einem temporären Worktree lesen.
Kann der Stand nicht geholt werden, mit dem arbeiten, was Teja eingefügt hat, und das sagen.

- `results/live/<cutoff>/<liefertag>/run_log.json`: `steps` (je Schritt `t_s` und Details) und `flags`. Hauptquelle.
- `.../prefit_log.json`: Nachttraining (welche Modelle, Fingerprint).
- `.../submitted_<model>_<kind>.json`: Marker = wirklich eingereicht. `payload_*.json` allein heißt nur "gebaut".
  `payload_*.unsent.json`: eigenes Payload, das wegen einer früheren Einreichung oder R0 nicht geschickt wurde.
  `submitting_*.lock` ohne Marker: Einreichung begonnen, Ausgang unklar → genauer ansehen.
- `results/live/vm_logs/<cutoff>_<datum>_<HHMM>[_prefit].log`: PowerShell-Transcript mit Exit-Code, git pull/push,
  Gesundheitscheck, Tracebacks.
- `results/live/submissions/<account>/<challenge>/latest.json`.
- Zeitplan, Fristen und Rückfallkette: `pipeline/operational/schedule.py` (`DAY`, `DEADLINE`, `chain`, `PHASE2`,
  `RETRY_R0`). Nicht aus dem Gedächtnis, die Zeiten haben sich mehrfach geändert.

## Prüfschema je Lauf

1. **Identität**: Cut-off, Lauftag, Liefertag (`start`-Schritt), Art (Nacht/Vorbereitung/Hauptlauf/Wiederholung/R0),
   Code-Commit aus der Commit-Message.
2. **Ergebnis**: Exit-Code; Anzahl Marker gegen erwartet (6 = Ensemble, SQRA, NN je Punkt und Quantil; 2, wenn nur
   das NN laufen kann). `submitted_at` aus der Antwort gegen die Frist des Cut-offs (Einreichung bis zum Cut-off selbst,
   kein Puffer). Danach `classify(...)` mit diesen Werten aufrufen und die Ampel übernehmen.
3. **Rückfälle und Flags**, jedes Flag einzeln mit Bedeutung:
   - `R0: ...` eigene neue Information fehlt → Payloads des Vorgängers (Kette D-2 → 07 → … → 12). Geplant (grün)
     nur bei Cut-offs aus `schedule.FALLBACK_ONLY`, sonst gelb.
   - `R2: ...` MaxBex (11/12) bzw. Day-Ahead-Last (12) vom Vortag aufgefüllt.
   - R1 (Phase 3): Wochenlast fehlt → Modell ohne Wochenlast.
   - Wetter: `ICON-D2 run ... missing: fallback to the older run ...` (06 → 03 → 00 UTC), IFS-Quelle gewechselt,
     Single-Thread-Wiederholung des Wetterabrufs (eccodes).
   - D-2: `EXAA missing at the main run` → Hauptlauf reicht absichtlich nichts ein (dann "wartet", nicht rot);
     NN ohne EXAA in der Wiederholung → in der Live-Auswertung kennzeichnen.
   - Nachtmodell: `prefit training rows changed; fit now` ist Routine (Info); `no prefit model` und
     "night model used (no time to refit)" sind gelb.
   - `ensemble uses this run's NN; the submitted NN is from an earlier run` → Accounts haben verschiedene NN-Stände.
4. **Datenankunft**: Zeitstempel aus den Schritten (z. B. `fetch EXAA` → `fetched_at`, `complete`; DWD-Lauf; IFS-Lauf;
   MaxBex). Liegt eine neue Messung zu einer bisher ungemessenen oder knappen Verfügbarkeit vor (EXAA bei ENTSO-E,
   MaxBex ~09:51, DWD 06 UTC ~08:05), notieren: das ist Material für die Doku.
5. **Plausibilität** (nur Hinweise, keine Ampel): `q_mean`/`mean` von SQRA, NN, NN-Punkt untereinander; `width95`;
   `seed_sd_mean`; `best_epochs` (alle sehr klein → Early Stopping greift sofort); `sklearn_convergence_warnings`;
   Payload-Länge = Viertelstunden des Liefertags (92/96/100); Quantile je Zeile aufsteigend. Abweichungen mit Zahl
   nennen, z. B. "NN-Quantilmittel 143 vs. SQRA 168 €/MWh (−15 %)". Nicht als Fehler bewerten, ohne realisierte Preise.

## Ausgabe (Deutsch)

```
## Live-Prüfung <Lauftag> (Liefertag <D>)

| Cut-off | Lauf | Ampel | eingereicht | Frist eingehalten | Rückfall / Flags |
|---|---|---|---|---|---|
| D-1_12 | 11:00 Haupt | grün | 6/6 | ja (11:06) | – |
| D-2 | 11:10 Haupt | gelb | 0/6 | – | EXAA fehlt, wartet auf 11:40 |

**Auffällig:** <nur was handeln oder dokumentieren erfordert, mit Zahl und Pfad>
**Für die Live-Auswertung:** <Rückfälle je Account/Challenge, die "wie eingereicht" kennzeichnen>
**Neue Messungen:** <Ankunftszeiten mit n, oder "keine">
**Vorschlag:** <nächster Schritt, falls nötig>
```

Bei einem Fehler (rot, Exit-Code ≠ 0): Ursache im Transcript suchen (Traceback, Schritt, Uhrzeit), die betroffene
Code-Stelle als `datei:zeile` nennen und einen Fix *vorschlagen*. Umgesetzt wird erst nach Tejas OK, mit Test
(`tests/test_live_fallbacks.py` als Vorbild) und auf dem Arbeitsbranch; auf `main` nur nach Ansage, weil die VM
`main` vor jedem Lauf pullt. Ungeklärtes als ungeklärt kennzeichnen.

## Nachgelagert

- Neue Messungen, Fehler mit Ursache und geänderte Rückfälle gehören in die Doku (Skill `doku-eintrag`):
  `umsetzung_d1.md` Abschnitt 7 bzw. `umsetzung_d3_d2.md` Abschnitt 9/10.
- Eine Bewertung gegen realisierte Preise (RMSE/Pinball pro Tag je Account) gehört in ein Skript im Repo, nicht in
  eine Ad-hoc-Rechnung. Gibt es noch keins, anbieten, eins zu schreiben (offener Punkt 11 in `umsetzung_d1.md`).
