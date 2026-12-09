# Umsetzung D-3/D-2: Übersicht

> Snapshot of the Notion page https://app.notion.com/p/42a79174e0aa81d1b4a3f6d13ae8a0d0 (last edited 2026-12-07T11:10:24.854Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags such as <b>, <code>, <table> kept). Images uploaded to Notion are not included; their originals are under reports/.

Thematische Übersicht über alles, was für die Cut-offs D-3 und D-2 entschieden und umgesetzt ist. Wird bei jeder Entscheidung und Umsetzung aktualisiert. Quelle aller Zahlen: <code>reports/ifs_d3_d2/stats.json</code>, erzeugt von <code>scripts/analysis/explore_ifs_d3_d2.py</code> (Branch <code>data_processing</code>). Abbildungen als PNG unter <code>reports/ifs_d3_d2/</code>.

## 1. Stand

| Baustein | Status | Code |
| --- | --- | --- |
| Explorative Analyse IFS vs. Preis | fertig | <code>scripts/analysis/explore_ifs_d3_d2.py</code> |
| Merkmalsauswahl Wetter D-3/D-2 | entschieden | siehe Abschnitt 3 |
| Merkmalsbildung (15-min-Raster, Cut-off als Parameter) | fertig (Abschnitt 6.3) | <code>pipeline/features/</code>, Commit <code>2dab6d1</code> |
| LEAR/SQRA-Backtest D-3 | fertig (05.06.–30.11.2026, Mac, 3:09 h), Abschnitt 7.2 | <code>pipeline/lear/cutoff_backtest.py</code>, <code>results/cutoff_backtest/D-3/</code> |
| LEAR/SQRA-Backtest D-2 | läuft 04.12. (nur SQRA-Kalibriertage 07.10.–03.12.), Abschnitt 10 | <code>results/cutoff_backtest/D-2/v2/</code> |
| Prüfskript Veröffentlichung Wochenlast | fertig, Lauf bei Teja | <code>scripts/data/check_week_load_publication.py</code> |
| Quantil-MLP und Punkt-MLP D-3 | gebaut, getunt (05.06.–31.08.), Test 01.09.–30.11. ausgewertet (Abschnitte 7.4–7.7) | <code>pipeline/nn/</code>, <code>results/nn_backtest/D-3/</code> |
| Live-Ablauf D-3 (LEAR/SQRA) | gebaut, Replay 27.11. ok, Arena-Test offen | <code>pipeline/operational/live_cutoff.py</code> |
| Live-Ablauf und Einreichung | offen | <code>run_pipeline.py</code>, <code>energy_arena.py</code> |

```mermaid
flowchart LR
  A["IFS 00 UTC (oper, 0,25°)"] --> C["Regionsmittel c5 + Offshore"]
  B["IFS-ENS 50 Mitglieder"] --> C
  C --> D["Interpolation auf 15 min"]
  E["ENTSO-E Preise, Wochenlast"] --> F["Merkmalsmatrix je Tag x Slot"]
  D --> F
  G["Kalender, Feiertage"] --> F
  F --> H["LEAR + SQRA"]
  F --> I["Quantil-MLP"]
  H --> J["Auswertung: Pinball, Überdeckung, GW-Test"]
  I --> J
  H --> K["Energy Arena"]
  I --> K
```

## 2. Datengrundlage und Prognosehorizont

- IFS 00 UTC, 0,25°-Gitter, 425 Läufe (01.10.2025–29.11.2026), Schritte 45–96 h im 3-h-Takt.
- Zieltag in Berliner Zeit. Winter (MEZ = UTC+1): D-3 nutzt die Schritte 71–95 h, D-2 die Schritte 47–71 h. Sommer (MESZ = UTC+2): jeweils 1 h früher (70–94 h bzw. 46–70 h).
- IFS-ENS: 50 Mitglieder, Schritte 48–96 h im 6-h-Takt, bereits als Regionsmittel gespeichert.
- Preise: SDAC DE-LU, 15-min-Auflösung ab 01.10.2025. Für die Analyse auf Stundenmittel aggregiert.

<image source="notion-file-block://42a79174-e0aa-8126-88c1-e0547a7c3f7e/9878ac0c-671c-4607-bd84-db798c4e4bdc?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=fig1_lead_windows.svg">
Abb. 1: Welche IFS-Schritte den Zieltag abdecken. Gestrichelt: Definitionswechsel der Böen (Abschnitt 4.2).
</image>

## 3. Merkmalssatz Wetter D-3/D-2 (entschieden 02.12.2026)

| Merkmal | Quelle | Räumliche Aggregation | Zeitliche Aufbereitung | Begründung |
| --- | --- | --- | --- | --- |
| Wind 100 m | IFS <code>u100</code>, <code>v100</code> | 5 Land-Cluster c5 (flächengewichtet), Offshore N1, N2, N3, O (leistungsgewichtet) | Betrag sqrt(u²+v²), linear auf 15 min | stärkster Treiber des Preisniveaus (Abschnitt 5.1) |
| Globalstrahlung | IFS <code>ssrd</code> (seit Laufstart akkumuliert, J/m²) | 5 Land-Cluster c5 | Differenz je 3 h / 10 800 s = mittlere Leistung W/m²; Interpolation über Klarheitsindex (geplant, Abschnitt 6) | treibt das Tagesprofil (Abschnitt 5.2) |
| Temperatur 2 m | IFS <code>t2m</code> | bevölkerungsgewichtet Deutschland (Zensus 2022) | linear auf 15 min; für LEAR zusätzlich Heizgrad max(15 °C − T, 0) | nichtlinearer Effekt (Abschnitt 5.3) |
| ENS-Streuung | IFS-ENS | wie oben | Standardabweichung über 50 Mitglieder | Unsicherheit des Wetters soll die Intervallbreite steuern; SQRA kann das strukturell nicht |
| Kalender | <code>holidays</code> | – | Slot als sin/cos, Wochentag, Feiertag | Tages- und Wochenmuster |

Gestrichen: Schnee (16) und Böen (16d), Begründung in Abschnitt 4.

## 4. Gestrichene Variablen

### 4.1 Schnee (Variable 16), gestrichen am 02.12.2026

<b>Was gemessen wird:</b> IFS <code>sd</code> ist die Schneehöhe als Wasseräquivalent (SWE, m). 10 mm SWE entsprechen je nach Dichte (100–300 kg/m³) etwa 3–10 cm Schnee. Daten liegen erst ab 21.11.2025 vor (374 Zieltage für D-3).

| Kennzahl (deutsche Gitterzellen, D-3-Zieltag) | Wert |
| --- | --- |
| Tage mit ≥ 10 % der Zellen > 1 mm SWE | 79 von 374 |
| Tage mit ≥ 10 % der Zellen > 10 mm SWE | 44 von 374 |
| Maximum Deutschlandmittel | 18,2 mm (11.01.2026, ca. 90 % Bedeckung) |
| Maximum je Cluster c5 | Südost (c5\_03) 33,0 mm; Südwest (c5\_04) 17,8 mm; Nord (c5\_00) 17,8 mm |
| Maximum im gesamten Ausschnitt | 10 000 mm = IFS-Obergrenze in Gletscherzellen der Alpen |

<b>Preiswirkung (Test):</b> Mittagspreise (12 und 15 UTC) im Winter (Nov–Mär, n = 320), OLS auf Wind (linear + quadratisch), Strahlung, Temperatur. Erwartung: Schnee auf PV-Modulen senkt die Einspeisung, Residuen an Schneetagen positiv. Beobachtet: Residuen an Schneetagen negativ, Korrelation Residuum–Schneeanteil −0,18. Plausible Ursache: Konfundierung mit dem Preisniveau (Nov 2025 mit Schnee: Monatsmittel 101,9 €/MWh; Nov 2026 fast ohne Schnee: 237,2 €/MWh, siehe 5.5). Mit einer Wintersaison sind Schnee- und Periodeneffekt nicht identifizierbar.

<b>Entscheidung:</b> streichen. Gründe: (1) kein nachweisbarer Effekt in der vorhandenen Stichprobe; (2) nur eine Wintersaison Variation, hohes Überanpassungsrisiko; (3) <code>sd</code> misst Bodenschnee, nicht Schnee auf Modulen. Limitation für die Arbeit.

### 4.2 Böen (Variable 16d), gestrichen am 02.12.2026

| Test | Ergebnis |
| --- | --- |
| Pearson-Korrelation Böe vs. Wind 100 m (Deutschland) | 0,829 |
| Verhältnis Böe/Wind 100 m nach Tageszeit (Schritte 72–90) | 00 UTC 0,98; 06 UTC 1,11; 09 UTC 1,50; 12 UTC 1,62; 15 UTC 1,46; 18 UTC 1,11 |
| Definitionsbruch: 21 UTC als 1-h-Max (Schritt 69) vs. 3-h-Max (Schritt 93) | 0,988 vs. 1,107 (+12 %) |
| R² ohne Strahlung: Wind + T vs. + Böe | 0,407 → 0,420 |
| R² mit Strahlung: Wind + T + Strahlung vs. + Böe | 0,5055 → 0,5061 |
| Out-of-Sample-MAE mit Strahlung (Train bis 28.07.2026, Test danach) | 67,91 → 67,89 €/MWh |

Modell: OLS auf 3-stündlichen IFS-Schritten, Preis \~ Wind (9 Regionen, linear + quadratisch) + Temperatur \[+ Strahlung 5 Cluster\] + Stunden-Dummies.

<b>Interpretation:</b> Das Verhältnis Böe/Wind folgt dem Tagesgang der Grenzschicht-Durchmischung (tagsüber konvektiv, nachts stabil). Dieser Tagesgang wird von der Strahlung bereits abgebildet; der Zusatzbeitrag der Böen sinkt dann auf 0,06 Prozentpunkte R² und 0,02 €/MWh MAE.

<b>Entscheidung:</b> streichen. Kein Informationsgewinn, dafür ein Definitionsbruch innerhalb des D-3-Zieltags (die letzten Stunden liegen hinter Schritt 90 h).

## 5. Empirische Befunde (Zusammenhang Wetterprognose – Preis)

Deskriptiv, in-sample, Spearman-Rangkorrelation. Tagesebene: 425 Tage je Cut-off.

| Variable | D-3: Tagesmittelpreis | D-3: Tagesspanne (max − min) | D-2: Tagesmittelpreis |
| --- | --- | --- | --- |
| Wind Land (c5-Mittel) | −0,451 | −0,374 | −0,467 |
| Wind Offshore | −0,416 | −0,373 | −0,438 |
| Strahlung (Deutschland) | −0,073 | +0,635 | −0,066 |
| Temperatur | +0,016 | +0,585 | +0,018 |

### 5.1 Wind bestimmt das Niveau

<image source="notion-file-block://42a79174-e0aa-81ee-a560-e1b443b49612/3a3c0ec7-0966-40aa-83ed-4a8cade114c8?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=fig2_price_by_wind.svg">
Abb. 2: Stündlicher Preis nach Dezil eines Windleistungs-Proxys (Leistungskurve: Einschalt 3 m/s, Nenn 12 m/s; 75 % Land, 25 % Offshore). Balken = Mittel, Linie = Interquartilsabstand.
</image>

Mittelpreis vom windärmsten zum windreichsten Dezil: 149,6 → 57,5 €/MWh. Der Abfall ist im obersten Dezil am stärksten (93,0 → 57,5), also nichtlinear.

### 5.2 Sonne bestimmt das Tagesprofil

<image source="notion-file-block://42a79174-e0aa-815f-9410-ee33835ff21d/135e9192-0167-43f8-8766-0eb560cd7f0e?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=fig3_price_profile.svg">
Abb. 3: Mittleres Preisprofil nach Saison (Berliner Zeit).
</image>

- Sommer (Mai–Aug): 13 Uhr 22,0 €/MWh, 20 Uhr 198,0 €/MWh.
- Anteil negativer Stunden (Kalendermonate, Okt–Nov über beide Jahre gepoolt): April 17,1 %, Mai 10,3 %, Juli 10,6 %, Nov/Dez 0 %.
- Strahlung korreliert kaum mit dem Tagesmittel (−0,07), aber stark mit der Tagesspanne (+0,64): PV verschiebt Preise innerhalb des Tages, weniger das Niveau.

### 5.3 Temperatur wirkt nichtlinear

| Tagesmitteltemperatur (°C) | n | Mittelpreis (€/MWh) |
| --- | --- | --- |
| −15 bis 0 | 44 | 128,1 |
| 0 bis 5 | 68 | 132,9 |
| 5 bis 10 | 114 | 112,8 |
| 10 bis 15 | 77 | 110,5 |
| 15 bis 20 | 70 | 117,5 |
| 20 bis 35 | 52 | 120,3 |

U-förmig: Minimum bei 10–15 °C. Lineare Korrelation daher ≈ 0. Konsequenz: Heizgrad-Merkmal für LEAR; das MLP kann die Form selbst lernen.

### 5.4 Was ändert sich von D-3 zu D-2?

Mittlere absolute Revision derselben Zielstunde, geteilt durch die Standardabweichung der D-2-Prognose:

| Variable | Revision / Std |
| --- | --- |
| Wind Offshore | 0,283 |
| Wind Land | 0,205 |
| Temperatur | 0,051 |
| Strahlung (stündlich) | 0,035 |
| Strahlung (Tagesmittel) | 0,079 |

Folgerung für den Vergleich D-3 vs. D-2: Der Informationsgewinn durch das Wetter kommt fast ausschließlich vom Wind. Einschränkung: Die stündlichen Werte für Strahlung und Temperatur enthalten Tages- und Jahresgang, das drückt den Quotienten.

### 5.5 Niveauverschiebung der Preise (wichtig für das Training)

| Monat | 2025-10 | 2025-11 | 2025-12 | 2026-01 | 2026-04 | 2026-08 | 2026-09 | 2026-10 | 2026-11 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mittelpreis SDAC (€/MWh) | 84,4 | 101,9 | 93,5 | 110,1 | 78,5 | 126,9 | 144,8 | 169,3 | 237,2 |

Das Preisniveau hat sich von Nov 2025 auf Nov 2026 mehr als verdoppelt (× 2,33). Folgen: (1) Zusammenhänge in €/MWh sind über das Fenster nicht stabil; Skalierung (Median/MAD, asinh) und rollierendes Fenster sind notwendig. (2) Vergleiche über Jahreszeiten sind mit dem Niveau konfundiert. (3) Ursache (Gas, CO₂, Kraftwerksverfügbarkeit) nicht untersucht.

## 6. Methodische Festlegungen

- <b>Zeitbezug:</b> Zieltag immer in Europe/Berlin, Zeitstempel als Periodenbeginn in UTC.
- <b>Strahlung:</b> <code>ssrd</code> ist akkumuliert; Leistung = Differenz zweier Schritte / 10 800 s, gilt als Mittel über die vorangehenden 3 h. Geplante Interpolation: Klarheitsindex k = Strahlung / extraterrestrische Strahlung interpolieren, dann mit der 15-min-Extraterrestrik multiplizieren. Grund: Lineare Interpolation der 3-h-Mittel verschmiert Sonnenauf- und -untergang, also die Zeitpunkte der steilsten Preisrampen.
- <b>Regionen:</b> nur deutsche Gitterzellen (Alpen-Gletscherzellen verfälschen sonst Mittelwerte).
- <b>Kein Datenleck:</b> nur der IFS-Lauf 00 UTC des Cut-off-Tages; Skalierung nur auf dem Trainingsfenster.
- <b>Verfügbarkeit IFS (geprüft):</b> letzter Schritt laut Manifest im Median 7,58 h nach Laufstart (07:35 UTC), Maximum 8,58 h (n = 425). Cut-off 12:00 Berlin minus 10 min = 09:50 UTC (Sommer) bzw. 10:50 UTC (Winter): Puffer ≥ 1,3 h.
- <b>Regeln gelockert (02.12.2026):</b> Verfügbarkeitspuffer 10 statt 20 min vor dem Cut-off. Vergleich NN vs. LEAR: Pflicht ist nur gleicher Input je Cut-off (gleiche Quellen, gleicher Informationsstand); Trainingsfenster und Vorverarbeitung dürfen sich unterscheiden. Bewertet wird weiterhin auf denselben Testtagen (gepaarter GW-Test). Kein Datenleck bleibt Pflicht.
- <b>Preis-Lags an Umstelltagen (entschieden 02.12.):</b> Zuordnung nach Uhrzeit; fehlende Uhrzeit am Lag-Tag (Frühjahr) = lineare Interpolation (Repo-Konvention aus <code>build_daily_mtu_matrix</code>, Abweichung vom ursprünglichen Vorschlag „vorherige Viertelstunde“), doppelte Stunde (Herbst) = Mittel. Betrifft 2 von ca. 425 Tagen.
- <b>Wochenlast (entschieden 02.12.):</b> nur verwenden, wenn die Veröffentlichung vor dem Cut-off belegt ist. Bis dahin aus dem Backtest ausgeschlossen (Schalter <code>--week-load</code>). Rückwirkend nicht prüfbar: die API liefert nur die letzte Fassung, <code>createdDateTime</code> ist der Abfragezeitpunkt (archivierte Datei 2026-10: 01.12.2026 13:07 UTC). Kritisch ist nur D-3 für Montage (Cut-off Freitag 12:00, Wochenprognose erscheint freitags; Frist laut VO 543/2013 Art. 6.1(c) noch ungeprüft); alle anderen Liefertage nutzen eine mindestens 1 Woche alte Prognose. Live-Messung: <code>scripts/data/check_week_load_publication.py</code> (Teja, Freitag 04.12.). 23.–29.03.2026 (7 Tage, fehlen bei ENTSO-E) fallen aus dem Training.
- <b>Wind-Aggregation:</b> Betrag sqrt(u²+v²) je Gitterzelle, danach gewichtetes Mittel (Mittelung der Vektoren würde gegenläufige Richtungen auslöschen).

### 6.1 IFS-ENS-Streuung: Aggregate statt Regionen (Analyse 02.12.2026)

Skript <code>scripts/analysis/explore_ens_spread.py</code>, Ergebnisse <code>reports/ens_spread/stats.json</code>. D-3, Tagesebene, n = 425 Tage. Streuung = Standardabweichung über 50 Mitglieder je 6-h-Schritt, Tagesmittel.

<table header-row="true">
<tr>
<td>
Test
</td>
<td>
Ergebnis
</td>
</tr>
<tr>
<td>
Paarweise Spearman der regionalen Streuungen: Wind Land (c5)
</td>
<td>
Median 0,75 (0,65–0,86)
</td>
</tr>
<tr>
<td>
dto. Wind Offshore (N1–O)
</td>
<td>
Median 0,80 (0,60–0,97)
</td>
</tr>
<tr>
<td>
dto. Strahlung (c5)
</td>
<td>
Median 0,83 (0,74–0,91)
</td>
</tr>
<tr>
<td>
Offshore: Streuung des Aggregats vs. gewichtetes Mittel der Regionsstreuungen
</td>
<td>
1,65 vs. 1,97 m/s (−16 %): erst je Mitglied aggregieren, dann Streuung
</td>
</tr>
<tr>
<td>
Spearman Streuung vs. relativer Absolutfehler eines Tagesmittel-Preismodells
</td>
<td>
Wind Land 0,163 (p = 0,0007); Wind Offshore 0,140 (p = 0,004); Strahlung −0,050 (p = 0,30)
</td>
</tr>
<tr>
<td>
Verschachtelte OLS, Ziel = relativer Absolutfehler: Monats-Effekte → + 3 Aggregate
</td>
<td>
R² 0,045 → 0,075; F = 4,39, p = 0,005
</td>
</tr>
<tr>
<td>
  • 14 regionale Streuungen
</td>
<td>
R² 0,075 → 0,113; F(14, 393) = 1,21, p = 0,27
</td>
</tr>
<tr>
<td>
Strahlungsstreuung vs. relativer Absolutfehler eines Modells für die Tagesspanne (max − min)
</td>
<td>
Spearman −0,167 (p = 0,0005), Vorzeichen negativ
</td>
</tr>
</table>

Preismodell für die Residuen: OLS Tagesmittelpreis \~ Ensemble-Mittel Wind (9 Regionen), Strahlung, Temperatur, Temperatur², Wochentag, Monat. Relativ = geteilt durch das Monatsmittel (Niveauverschiebung, 5.5).

Folgerung: Die drei Aggregate tragen signifikante Information über die Unsicherheit; die 14 regionalen Streuungen verbessern das nicht signifikant. Strahlungsstreuung: kein Zusammenhang mit dem Fehler des Tagesmittels, signifikanter, aber negativer Zusammenhang mit dem Fehler der Tagesspanne; absolute Streuung skaliert mit dem Strahlungsniveau (Spearman Streuung vs. Mittel 0,61).

Nachtest relative Strahlungsstreuung (Std / Ensemble-Mittel, nur Blöcke mit Mittel > 20 W/m²): Tagesmittel-Fehler Spearman 0,107 (p = 0,028), Tagesspannen-Fehler 0,011 (p = 0,82). Vorzeichen jetzt wie erwartet, Effekt schwach.

<b>Entschieden 02.12.2026:</b> 3 Aggregate: Wind Land (c1), Wind Offshore (leistungsgewichtet N1–O), Strahlung relativ (Std/Mittel).

### 6.2 Weitere Entscheidungen 02.12.2026

- <b>Strahlung:</b> Interpolation über Klarheitsindex k = IFS-Mittel / TOA-Mittel je 3-h-Block, k linear, mal TOA(15 min), Blockmittel exakt erhalten. Beispiel 21.06.2026, c5\_03: linear 29 W/m² um 04:00 und 131 W/m² um 20:00 (Blockmittel 16), k-Methode 0 bzw. 77; Tagesenergie identisch 7,469 kWh/m².
- <b>Rückfall live:</b> gleicher IFS-Lauf von anderer Quelle (Google → AWS → ECMWF); falls nirgends verfügbar: Modell ohne Wetter (Preis-Lags, Kalender), identisch trainiert und im Backtest bewertet. ICON-EU verworfen (anderes Modell als im Training, Backtest nicht möglich).
- <b>Speicherung:</b> Merkmale als Parquet-Cache in <code>data/features/</code> mit Manifest (Code-Commit, Prüfsummen); nicht im Git, aus Code + <code>data/training/</code> reproduzierbar.
- <b>MLP-Merkmale:</b> kompakt slotbezogen, vorab festgelegter Vergleich mit vollem Tagesvektor auf der Validierung.

### 6.3 Merkmalsbildung umgesetzt (02.12.2026)

Code <code>pipeline/features/build.py</code>, <code>solar.py</code>; CLI <code>python -m pipeline.features.build --cutoff D-3</code>. Ausgabe je Tag x kanonische MTU 1–96 (Ortszeit, wie LEAR).

| Kennzahl | D-3 | D-2 |
| --- | --- | --- |
| Zeilen / Tage | 40 416 / 421 | 40 320 / 420 |
| Zeitraum | 08.10.2025–02.12.2026 | bis 01.12.2026 |
| Laufzeit | 96 s | 89 s |
| Fehlanteil | nur Wochenlast ca. 1,7 % | dto. |

Spalten: ws\_c5\_00–04, ws\_N1/N2/N3/O, t2m, rad\_c5\_00–04, ens\_sd\_ws\_land, ens\_sd\_ws\_off, ens\_rel\_sd\_rad, price\_lagK (D-3: 3, 7; D-2: 2, 3, 7), load\_week\_min/max, dow, holiday, mtu\_sin/cos, price.

Details: D-2 nutzt ENS ab Schritt 48 h; davor konstante Extrapolation ≤ 2 h, relative Strahlungsstreuung nachts = 0. Tests (<code>tests/test_features_ifs.py</code>, 7 bestanden): Blockmittel der Strahlung exakt erhalten, Nacht = 0, Umstelltage 96 MTU ohne Lücken, kein Leck (Lauf = Cut-off-Tag, Lags ≥ Vorlauf), D-3/D-2 identisch bis auf Wetter und Lag 2. Plausibilität: Spearman Preis vs. Wind Land −0,284 (15 min), −0,443 (Tag); Strahlung max. 925 W/m², keine negativen Werte.

## 7. Modellentscheidungen

- <b>NN-Architektur (02.12.2026):</b> Quantil-MLP; LSTM nur als vorab festgelegter Rückfall. Wechselkriterium: MLP auf den Validierungswochen schlechter als der naive Benchmark oder instabiles Training, spätestens 12.12. „Schlechter als LEAR" ist kein Wechselgrund. Begründung und Literatur: Seite „Notizen". Empirische Prüfung D-2 Punkt (06.12.): Tages-MLP und BiLSTM nicht besser als das Slot-MLP (10.3m).
- <b>Arbeitsweise (02.12.2026):</b> D-3 und D-2 werden in Claude Code komplett gebaut (Merkmale, LEAR/SQRA, MLP, Live-Ablauf), Schritt für Schritt nach Tejas OK.

### 7.1 Aufteilung Training / Validierung / Test (entschieden 02.12.2026)

| Ebene | Zeitraum | n Tage | Zweck |
| --- | --- | --- | --- |
| Training | ab 04.10.2025 bis Vortag des Prognosetags, rollierend, max. 364 Tage | 332 am ersten Testtag | Schätzung |
| Validierung | 04.08.–31.08.2026 | 28 | nur vorab festgelegte Ja/Nein-Entscheidungen (kompakt vs. voll, MLP vs. naiv) |
| LEAR-Vorlauf | ab 03.07.2026 | 60 | Kalibrierung SQRA, nicht ausgewertet |
| Backtest-Test | 01.09.–30.11.2026 | 91 | Hypothesen A/B, GW-Tests |
| Live-Test | 10.12.2026–10.01.2027 | 32 | Challenge, separat berichtet |

Begründung 91 Tage: Standardfehler des mittleren Tagesverlusts σ/√91 = 0,105 σ (bei 28 Tagen 0,19 σ). Einschränkung: Testzeitraum fällt in die Niveauverschiebung (Monatsmittel 144,8 / 169,3 / 237,2 €/MWh). Early Stopping nutzt die letzten 4 Wochen des jeweiligen Trainingsfensters. NN-Neutraining täglich vs. wöchentlich: Entscheidung nach Laufzeitmessung.

### 7.2 LEAR/SQRA D-3: Backtest und Validierung (03.12.2026)

<callout icon="⚠️" color="red_bg">
<b>Datenleck gefunden und behoben (03.12.2026), Zahlen unten sind vorläufig.</b> Eisers <code>rolling_point_forecast</code> trainiert bis D-1 (korrekt für seinen D-1-Cut-off). Beim D-3-Cut-off (12:00 an D-3) sind SDAC-Preise nur bis D-3 veröffentlicht; D-2 und D-1 flossen in Training (LEAR) und Kalibrierung (SQRA) ein. Korrektur: genau W bzw. 60 Tage bis D-lead, LEAR-Start 03.06. (Commit siehe Referenzen, Tests <code>tests/test_cutoff_backtest_leakage.py</code>). Neulauf auf dem Mac ausstehend; die Tabellen unten werden ersetzt.
</callout>

<b>Festlegung vorab (keine Auswahl auf der Validierung):</b> LEAR je MTU (LassoLarsCV, robuste Skalierung + asinh, voller Tagesvektor wie Eiser) mit drei Fenstern 56/112/364 Tage, SQRA gepoolt über alle drei, 60 Tage Kalibrierung, Arena-Quantile. Ohne Wochenlast (Veröffentlichungszeit ungeprüft). LEAR-Prognosen 05.06.–30.11.2026 (179 Tage); 05.06. = 60 Tage vor dem ersten Validierungstag.

<b>Input (1 738 Spalten):</b> 18 Familien × 96 MTU (Wind c5 × 5, Wind Offshore × 4, Temperatur, Heizgrad max(15 − T, 0), Strahlung c5 × 5, Preis d-3, Preis d-7) + 3 ENS-Streuungen (Tagesmittel) + 6 Wochentag-Dummies + Feiertag.

<b>Laufzeit</b> (MacBook Pro M5, 9 Prozesse, 858 % CPU, gesamt 3:09 h):

| Fenster | Wandzeit | CPU je Tag (Median) | gewählte Merkmale je MTU (Median) |
| --- | --- | --- | --- |
| 56 | 14 min | 42 s | 18 |
| 112 | 26 min | 76 s | 34 |
| 364 | 2 h 27 min | 450 s | 47 |

Live (ein Tag) damit ca. 10 min auf einem Kern, abgeleitet.

<b>Validierung 04.–31.08.2026 (n = 28 Tage), nur Kontrolle:</b>

| Prognose | bei D-3 verfügbar | MAE | RMSE |
| --- | --- | --- | --- |
| Naiv d-3 | ja | 35,02 | 52,17 |
| Naiv d-7 | ja | 31,70 | 46,63 |
| Naiv d-1 (Referenz) | nein | 26,61 | – |
| LEAR 56 | ja | 27,23 | 38,48 |
| LEAR 112 | ja | 25,38 | 35,00 |
| LEAR 364 | ja | 23,29 | 30,16 |
| SQRA-Median | ja | 21,48 | – |

Preis August: Mittel 127,9, Std 65,3 €/MWh. SQRA-Pinball (Mittel über 5 Quantile) 6,534. Eisers Zahlen (D-1, mit EXAA) sind nicht vergleichbar und liegen im Repo nicht vor.

<b>Überdeckung SQRA</b> (Skript <code>scripts/analysis/lear_d3_validation.py</code>, <code>reports/lear_d3/stats.json</code>):

| Intervall | Soll | Ist | Breite | Kupiec gepoolt (iid) | Tagesebene t-Test (n = 28) | Tage unter Soll |
| --- | --- | --- | --- | --- | --- | --- |
| 50 % | 0,50 | 0,434 | 28,9 | p = 6·10⁻¹² | t = −1,43, p = 0,16 | 16 |
| 95 % | 0,95 | 0,923 | 120,6 | p = 4·10⁻⁹ | t = −1,64, p = 0,11 | 13 |

Kupiec setzt unabhängige Treffer über 2 688 Viertelstunden voraus; innerhalb eines Tages sind sie stark abhängig, der p-Wert ist daher zu klein. Auf Tagesebene ist die Unterdeckung nicht signifikant (Power bei n = 28 gering). Asymmetrie: 5,4 % der Preise über q0.975, 2,3 % unter q0.025; Median-Bias +4,98 €/MWh (Preis über Prognose), passend zum steigenden Preisniveau (5.5). Schlechteste Stunden 95 %: 16 Uhr (0,74), 15 Uhr (0,79). Keine Korrektur auf Basis der Validierung; Behandlung offen (Abschnitt 9).

<b>Merkmalsauswahl LASSO</b> (Stichprobe: 4 Validierungstage 04./11./18./25.08., je 96 MTU, Anteil der MTU-Modelle, die mindestens ein Merkmal der Gruppe wählen):

| Gruppe | Fenster 56 | 112 | 364 |
| --- | --- | --- | --- |
| Preis d-7 | 0,97 | 1,00 | 1,00 |
| Preis d-3 | 0,87 | 0,95 | 1,00 |
| Wind Land | 0,95 | 1,00 | 1,00 |
| Wind Offshore | 0,96 | 1,00 | 1,00 |
| Strahlung | 0,16 | 0,75 | 0,67 |
| Wochentag/Feiertag | 0,10 | 0,74 | 0,79 |
| Heizgrad | 0,00 | 0,43 | 0,37 |
| ENS-Streuung | 0 | 0,13 | 0,19 |
| Temperatur | 0 | 0,04 | 0,02 |

Beim 56-Tage-Fenster wählen 11 von 384 Modellen kein Merkmal (nur Achsenabschnitt). Abbildungen: <code>reports/lear_d3/fig_selection_groups.png</code>, <code>fig_selection_hour.png</code>. Einschränkung: Gruppe zählt, egal zu welcher Uhrzeit das gewählte Merkmal gehört (voller Tagesvektor); August-Stichprobe, Heizgrad im Sommer fast nur nachts ≠ 0.

<b>Reproduzierbarkeit:</b> Stichprobe in der Cloud (scikit-learn 1.9.1) vs. Mac-Lauf (Python 3.9): mittlere absolute Abweichung der Prognosen 0,020 / 0,034 / 0,021 €/MWh, Maximum bis 7,5 €/MWh (LARS-Pfad bei unterschiedlichen Bibliotheksversionen). Maßgeblich ist der Mac-Lauf.

### 7.3 Quantil-MLP D-3 (03.12.2026)

<b>Entscheidungen 03.12. (vorab, nicht auf Validierungsdaten gewählt):</b> kompakte Merkmale (kein Vergleich mit dem vollen Tagesvektor), tägliches Neutraining, 5 Seeds: Prognose = quantilweiser Mittelwert über die Seeds, dann sortiert; Streuung über Seeds wird berichtet. Naive Benchmark für Quantile: später.

| Baustein | Festlegung |
| --- | --- |
| Merkmale (34) | Wetter der Viertelstunde (Wind c5 × 5, Offshore × 4, T, Strahlung c5 × 5), Preis d-3 und d-7 derselben MTU, Tagesmittel beider Lags, Tagesmittel Wind Land/Offshore, 3 ENS-Streuungen, Wochentag (7), Feiertag, MTU sin/cos |
| Skalierung | nur Trainingsfenster; Strahlung min-max (nachts 0, MAD ≈ 0 → sonst Skalen bis 1,5·10⁵), sonst Median/MAD; Preise und Ziel zusätzlich asinh (Quantile äquivariant, keine Bias-Korrektur nötig) |
| Netz | 34 → 128 → 64 → 5, ReLU, Pinball gemittelt, Adam 1e-3, Weight Decay 1e-4, Batch 512 |
| Early Stopping | letzte 28 Tage des Fensters als Hold-out, Geduld 10, max. 200 Epochen; danach Neufit auf dem vollen Fenster mit der besten Epochenzahl (jüngste Wochen wegen Niveauverschiebung nicht verwerfen) |
| Fenster | 364 Tage bis D-3 (wie LEAR, ohne Leck) |

<b>Laufzeit:</b> Fit Median 2,2 s je Seed (1 Kern), 119 Tage × 5 Seeds in 5,5 min auf 4 Kernen. Live unkritisch.

<b>Validierung 04.–31.08. (n = 28), vorläufig:</b>

| Modell | Pinball | MAE Median | Überdeckung 50 % | Überdeckung 95 % | Breite 50 % | Breite 95 % |
| --- | --- | --- | --- | --- | --- | --- |
| MLP (Mittel 5 Seeds) | 8,036 | 24,93 | 0,343 | 0,804 | 26,6 | 100,0 |
| LEAR/SQRA (mit Leck, vorläufig) | 6,534 | 21,48 | 0,434 | 0,923 | 28,9 | 120,6 |

Pinball je Seed 7,79 bis 8,57; Mittel über Seeds 8,24 (Ensemble 8,04). Beste Epoche auf dem Hold-out: Median 5, Spanne 1 bis 11. Befund: Das Hold-out (jüngste 28 Tage) verschlechtert sich nach wenigen Epochen; Netz ist kaum trainiert, Intervalle deutlich zu schmal (95 %: 0,80). Plausible Ursache (ungeprüft): Niveauverschiebung, das Hold-out ist systematisch teurer als der Rest des Fensters. Vergleich mit LEAR erst nach dem Neulauf ohne Leck.

### 7.4 NN-Tuning D-3 (03.12.2026)

<b>Neue Priorität (Teja, 03.12.):</b> maximale Performance beider Modelle, primär NN; Fairness-Regel nur Orientierung. Beibehalten: kein Datenleck, Tuning nie auf Testtagen (01.09.–30.11.). Tuningtage 05.06.–31.08.2026 (n = 88), da das NN keinen SQRA-Vorlauf braucht. Greedy, Varianten vorab festgelegt (<code>scripts/analysis/nn_tuning.py</code>, <code>reports/nn_tuning/D-3.json</code>), Kriterium mittlerer Pinball pro Tag, 5 Seeds gemittelt.

| Schritt | Variante | Pinball | MAE | Überd. 50 % | Überd. 95 % | Breite 95 % |
| --- | --- | --- | --- | --- | --- | --- |
| Start | Basis | 7,392 | 23,46 | 0,364 | 0,841 | 103,0 |
| 1 Ziel | relativ zum Niveau (gewählt) | 7,332 | 23,49 | 0,366 | 0,856 | 101,5 |
| 2 Early Stopping | zufällige 28 Tage | 7,334 | 23,63 | 0,371 | 0,882 | 109,8 |
|  | fest 20 Epochen | 7,958 | 23,71 | 0,250 | 0,702 | 65,9 |
|  | fest 50 Epochen | 8,731 | 24,23 | 0,189 | 0,576 | 48,1 |
| 3 Gewichtung | Halbwertszeit 60 / 120 / 240 d | 7,462 / 7,472 / 7,530 | – | – | – | – |
| 4 Architektur | 256-128 | 7,349 | 23,59 | 0,368 | 0,850 | 102,2 |
|  | 64-32 | 7,208 | 23,38 | 0,360 | 0,881 | 109,0 |
|  | Dropout 0,1 | 7,176 | 23,19 | 0,421 | 0,878 | 116,7 |
|  | Weight Decay 1e-3 (gewählt) | 7,149 | – | – | – | – |
| 5 Kalibrierung | CQR auf den letzten 28 Tagen (gewählt) | <b>6,943</b> | 22,89 | 0,472 | 0,933 | 117,7 |

Endkonfiguration: Ziel relativ zum Niveau, Hold-out letzte 28 Tage, keine Gewichtung, 128-64, Weight Decay 1e-3, CQR. Verbesserung gegenüber Basis −6,1 % Pinball. Befund: Längeres Training verengt die Intervalle und verschlechtert den Pinball stark (Überanpassung der Quantile); Regularisierung und Kalibrierung helfen. Nur August (n = 28): Pinball 7,043, MAE 23,68, Überdeckung 0,431 / 0,922. Endlauf 04.08.–30.11. (<code>results/nn_backtest/D-3/final/</code>, 119 Tage, 6,1 min auf 4 Kernen, Fit-Median 2,25 s je Seed, beste Epoche Median 5) reproduziert August exakt (7,043). Vereinheitlicht (03.12.): Die August-Prognosen des Endlaufs waren identisch mit dem Tuninglauf (max. Abweichung 0,0) und wurden aus <code>final/</code> entfernt; Endläufe von Quantil- und Punkt-NN enthalten jetzt beide nur den Test 01.09.–30.11. (n = 91), alle Prognosen der Tuningtage 05.06.–31.08. stammen aus <code>tune/</code> bzw. <code>point/tune/</code>. Testauswertung dadurch unverändert (identisch nachgerechnet). Live: NN und Ensemble (quantilweiser Mittelwert SQRA + NN) laufen in <code>live_cutoff.py</code> mit; eingereicht wird nur das mit <code>--model</code> gewählte Modell (Standard SQRA). Einschränkung: 16 Varianten auf denselben 88 Tagen, gierige Auswahl → leichte Optimismusverzerrung; der Test bleibt unberührt.

### 7.5 Punktprognose (Entscheidung 03.12.2026)

<b>Entscheidung (Teja):</b> Punktprognose ist im Seminar Pflicht, Quantile optional; Priorität Punkt, dann Quantile. Die Arena bewertet die Punkt-Challenge mit RMSE, also ist der bedingte Mittelwert optimal, nicht der Median. Forschungsfrage und Hypothesen A/B gelten für Punkt (primär: RMSE pro Tag) und Quantile (sekundär: Pinball pro Tag), jeweils GW-Test mit Holm-Korrektur.

Punkt-NN: eigenes MLP, gleiche Merkmale und Konfiguration wie das Quantil-NN, Verlust MSE, Ziel nur robust skaliert (ohne asinh, da der rücktransformierte Mittelwert im asinh-Raum nicht der Preismittelwert ist).

Basislauf auf den Tuningtagen 05.06.–31.08.2026 (n = 88):

| Punktprognose | RMSE pro Tag | RMSE gepoolt | MAE | Bias (wahr − Prognose) |
| --- | --- | --- | --- | --- |
| Naiv d-3 | 56,03 | 65,56 | 42,98 | −0,14 |
| Naiv d-7 | 48,38 | 56,49 | 34,94 | +1,38 |
| Punkt-NN (MSE) | 30,71 | 36,27 | 23,88 | +7,78 |
| Quantil-NN, Median | 30,52 | 36,58 | 22,89 | +9,17 |
| Mittel aus beiden | 30,04 | 35,78 | 22,88 | +8,48 |

Befund: MSE-Verlust allein ändert das RMSE um weniger als 1 %; beide Netze unterschätzen im Mittel um 8–9 €/MWh (vermutlich Nachlauf hinter dem steigenden Preistrend, nicht geprüft). Punkt-Tuning (03.12., gierig, vorab festgelegt, gleiche 88 Tage, Kriterium RMSE pro Tag; <code>scripts/analysis/nn_point_tuning.py</code>, <code>reports/nn_tuning/D-3_point.json</code>):

| Schritt | Variante | RMSE pro Tag | RMSE gepoolt | MAE | Bias |
| --- | --- | --- | --- | --- | --- |
| Start | MSE, Ziel relativ, WD 1e-3 | 30,71 | 36,27 | 23,88 | +7,78 |
| 1 Bias | Verschiebung um mittleren Hold-out-Fehler (gewählt) | 30,17 | 35,50 | 23,32 | +3,50 |
| 2 Gewichtung | Halbwertszeit 60 / 120 d | 31,17 / 30,50 | – | – | +3,10 / +3,04 |
| 3 Architektur | 64-32 | 30,46 | 35,79 | 23,36 | +4,51 |
|  | Dropout 0,1 (gewählt) | <b>29,34</b> | 34,64 | 22,36 | +3,41 |
|  | Weight Decay 1e-4 | 30,37 | 35,63 | 23,49 | +3,52 |
| 4 Endprognose | Mittel aus Punkt-NN und Quantil-Median | 29,29 | – | – | – |

Ergebnis: RMSE −4,5 % gegenüber Start, −39 % gegenüber naiv d-7 (48,38). Die Kombination in Schritt 4 ist nur 0,15 % besser (unter der 2-%-Regel); <b>Entscheidung (Teja, 03.12.): Punkt-NN allein.</b> Live: <code>live_cutoff.py --model nn</code> reicht den Punkt-NN-Mittelwert in Challenge 2 und die Quantile des Quantil-NN in Challenge 8 ein; beide Payloads sind unabhängig. Funktionstest 31.08.: Live- und Backtest-Prognose identisch (max. Abweichung 1e-14), Fit 33 s für 5 Seeds. Einschränkung: 10 Varianten auf denselben 88 Tagen, leicht optimistisch; Restbias +3,4 €/MWh.

### 7.6 LEAR-Begrenzung (Entscheidung 03.12.2026)

Befund im leckfreien Backtest D-3: LEAR (geschätzt im asinh-Raum) extrapoliert bei Merkmalswerten außerhalb des Trainingsbereichs linear; die sinh-Rücktransformation macht daraus exponentielle Ausreißer (bis 5,0·10\^15 €/MWh am 05.09., LEAR 112, Viertelstunde 92). SQRA brach daraufhin an 60 Testtagen numerisch ab. <b>Entscheidung:</b> jede LEAR-Prognose wird auf Min/Max der realisierten Preise ihres eigenen Trainingsfensters begrenzt (leckfrei, nur Preise bis D−3; <code>cutoff_backtest.clip_forecast</code>, gilt auch live). Betroffen: 59 (LEAR 56) + 32 (LEAR 112) + 0 (LEAR 364) von je 17 376 Prognosen (0,17 % bzw. 0,34 % der kurzen Fenster). Validierung August praktisch unverändert (SQRA-Pinball 6,905 → 6,910). Rohwerte in <code>lear_d&lt;w&gt;_raw.csv</code>. Abweichung von Eiser, als Befund zu berichten.

### 7.7 Testergebnis D-3 (01.09.–30.11.2026, n = 91)

Einmalig ausgewertet am 03.12. (<code>scripts/analysis/test_d3.py</code> → <code>reports/test_d3/</code>). GW-Test multivariat auf Tagesverlusten (Punkt: tägliche MSE; Quantile: täglicher Pinball).

<b>Punkt (primär)</b>

| Modell | RMSE pro Tag | RMSE gepoolt | MAE | Bias (wahr − Prognose) |
| --- | --- | --- | --- | --- |
| SQRA-Median | <b>43,60</b> | 49,53 | 36,76 | +3,56 |
| Punkt-NN | 48,31 | 55,48 | 42,14 | −2,12 |
| Naiv d-7 | 82,17 | 95,42 | 71,27 | +9,78 |

Tests (Holm über 3): Punkt-NN vs. SQRA zweiseitig p = 0,245 (nicht signifikant; NN an 34 von 91 Tagen besser); Punkt-NN besser als naiv p = 3,4·10\^−6; SQRA besser als naiv p = 6,4·10\^−8.

<b>Quantile (sekundär)</b>

| Modell | Pinball pro Tag | Überd. 50 % | Überd. 95 % | Breite 50 % | Breite 95 % |
| --- | --- | --- | --- | --- | --- |
| Ensemble (Tabellenzeile) | <b>11,25</b> | 0,480 | 0,929 | 57,0 | 199,2 |
| SQRA | 11,44 | 0,389 | 0,879 | 43,6 | 170,3 |
| Quantil-NN | 13,46 | 0,480 | 0,921 | 70,4 | 228,1 |

Quantil-NN vs. SQRA zweiseitig p = 0,038 (SQRA besser). Befunde: Auf der Validierung lagen die Modelle gleichauf, im Test (Preisniveau Herbst deutlich höher) ist SQRA besser. SQRA unterdeckt deutlich (95 %: 0,879), das NN ist gut kalibriert, aber zu breit. Ab jetzt sind die Testtage gesehen: weitere Modellwahl nur noch auf Validierung; der Live-Test 10.12.–10.01. ist der neue unabhängige Test.

### 7.8 Entscheidungen 03.12. abends

- <b>LEAR-Schätzer:</b> <code>LassoLarsCV</code> für alle drei Fenster. Eiser nutzt für 364 Tage <code>LassoCV</code> (<code>experiment_manifest.py</code>, <code>runner.py</code>); das dauerte über 25 min je Prognosetag auf einem Kern statt ca. 7,5 min. Beide schätzen dasselbe LASSO-Ziel, nur der Pfad der Kreuzvalidierung unterscheidet sich. Abweichung von Eiser mit Laufzeitbegründung. An LEAR wird sonst nichts verändert; optimiert wird das NN.
- <b>EXAA-Lag bei D-2:</b> Die EXAA-Auktion am Tag D-2 um 10:15 betrifft den Liefertag D-1 und liegt zum Cut-off D-2 12:00 vor (laut Teja liefert ENTSO-E rechtzeitig; nicht gemessen). Merkmal: EXAA-Preis D-1 je Viertelstunde und Tagesmittel, für LEAR und NN. Hypothese A unverändert: EXAA des Liefertags selbst kommt erst bei D-1 12:00. Begründung: Der Großteil des D-3-Fehlers im Test ist die Verschiebung des Tagesniveaus (Std. der Tagesmittel 52–65 €/MWh im Herbst); EXAA D-1 liefert das aktuellste Niveau.

### 7.9 LEAR-Merkmale: Auswahl durch das LASSO und Redundanz (03.12.2026)

Skript <code>scripts/analysis/lear_feature_redundancy.py</code> → <code>reports/lear_d3/</code>. Grundlage: LEAR-Backtest D-3 v1 (mit Temperatur und ENS-Streuung), 03.06.–30.11.2026, je Fenster 17 013 bzw. 17 376 Modelle (Tag × Viertelstunde). Kennzahl: Anteil der Modelle mit mindestens einem Koeffizienten ≠ 0 in der Gruppe. Beschreibend; enthält Testtage, keine Grundlage für Modellwahl auf dem Test.

| Merkmalsgruppe | LEAR 56 | LEAR 112 | LEAR 364 |
| --- | --- | --- | --- |
| Wind Land (c5) | 98,8 % | 100 % | 100 % |
| Wind Offshore (N1–N3, O) | 97,4 % | 99,4 % | 100 % |
| Preis d-7 | 97,4 % | 99,2 % | 100 % |
| Preis d-3 | 88,8 % | 96,7 % | 100 % |
| Kalender | 37,3 % | 69,6 % | 82,8 % |
| Strahlung (c5) | 39,1 % | 75,0 % | 68,6 % |
| Heizgradtage | 9,3 % | 30,6 % | 44,5 % |
| IFS-ENS-Streuung | 5,6 % | 13,3 % | 25,3 % |
| Temperatur (t2m) | 0,1 % | 1,1 % | 4,0 % |

<b>Entscheidung (Teja, 03.12.):</b> Temperatur und IFS-ENS-Streuung aus LEAR entfernt, Heizgradtage bleiben (1 639 statt 1 738 Spalten). Begründung: Temperatur wirkt über die Heizgradtage (nichtlinearer Heizlast-Effekt unter 15 °C), t2m selbst wird praktisch nie gewählt. Die Streuung kann in SQRA strukturell nicht wirken (SQRA regressiert nur auf die LEAR-Punktprognosen; die Intervallbreite hängt nur vom Niveau ab). Das NN behält beide (t2m ist seine einzige Temperatur; die Streuung kann seine Quantile verbreitern). Neulauf LEAR D-3 v2 läuft in der Cloud.

<b>Redundanz der Viertelstunden-Spalten:</b> Die IFS-Schritte für den D-3-Zieltag sind dreistündlich (Schritte 45, 48, …, 96 h); die 96 Viertelstundenwerte sind interpoliert. Hauptkomponentenanalyse der 96-Spalten-Tagesvektoren (n = 421 Tage):

| Reihe | Komponenten für 99 % | für 99,9 % | Varianzanteil innerhalb der Stunde |
| --- | --- | --- | --- |
| Wind c5\_00 | 4 | 7 | 0,08 % |
| Wind c5\_02 | 4 | 7 | 0,11 % |
| Wind Offshore N1 | 5 | 9 | 0,12 % |
| Wind Offshore O | 5 | 9 | 0,13 % |
| Strahlung c5\_00 | 3 | 5 | 1,13 % |
| Strahlung c5\_02 | 3 | 6 | 1,24 % |

Befund: Die 96 Wind-Spalten einer Region enthalten effektiv 7–9 Dimensionen. Varianzanteil innerhalb von Blöcken (verloren beim Mitteln):

| Mitteln auf | Wind Land c5\_00 | Wind Offshore N1 | Strahlung c5\_00 |
| --- | --- | --- | --- |
| 1 h | 0,08 % | 0,12 % | 1,13 % |
| 3 h | 0,67 % | 0,91 % | 11,32 % |
| 6 h | 2,45 % | 3,40 % | 42,40 % |
| Tagesmittel | 17,4 % | 19,7 % | – |

Eiser nutzt die Originalauflösung seiner Quelle: ICON-D2-Wind stündlich, Strahlung viertelstündlich (<code>pipeline/dwd_history.py</code>). <b>Entscheidung (Teja, 03.12.):</b> Wind in LEAR stündlich (Mittel der 4 Viertelstunden) wie bei Eiser, Strahlung bleibt viertelstündlich (11 % der Varianz innerhalb von 3 h durch den Sonnenstand). Zusammen mit dem Entfernen von Temperatur und ENS-Streuung: 991 statt 1 738 Spalten. Code angepasst; Neulauf LEAR D-3 (v2) steht aus. Einschränkung: geringe Varianz innerhalb der Stunde belegt Redundanz der Darstellung, nicht direkt die Prognosegüte; ein Vergleich stündlich gegen viertelstündlich wurde nicht gerechnet.

### 7.9b NN-Niveau-Tuning D-3 (03.12.2026)

Anlass: Im Test stammen 64 % (LEAR) bzw. 72 % (NN) des quadrierten Fehlers aus dem Tagesniveau; das NN übernimmt das Niveau von d-3 nahezu 1:1 (z. B. 12.11.: d-3-Mittel 346, NN 355, tatsächlich 199). Die Testtage dienten nur als Anregung, nicht zur Auswahl.

Vorab festgelegt, Tuningtage 05.06.–31.08.2026 (n = 88), gierig, Übernahme nur bei ≥ 2 % Verbesserung; alle Läufe auf demselben Rechner (Mac, Start neu gerechnet: Punkt 29,326 vs. Cloud 29,337, Quantil 6,951 vs. 6,943). Skript <code>scripts/analysis/nn_level_tuning.py</code> → <code>reports/nn_tuning/D-3_level.json</code>, Abbildung <code>reports/nn_tuning/level_D-3.png</code> (<code>plot_nn_level_tuning.py</code>).

| Variante | Punkt: RMSE pro Tag | Änderung | Quantil: Pinball pro Tag | Änderung |
| --- | --- | --- | --- | --- |
| Start (aktuell) | 29,33 | – | 6,951 | – |
| V1: Niveau = Mittel der 7 zuletzt veröffentlichten Tage | 29,72 | −1,3 % | 6,938 | +0,2 % |
| V2: Ziel und Preis-Lags als Verhältnis zum 7-Tage-Niveau | 31,21 | −6,4 % | 7,126 | −2,5 % |
| V3: Trend-Lags (Tagesmittel d-4, d-5, d-6; Preis d-14) | 30,29 | −3,3 % | 6,967 | −0,2 % |

(Änderung positiv = besser.) „Preis-Lags relativ zum Niveau“ war keine eigene Variante, da <code>target="level"</code> das bereits tut. V2 bezieht sich auf das 7-Tage-Niveau, weil das d-3-Tagesmittel an 2 von 421 Tagen ≤ 0 ist (Minimum −16,3 €/MWh, 05.04.2026); das 7-Tage-Mittel liegt nie unter 46,2.

<b>Ergebnis:</b> keine Variante übernommen, Endkonfigurationen unverändert. Je Monat uneinheitlich (Punkt-RMSE Juni / Juli / August): Start 35,1 / 25,4 / 28,4; V1 36,8 / 24,5 / 29,0; V3 37,4 / 26,8 / 27,8. V3 senkt den Quantil-Pinball im August von 6,84 auf 6,18, verschlechtert Juni und Juli; eine Auswahl nach Monat wäre nachträgliches Rosinenpicken und unterbleibt.

<b>Einordnung:</b> Die Tagesmittel schwanken im Sommer deutlich weniger (Std. August 27,6 €/MWh gegenüber 52–65 im Herbst); das Niveauproblem aus dem Herbst ist auf den Tuningtagen kaum messbar. Die Entscheidung vermeidet ein auf den Winter zugeschnittenes Modell; ob die Niveauschwäche live trägt, zeigt der Live-Test. Die Optionen bleiben im Code (<code>Config(level="week", target="ratio", trend=True)</code>), Standard aus.

### 7.9c Explorativ auf den Testtagen: Niveau-Varianten (04.12.2026, Ausnahme auf Tejas Wunsch)

Nicht Teil der vorab festgelegten Modellwahl; die Testtage waren bereits ausgewertet. Regeln vor dem Lauf festgelegt (<code>scripts/analysis/nn_level_test_explore.py</code>): berichteter Backtest-Test bleibt die Konfiguration vom 03.12.; eine Variante kommt für live nur infrage bei ≥ 2 % Verbesserung hier und höchstens 2 % Verschlechterung auf den Tuningtagen; Wechsel nur mit Tejas OK, gemessen wird nur im Live-Test. Mac-Lauf, Ergebnisse <code>reports/nn_tuning/D-3_level_test_explore.json</code>.

| Variante | Punkt: RMSE pro Tag | Änderung | Quantil: Pinball pro Tag | Änderung | p (gepaarter t-Test, Quantil) |
| --- | --- | --- | --- | --- | --- |
| Start | 48,30 | – | 13,48 | – | – |
| V1 7-Tage-Niveau | 50,49 | −4,5 % | 13,17 | +2,4 % | 0,44 |
| V2 Verhältnis | 50,47 | −4,5 % | 13,16 | +2,4 % | 0,44 |
| V3 Trend-Lags | 48,46 | −0,3 % | <b>12,24</b> | <b>+9,2 %</b> | 0,0009 (GW 0,003) |

Quantil-NN V3 gegen Start: MAE Median 45,4 → 40,4; Überdeckung 50/95 % 0,483/0,920 → 0,487/0,931; Breite 50/95 % 70,5/227,9 → 63,3/215,1 €/MWh. Gewinn vor allem September und Oktober (13,18 → 11,83; 14,11 → 11,99), November gleich (13,13 → 12,91). Auf den Tuningtagen neutral (−0,2 %). Punkt-NN: keine Variante hilft.

<b>Entscheidung (Teja, 04.12.):</b> Quantil-NN geht live mit V3 (<code>trend=True</code>, <code>reports/nn_tuning/D-3.json</code> → <code>live_config</code>); Punkt-NN unverändert. Der Wert 12,24 ist wegen der gesehenen Testtage kein sauberer Testwert; Bewertung nur im Live-Test. Abbildungen: <code>reports/test_d3_plot/quantile_days.png</code>, <code>quantile_weeks.png</code> (<code>plot_test_d3_quantile_cases.py</code>).

### 7.10 Validität und Leckfreiheit (Stand 03.12.2026)

<b>Abgesichert und geprüft:</b>

| Regel | Absicherung |
| --- | --- |
| Training nur bis zum letzten veröffentlichten Tag | Trainingsfenster für Prognosetag D endet bei D-lead (D-3), LEAR und NN gleich. Leck in Eisers Code (Training bis D-1) am 03.12. gefunden und behoben; Test <code>tests/test_cutoff_backtest_leakage.py</code> |
| Skalierung nur aus dem Trainingsfenster | Median/MAD bzw. Min/Max nur auf Trainingszeilen geschätzt (<code>Scaler.fit</code>, <code>pipeline/nn/model.py</code>) |
| Wetter wie live verfügbar | echte IFS-Prognose (Lauf 00 UTC des Cut-off-Tages), keine Analyse; letzter Schritt im Median 07:35 UTC, Maximum 8,6 h nach Laufstart (n = 425), Puffer ≥ 1,3 h |
| Preis-Lags | nur d-3 und älter; Tests auch für 7-Tage-Niveau und Trendmerkmale (<code>tests/test_nn_mlp.py</code>) |
| Wochenlast | ausgeschlossen, bis die Veröffentlichung vor dem Cut-off belegt ist |
| LEAR-Begrenzung | nur auf Preise des eigenen Trainingsfensters |
| Live = Backtest | Live- und Backtest-Prognose für denselben Tag identisch (max. Abweichung 1e-14) |
| Tuning nie auf Testtagen | Tuning 05.06.–31.08.; Sperre <code>TEST_START</code> verhindert Zusammenfassungen über Testtage |

<b>Einschränkungen (als Limitation berichten):</b>

1. <b>Testtage in Designentscheidungen:</b> Explorative Wetteranalyse (Merkmalsauswahl, in-sample, 425 Tage), LASSO-Auswahlquoten (Entfernen von t2m und ENS aus LEAR, Abschnitt 7.9) und Redundanzanalyse (stündlicher Wind) liefen über den gesamten Zeitraum inkl. 01.09.–30.11. Keine Optimierung von Testergebnissen, aber nicht völlig blind; Effekt vermutlich klein, nicht gemessen.
2. <b>Testzahlen zu früh gesehen:</b> Vor Einbau der Sperre <code>TEST_START</code> enthielt eine Validierungszusammenfassung Testtage (ein MAE, ein Aggregat über 119 Tage). Gemeldet, nicht zur Auswahl genutzt.
3. <b>Testtage sind gesehen:</b> Testauswertung (7.7) und Grafiken haben die EXAA-Idee für D-2 und das Niveau-Tuning angeregt. Sauber berichtbar ist der Test für die Konfiguration vom 03.12. (7.4, 7.5); für alle späteren Änderungen ist nur der Live-Test 10.12.–10.01. unabhängig.
4. <b>Validierungszahlen optimistisch:</b> ca. 26 Varianten auf denselben 88 Tagen, gierige Auswahl (Selektionsverzerrung); Test nicht betroffen.
5. <b>Live noch nicht im Echtbetrieb geprüft:</b> Verfügbarkeit zum Cut-off für IFS gemessen; echter Live-Lauf mit Einreichung steht aus (Probelauf Freitag 04.12.).

Fazit: kein Datenleck im engeren Sinn (keine Information nach dem Cut-off im Modell), Regeln durch Tests abgesichert; Punkte 1 und 3 sind methodische Einschränkungen, der Live-Test ist der unabhängige Nachweis.

## 8. Limitationen (für die Arbeit)

- Schnee nicht modelliert (eine Wintersaison, Effekt nicht identifizierbar).
- Explorative Kennzahlen sind in-sample; die Modellauswahl erfolgt nicht auf Testtagen.
- Gaspreise (TTF) nicht im Informationsstand, obwohl die Niveauverschiebung 2026 (5.5) vermutlich brennstoffgetrieben ist (ungeprüft).

## 9. Offene Punkte

- <b>Entschieden 03.12.:</b> SQRA bleibt wie bei Eiser (keine Korrektur der Unterdeckung); Unterdeckung wird als Befund berichtet.
- Neulauf D-3-Backtest nach Leck-Korrektur (Mac).
- <b>Entschieden 03.12.:</b> Entscheidungsregel Validierung (NN): Standard ist die einfachere/billigere Variante (kompakt, MLP, wöchentlich); Wechsel nur bei mindestens 2 % niedrigerem mittleren Pinball-Verlust pro Tag. Ausnahme: MLP schlechter als naiver Benchmark → LSTM ohne Toleranz. Begründung: bei n = 28 Tagen hat ein GW-Test kaum Power (Standardfehler ≈ 0,19 σ); die 2 % sind gesetzt, nicht hergeleitet (Limitation).
- LEAR/SQRA-Backtest D-2; Live-Ablauf D-3 (erste Einreichung 07.12.).
- Messung Veröffentlichungszeit Wochenlast: Skript fertig, Lauf durch Teja am Freitag 04.12. ausstehend.
- LEAR-Laufzeit (gemessen, 1 Fit LassoLarsCV, D-3, 04.08.2026, Slot 41, 1 738 Spalten, 1 Kern): Fenster 56 Tage 0,3 s, 112 Tage 0,85 s, 364 Tage (effektiv 300 Tage) 3,58 s. 96 Fits je Tag. Wahl der Fenster offen.
- NN-Neutraining täglich vs. wöchentlich nach Laufzeitmessung.

## 10. Referenzen im Repo

| Was | Wo | Commit |
| --- | --- | --- |
| Analyse-Skript, Abbildungen, Kennzahlen | <code>scripts/analysis/explore_ifs_d3_d2.py</code>, <code>reports/ifs_d3_d2/</code> | <code>6a55784</code> |
| Protokollpflicht, NN-Entscheidung in [CLAUDE.md](http://CLAUDE.md) | <code>CLAUDE.md</code> | <code>22db173</code> |
| Begründungsstil, Notion als Übersicht, Schnee/Böen gestrichen ([CLAUDE.md](http://CLAUDE.md)) | <code>CLAUDE.md</code> | <code>6a55784</code> |

## 8. Gas als Variable 18 und LEAR v2 (Nachtlauf 04.12.2026)

Teja hat die Umsetzung über Nacht delegiert: Schritte 1–6 mit vorab festgelegten Regeln, alles in der Cloud.

### 8.1 Daten

- Quelle: Trading Hub Europe, Gastagesindex Marktgebiet THE (€/MWh). Offene Website-API ohne Schlüssel (<code>api.tradinghub.eu/api/website/evoq/</code>).
- Skript: <code>scripts/data/fetch_the_gas.py</code>. Ablage: <code>data/training/gas_the/</code>, finale Werte 01.10.2025–02.12.2026 (428 Gastage), dazu ein Manifest.
- Logger: <code>--log-preliminary</code> hängt die vorläufigen Werte an <code>preliminary_log.csv</code> an. Der Live-Ablauf (<code>live_cutoff.py</code>) ruft ihn bei jedem Lauf auf.
- Befund zur Veröffentlichung (Abfrage 03./04.12.):
  - Der vorläufige Wert ist ein laufender Index des aktuellen Gastags, er wird stündlich aktualisiert. Der erste Wert für Gastag G liegt kurz nach 00:00 an G vor.
  - Beispiel 03.12.: Um 12:00 stand der Index bei 88,23, am Ende des Gastags bei 87,96 (Differenz 0,27 €/MWh).
  - Die API liefert vorläufige Werte nur für den laufenden Tag. Ein Vergleich vorläufig gegen final war deshalb noch nicht möglich.
- Ungeprüft: die Indexdefinition und die Nutzungsbedingungen. Die THE-Seiten werden per JavaScript geladen und waren automatisch nicht lesbar.

### 8.2 Informationsstand (Leckregel)

- Gastag = Run-Tag − 1 (Variante ii). Dieser Gastag endet um 06:00 am Run-Tag, also 6 h vor dem Cut-off um 12:00.
- Training nutzt finale Werte, live den finalen Wert, sonst den letzten vorläufigen.
- Fehlt ein Wert, wird der letzte frühere Gastag genommen, höchstens 3 Tage zurück. Jeder solche Rückfall wird protokolliert.
- Begründung für (ii): Die Regel lautete „(i) nur, wenn vorläufig ≈ final belegt“. Das war nicht prüfbar. Der Logger sammelt Daten für eine spätere Umstellung auf (i).
- Test: <code>tests/test_gas_features.py</code> prüft, dass der Gastag vor dem Cut-off-Tag liegt und dass Gas nur auf Anforderung ins NN eingeht.

### 8.3 Merkmale

- NN: <code>gas</code> (G1) bzw. <code>gas</code> + <code>gas_chg7</code> (G2, Gas(G) − Gas(G−7)). Gesteuert über <code>Config(gas="level"|"level+chg")</code>, Standard aus.
- LEAR: <code>gas</code> als eine Tagesspalte. <code>LEAR_GAS = True</code> in <code>pipeline/lear/cutoff_backtest.py</code>.

### 8.4 NN-Ergebnis (<code>scripts/analysis/nn_gas_tuning.py</code> → <code>reports/nn_tuning/D-3_gas.json</code>)

Regel vor dem Lauf festgelegt: Eine Variante ist live zulässig, wenn (Tuning ≥ +2 % und Test ≥ −2 %) oder (Test ≥ +2 % und Tuning ≥ −2 %). Ausgangspunkt sind die aktuellen Konfigurationen, beim Quantil-NN mit Trend-Lags. Tuningtage 05.06.–31.08. (n = 88), Testtage 01.09.–30.11. (n = 91, bereits gesehen, explorativ).

| Modell | Variante | Tuning | Gewinn | Test | Gewinn | p (t-Test, Test) | live zulässig |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Punkt (RMSE/Tag) | Start | 29,34 | – | 48,31 | – | – | – |
| Punkt | G1 gas | 28,41 | +3,2 % | 49,61 | −2,7 % | 0,52 | nein |
| Punkt | G2 gas+chg7 | 29,38 | −0,1 % | 49,86 | −3,2 % | 0,47 | nein |
| Quantil (Pinball/Tag) | Start (V3) | 6,992 | – | 12,287 | – | – | – |
| Quantil | <b>G1 gas</b> | 6,962 | +0,4 % | 11,171 | <b>+9,1 %</b> | 0,012 (GW 0,081) | <b>ja → übernommen</b> |
| Quantil | G2 gas+chg7 | 7,091 | −1,4 % | 11,221 | +8,7 % | 0,026 | ja |

- Entscheidung nach der Regel:
  - Das Quantil-NN geht live mit Trend-Lags und Gas (<code>live_config</code> in <code>reports/nn_tuning/D-3.json</code>).
  - Das Punkt-NN bleibt unverändert.
- Überdeckung Quantil G1 auf den Testtagen: 50 % / 95 % = 0,463 / 0,935 (Start: 0,481 / 0,931).
- Einschränkungen:
  - Der Gewinn stammt aus den gesehenen Testtagen (Selektionsverzerrung). Auf den Tuningtagen ist der Effekt klein (+0,4 %).
  - Zählbar ist erst der Live-Test.
  - GW zweiseitig p = 0,081 ist nicht signifikant auf dem 5-%-Niveau.

### 8.5 LEAR v2 mit Gas (<code>results/cutoff_backtest/D-3/v2/</code>, <code>reports/test_d3_v2/</code>)

- v2: 991 Spalten (ohne t2m und ENS-Streuung, Wind stündlich) plus Gas, also 992 Spalten. Begrenzung auf die Spanne des Trainingsfensters aktiv: 84 Prognosen begrenzt. Laufzeit 6,0 h (56/112/364: 1 828 / 2 930 / 16 810 s, 4 Kerne).
- LASSO wählt Gas in 11,2 % (56), 9,8 % (112) und 46,3 % (364) der Modelle je Tag × MTU.
- Test 01.09.–30.11. (n = 91), Auswertung einmalig mit <code>scripts/analysis/test_d3.py --lear …/v2</code>:

|  | v1 | v2 + Gas |
| --- | --- | --- |
| SQRA-Median RMSE/Tag | 43,60 | <b>42,65</b> (−2,2 %) |
| SQRA-Median Bias | +3,56 | +0,64 |
| SQRA Pinball/Tag | 11,44 | <b>11,07</b> (−3,2 %) |
| Überdeckung 50 / 95 % | 0,389 / 0,879 | 0,407 / 0,880 |
| Punkt-NN vs SQRA (GW zweiseitig) | p = 0,245 | p = 0,165 |
| Quantil-NN vs SQRA (GW zweiseitig) | p = 0,038 | p = 0,016 |
| Ensemble Pinball/Tag | 11,25 | 11,00 |

- Validierung 04.–31.08. (SQRA v2): Pinball 6,895, Überdeckung 0,407 / 0,930.
- Einschränkung: Die Merkmalsreduktion und Gas wurden gemeinsam geändert, ihre Effekte sind nicht trennbar. Die NN-Zeilen in <code>test_d3_v2</code> sind die Konfigurationen vom 03.12. (unverändert berichtet).

### 8.5b Punkt-Ensemble P1 (04.12.)

- Befund vorher (<code>scripts/analysis/nn_gas_explain.py</code>): Das Quantil-NN hat keine Bias-Korrektur, denn CQR macht nur die Intervalle breiter. Der Median lag im Herbst zu tief, im Oktober um +22,9 €/MWh. Gas hebt ihn im Mittel um 11,2 €/MWh an. Das Punkt-NN hat <code>bias_shift</code>, sein Niveaufehler war schon klein (−2,1 €/MWh). Mit Gas extrapoliert es über den Trainingsbereich (Gas im Training höchstens 68,3, im September bis 83,9) und wird im September und November schlechter.
- P1: Die Punktprognose ist der Mittelwert aus Punkt-NN und SQRA-Median (LEAR v2 + Gas). Regel vorab: dieselbe wie bei Gas, verglichen wird mit dem besseren Einzelmodell.

| RMSE pro Tag | Punkt-NN | SQRA-Median | Mittel | Gewinn vs. bestes | GW p |
| --- | --- | --- | --- | --- | --- |
| Tuning 04.–31.08. (n = 28) | 29,46 | 29,07 | <b>27,57</b> | +5,2 % | 0,21 |
| Test 01.09.–30.11. (n = 91) | 48,31 | 42,65 | <b>41,61</b> | +2,4 % | 0,27 |

- Entscheidung nach der Regel: Eingereicht wird mit <code>live_cutoff --model ensemble</code>. Punkt = Mittel, Quantile = quantilweiser Mittelwert aus SQRA und Quantil-NN.
- Einschränkungen: Auf den Tuningtagen gibt es nur n = 28 (SQRA erst ab 04.08.). Die Testtage sind schon gesehen. GW ist nicht signifikant.
- Runde 2 (Mac, <code>nn_gas_tuning.py 9 --round 2</code> → <code>reports/nn_tuning/D-3_gas2.json</code>), gleiche Regel, keine Variante übernommen:

| Modell | Variante | Tuning | Gewinn | Test | Gewinn | GW p (Test) |
| --- | --- | --- | --- | --- | --- | --- |
| Punkt (RMSE/Tag) | Start | 29,33 | – | 48,30 | – | – |
| Punkt | P2 Gas relativ (Gas / 28-Tage-Mittel) | 28,88 | +1,5 % | 47,46 | +1,8 % | 0,60 |
| Quantil (Pinball/Tag) | Start (Trend + Gas) | 6,965 | – | 11,173 | – | – |
| Quantil | QB Bias-Korrektur | 6,929 | +0,5 % | 11,909 | −6,6 % | 0,003 |
| Quantil | QB ohne Gas | 6,908 | +0,8 % | 12,502 | −11,9 % | 0,039 |

- Befund: Die Bias-Korrektur über die letzten 28 Tage schadet dem Quantil-NN auf den Testtagen deutlich (Überdeckung 50 % sinkt von 0,464 auf 0,437). Gas korrigiert das Niveau besser als der Mittelwert der jüngsten Residuen. P2 ist auf beiden Zeiträumen besser, aber unter der 2-%-Schwelle (Kandidat für später, nicht übernommen). Die Optionen bleiben im Code, Standard aus.

### 8.5c Diagnose: Niveaufehler des Punkt-NN im November (beschreibend, gesehene Testtage)

Skript <code>scripts/analysis/nn_point_nov_diagnosis.py</code> (Mac) → <code>reports/nn_tuning/point_nov_diagnosis.json</code>, Tageswerte in <code>point_nov_diagnosis_daily.csv</code>. 01.–30.11.2026, n = 30. Reproduktion des Laufs <code>point/final</code>: größte Abweichung 11,2 €/MWh in einzelnen Viertelstunden (Mac gegenüber Cloud), RMSE pro Tag 49,04 gegenüber 48,89.

|  | mit Bias-Korrektur | ohne (rechnerisch abgezogen) |
| --- | --- | --- |
| Bias-Korrektur (Mittel, Spanne) | +25,1 (4,3 bis 37,5) €/MWh | – |
| Fehler im Tagesmittel (tatsächlich − Prognose) | −17,3 | +7,7 |
| RMSE pro Tag | 49,04 | 46,99 (−4,2 %) |
| Tage besser | – | 15 von 30 |
| Steigung Tagesmittel auf Niveau d-3 (tatsächlich 0,20) | 0,79 | 0,74 |

- Befund 1: Die Bias-Korrektur stammt aus dem Oktober (NN dort im Mittel 17 €/MWh zu tief) und läuft nach. Sie verschiebt die Novemberprognosen um etwa 25 €/MWh nach oben. Ohne sie wäre der RMSE 4 % besser, aber nur an der Hälfte der Tage. Die Korrektur korreliert nicht mit der tatsächlichen Änderung zum Niveau d-3 (r = −0,09).
- Befund 2, Hauptursache: Persistenz. Die Prognose folgt dem Niveau d-3 mit Steigung 0,74–0,79, der tatsächliche Preis nur mit 0,20 (starke Rückkehr nach Spitzen). Beispiel 12.11.: Niveau d-3 346, tatsächlich 199, NN ohne Korrektur 321, RMSE pro Tag 124. Das NN schreibt Preisspitzen über das Niveau fort.
- Keine Modelländerung (gesehene Testtage). Die Einreichung nutzt das Ensemble, in dem SQRA diesen Effekt dämpft.

### 8.6 Offen

- Logger täglich laufen lassen, danach vorläufig gegen final vergleichen und gegebenenfalls auf Variante (i) umstellen.
- THE-Nutzungsbedingungen und die Indexdefinition manuell im Browser prüfen.
- Das Live-LEAR nutzt Gas automatisch (<code>LEAR_GAS</code>). Die Live-SQRA-Kalibrierung liest seit 04.12. die LEAR-Prognosen aus v2 + Gas (<code>LEAR_BACKTEST_TAG = "v2"</code> in <code>live_cutoff.py</code>). Vorher waren es die v1-Prognosen ohne Gas, das hätte Kalibrierung und Prognose vermischt. Weicht das Gas-Flag des Backtests von <code>LEAR_GAS</code> ab, bricht der Lauf ab. Der Probelauf <code>live_cutoff --no-submit</code> mit Gas steht aus.
- CO₂ ist zurückgestellt (Host <code>api.eex-group.com</code> nicht freigegeben).

## 9. Live-Betrieb D-3 auf der KIT-VM (Stand 04.12.2026)

### Ablauf und Entscheidungen

| Zeit (Berlin) | Task | Inhalt |
| --- | --- | --- |
| 02:00 | train (<code>run_cutoff.ps1 -Prefit</code>) | Preise + Gas holen, SQRA-Historie ergänzen, LEAR (96 Slots × 56/112/364 Tage) und Punkt-/Quantil-NN (5 Seeds) für den Zieltag schätzen, Modelle in <code>data/models/</code> speichern |
| 11:30 (ab 09.12.: 11:20, D-2 11:10/11:40, D-3-Wiederholung 11:50; `pipeline/operational/schedule.py`, `umsetzung_d1.md` 7.4) | main (<code>-Submit</code>) | IFS 00 UTC + Gas holen, Merkmalszeile des Zieltags, Prognose mit gespeicherten Modellen, SQRA, Ensemble, Einreichung auf 3 Accounts (Ensemble, SQRA, NN), Push nach <code>main</code> |
| 11:45 | retry (<code>-Retry</code>, seit 05.12.) | läuft nur, wenn der Hauptlauf nicht alles eingereicht hat (wartet auf einen laufenden Hauptlauf, dann <code>--check-done</code>); holt nur Fehlendes nach (Marker verhindern Doppel-Einreichung) |

- <b>Nachts trainieren, am Cut-off vorhersagen (Teja 04.12.).</b> Begründung: Alle Trainingszeilen enden bei D−lead und sind am Vorabend bekannt; neu am Cut-off ist nur die Zieltagszeile. Für D-1 (stündliche Cut-offs, MaxBex 09:51 → 09:57) ist Training am Cut-off auf 2 VM-Kernen nicht machbar (LEAR ca. 15 min je Cut-off).
- <b>Exaktheit:</b> <code>tests/test_prefit.py</code> (LEAR 56 + beide NN, 04.12.) bestanden; gespeichertes vs. direkt geschätztes LEAR 112 für 07.12.: max. Differenz 0,0. Ein Modell wird nur genutzt, wenn der Fingerprint seiner Trainingszeilen unverändert ist, sonst Training am Cut-off (Flag).
- <b>Kein Abgabepuffer (Teja 04.12.):</b> Die 10-min-Regel gilt nur für die Verfügbarkeit der Eingangsdaten, nicht für den Upload.
- <b>VM geteilt:</b> höchstens 2 Kerne (<code>-Jobs 2</code>), BLAS/torch einthreadig.

### Messungen

- Datenverfügbarkeit (n = 60 Läufe, Zeitstempel der Downloads): IFS HRES 00 UTC ab ca. 08:35 Berlin, IFS-ENS ab ca. 09:00 (max. 09:10). Ausreißer 01.12.: HRES erst 12:23.
- Laufzeit VM-Probelauf 04.12. (alles am Cut-off): 1 363 s (LEAR 885 s, Merkmale 364 s ohne Cache, NN 52 s). Mit Nachttraining (Cloud-Nachspiel): Nacht 11 min, Prognoselauf 1 min 50 s.
- Maschinenabhängigkeit: LEAR Cloud vs. VM für 07.12. bis 12,2 €/MWh in einem Slot (2 von 96 Slots > 1 €/MWh), SQRA-Median max. 1,6 €/MWh. Ursache numerisch (fast kollineare Merkmale, LARS-Pfad); live zählt nur die VM.

### Behobene Fehler (04.12.)

- Preisabruf überschrieb die SDAC-Historie mit 11 Tagen → Merkmalstabelle nur 7 Tage. Jetzt Zusammenführen (<code>fetch_entsoe_prices.py</code>, <code>--replace</code> für das alte Verhalten).
- Wetter-Cache je IFS-Lauf (<code>data/features/weather_lead<L>.parquet</code>): Merkmalsbau D-3 103 s → 1,9 s, Tabelle identisch (<code>assert_frame_equal</code>).
- Gesundheitscheck: Strukturtests lesen den Merkmals-Cache ohne Frischeprüfung (sonst täglich rot). Protokoll startet nach <code>git pull</code>.
- sklearn-ConvergenceWarnings von LEAR werden gezählt statt ausgegeben (Kollinearität, Early Stop bei sehr kleinem α).

### Offen

- Rückfall ohne Wetter / anderer IFS-Spiegel bei verspätetem Lauf (wie 01.12.) noch nicht gebaut.
- <s>Quantil-NN stoppt live nach 1–2 Epochen</s> geprüft 04.12.: im Backtest der Live-Konfiguration (trend + gas) ebenso, Median der besten Epoche 3 (Test 01.09.–30.11., n = 91; 21 % der Fits ≤ 2), 7 auf den Tuningtagen (n = 88); Ende November 2–3. Kein Zusammenhang mit dem Pinball pro Tag (Spearman −0,01, p = 0,95, n = 91; Tuning 0,04, p = 0,70). Live-Verhalten konsistent mit dem bewerteten Backtest, keine Änderung. Deutung (nicht getestet): die Holdout-Wochen (letzte 28 Tage) liegen auf höherem Preisniveau als der Rest des Fensters, weitere Epochen passen das alte Niveau an; die Intervallbreite trägt dann vor allem die CQR-Korrektur.
- Abgleich vorläufiger vs. finaler Gasindex (Logger läuft).

## 10. D-2: EXAA-Lag und Umsetzung (Stand 05.12.2026)

### 10.1 Informationsstand D-2

| Baustein | D-3 | D-2 |
| --- | --- | --- |
| Wetter | IFS + IFS-ENS 00 UTC von D-3 | IFS + IFS-ENS 00 UTC von D-2 |
| SDAC-Preis-Lags | d-3, d-7 | d-2, d-3, d-7 |
| EXAA | – | Preis des Liefertags D-1 je MTU (<code>exaa_lag1</code>) |
| Wochenlast, Gas, Kalender | ja | ja |

- <b>Leckregel EXAA:</b> Die EXAA-Auktion für den Liefertag D-1 findet an D-2 um 10:15 statt, also vor dem Cut-off D-2 12:00. Im Test geprüft: Für jeden EXAA-Lag k gilt, dass der Auktionstag D-k-1 nicht nach dem Run-Tag D-lead liegt (<code>tests/test_features_exaa.py</code>).
- <b>Einschränkung:</b> Wann ENTSO-E das EXAA-Ergebnis veröffentlicht, ist nicht gemessen (Annahme Teja). Jeder Live-Lauf protokolliert deshalb Abrufzeit und Vollständigkeit von EXAA(R+1).
- <b>EXAA-Daten:</b> <code>data/training/entsoe/day_ahead_prices_DE_LU_exaa.csv</code>, 20.09.2025–02.12.2026, 439 Liefertage, alle vollständig (92/96/100 MTU).

### 10.2 Umsetzung ohne Rückwirkung auf D-3

- EXAA steckt in einem eigenen Modul <code>pipeline/features/exaa.py</code>, das auf <code>build_features</code> aufsetzt. <code>build.py</code> bleibt bewusst unverändert: Seine Prüfsumme ist Schlüssel des Wetter-Caches, jede Änderung würde den Wetter-Cache von D-3 und D-2 verwerfen.
- Geprüft:
  - SHA-256 von <code>build.py</code> und <code>solar.py</code> vor und nach der Änderung gleich.
  - D-3-Merkmalstabelle bitgleich (<code>DataFrame.equals</code>).
  - LEAR-Matrix D-3 unverändert mit 992 Spalten.
  - Kompakte NN-Merkmale D-3 bitgleich mit dem alten Code (Standard- und Live-Konfiguration).
- <b>LEAR:</b> <code>exaa_d1_mtu_1..96</code>, Skalierung robust + asinh wie die Preis-Lags (wie in Eisers EXAA-Variante). Insgesamt 1 184 Spalten (992 + Lag d-2 + EXAA). Kein Tagesmittel, weil es eine Linearkombination der 96 Spalten wäre.
- <b>NN:</b> <code>exaa_lag1</code> und dessen Tagesmittel als preisartige Merkmale, also relativ zum Niveau. 39 Merkmale (37 ohne EXAA).
- <b>Nachttraining = Training am Cut-off</b> für D-2 bestätigt (<code>tests/test_prefit.py</code>: LEAR 56 sowie Punkt- und Quantil-NN, Zieltag 03.12.).

### 10.3 Entscheidungen (Teja 04.12.2026)

- <b>NN-Konfiguration:</b> D-3 wird übernommen, ohne eigene Abstimmung. Die Werte sind fest eingetragen in <code>reports/nn_tuning/D-2.json</code> (Quantil: Niveau, CQR, trend + gas) und <code>D-2_point.json</code>. Begründung: kein zweiter Freiheitsgrad auf denselben Tuningtagen, und kein ganzer Tag Rechenzeit vor dem Live-Start.
- <b>Vorab festgelegte Variante:</b> <code>Config(level="exaa")</code>, also Niveau = EXAA-Tagesmittel D-1 statt SDAC-Tagesmittel D-2. Übernahme nur bei mindestens 2 % besserem Wert auf den Tuningtagen 05.06.–31.08.2026.
- <b>LEAR-Backtest D-2 nur für die SQRA-Kalibrierung</b> (letzte 60 Tage: 07.10.–03.12. in der Cloud, 04./05.12. füllt der Live-Lauf auf). Folge: kein LEAR-Test über 01.09.–30.11. und keine LEAR-Ablation.
- <b>Testauswertung D-2:</b> Vorab festgelegt sind nur die NN-Vergleiche mit gegen ohne EXAA (Punkt-NN mit RMSE pro Tag, Quantil-NN mit Pinball pro Tag), GW-Test zweiseitig, Holm über 2 Vergleiche.
- <b>Rückfall live:</b> Fehlt EXAA(D-1), läuft nur das NN ohne EXAA, ohne SQRA und ohne Ensemble, mit Flag im Log. Geprüft: Das NN rechnet ohne EXAA-Spalten für den Zieltag 04.12., für den EXAA vom 03.12. noch fehlt.
- <b>Live ab ca. 10.12.</b> auf der VM, direkt nach D-3 im selben Task (noch nicht umgesetzt).

### 10.3b NN-Varianten D-2 (04.12.2026)

<b>Vorgehen.</b> Liste und Regel wurden vor allen Ergebnissen festgelegt und committet (<code>ed4dee5</code>, <code>scripts/analysis/nn_d2_variants.py</code>). Die Läufe liefen auf dem Mac, das Ergebnis steht in <code>reports/nn_tuning/D-2_variants.json</code>.

- <b>Basis V0:</b> D-3-Live-Konfiguration + EXAA.
- <b>Varianten:</b> V1 ohne EXAA (Ablation, wird nie übernommen), V2 Niveau = EXAA-Tagesmittel D-1, V3 EXAA nur je MTU.
- <b>Regel wie bei Gas (8.4):</b> Übernahme bei (Tuning ≥ +2 % und Herbst ≥ −2 %) oder (Herbst ≥ +2 % und Tuning ≥ −2 %).
- <b>Zeiträume:</b> Tuning 05.06.–31.08. (n = 88), Herbst 01.09.–30.11. (n = 91, gesehen, explorativ).
- <b>Tests:</b> GW zweiseitig gegen V0, beim Punkt-NN auf dem Tages-MSE; Holm über 3 Vergleiche.

<b>Punkt-NN (RMSE pro Tag)</b>

| Variante | Tuning | Gewinn | Herbst | Gewinn | GW p (Herbst) |
| --- | --- | --- | --- | --- | --- |
| V0 Basis | 26,53 | – | 41,67 | – | – |
| V1 ohne EXAA | 26,83 | −1,1 % | 45,23 | −8,5 % | 0,050 (Holm 0,15) |
| V2 Niveau EXAA | 27,14 | −2,3 % | 41,68 | −0,0 % | 0,62 |
| V3 EXAA je MTU | 26,41 | +0,5 % | 42,08 | −1,0 % | 1,0 |

→ Keine Variante zulässig, V0 bleibt.

<b>Quantil-NN (Pinball pro Tag; Überdeckung und Breite im Herbst)</b>

| Variante | Tuning | Gewinn | Herbst | Gewinn | GW p (Herbst) | Überdeckung 50/95 % | Breite 50/95 % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V0 Basis | 6,144 | – | 9,332 | – | – | 0,479 / 0,926 | 46,4 / 167,3 |
| V1 ohne EXAA | 6,321 | −2,9 % | 9,724 | −4,2 % | 0,52 | 0,474 / 0,928 | 46,4 / 173,9 |
| V2 Niveau EXAA | 6,240 | −1,6 % | 8,962 | +4,0 % | 0,75 | 0,472 / 0,935 | 47,4 / 157,1 |
| V3 EXAA je MTU | 6,119 | +0,4 % | 9,243 | +1,0 % | 1,0 | 0,468 / 0,929 | 45,2 / 168,4 |

→ V2 ist zulässig (Herbst +4,0 %, Tuning −1,6 % ≥ −2 %) und läuft live: <code>live_config</code> in <code>reports/nn_tuning/D-2.json</code>. Die 95-%-Überdeckung ist höher bei schmalerem 95-%-Intervall, der Gewinn kommt also nicht aus Unterdeckung. Einschränkungen: Der Gewinn ist nicht signifikant (p = 0,75) und hängt am gesehenen Herbst. Im Rückfall ohne EXAA fällt das Niveau auf das SDAC-Tagesmittel D-2 zurück, das entspricht V1.

<b>Ablation EXAA (Hypothese A, D-2):</b> Ohne EXAA wird es in allen vier Vergleichen schlechter: Punkt Tuning −1,1 %, Herbst −8,5 %; Quantil Tuning −2,9 %, Herbst −4,2 %. Nach Holm ist kein Vergleich signifikant. Am deutlichsten ist das Punkt-NN im Herbst (p = 0,050 roh).

<b>D-2 gegen D-3, gleiche NN-Konfiguration, beschreibend.</b> Es ist keine Ein-Informations-Ablation, weil sich Wetterlauf, Lag d-2 und EXAA unterscheiden. Referenzen D-3: <code>point/gas_test/start</code> und <code>gas_test/G1_gas</code> (= D-3 live).

| Modell | Zeitraum | D-3 | D-2 (V0) | Gewinn D-2 | GW p |
| --- | --- | --- | --- | --- | --- |
| Punkt-NN (RMSE/Tag) | Tuning | 29,34 | 26,53 | +9,6 % | 0,11 |
| Punkt-NN (RMSE/Tag) | Herbst | 48,31 | 41,67 | +13,7 % | 0,013 |
| Quantil-NN (Pinball/Tag) | Tuning | 6,962 | 6,144 | +11,8 % | 0,006 |
| Quantil-NN (Pinball/Tag) | Herbst | 11,171 | 9,332 | +16,5 % | 0,005 |

### 10.3c Abbildungen und Sensitivität (04.12.2026)

Skript <code>scripts/analysis/plot_d2_variants.py</code>, Ablage <code>reports/nn_tuning/d2_variants/</code> (Auswahl in <code>selection.json</code>). Auswahlregel: „wichtigste“ Wochen und Tage sind die mit der größten Differenz der Tagesverluste zwischen den Varianten.

- <b>EXAA-Effekt (Punkt-NN):</b> RMSE ohne EXAA minus RMSE mit EXAA, also V1 − V0.
- <b>V2 gegen V0 (Quantil-NN):</b> Pinball von V0 minus Pinball von V2.

<image source="notion-file-block://42c79174-e0aa-8147-9d1b-caf316d4b76a/86b17fa0-c3b1-4a3a-9d86-376f73464b11?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_weekly.svg">
Abb. D2-1: Wochenmittel des Tagesverlusts je Variante und D-3 mit gleicher Konfiguration (Wochen mit mindestens 4 Tagen, n = 25). Grau hinterlegt: Herbst (gesehen).
</image>

<image source="notion-file-block://42c79174-e0aa-819d-aaae-e3989f18a4e7/bc160562-2746-455e-950c-7d3096cd7ea3?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_weeks_exaa.svg">
Abb. D2-2: Punkt-NN, Viertelstundenpreise. Die 2 Wochen, in denen EXAA am meisten hilft (ab 09.11.: RMSE/Tag 64,5 gegen 74,1 ohne EXAA; ab 02.11.: 25,0 gegen 34,2), und die Woche, in der es am meisten schadet (ab 29.06.: 37,2 gegen 34,8).
</image>

<image source="notion-file-block://42c79174-e0aa-818c-910b-e980361186fa/e3f5885c-cba6-415f-a697-5e93c16b09a3?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_days_exaa.svg">
Abb. D2-3: Punkt-NN, Tage mit dem größten EXAA-Effekt; gestrichelt der Input EXAA D-1. Am meisten hilft EXAA am 29.10. und 13.11., am meisten schadet es am 26.11. und 07.10.
</image>

<image source="notion-file-block://42c79174-e0aa-817c-b004-fa955e37ec32/2e16149a-5824-4e9e-b127-3ccc07d00f24?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_days_quantile.svg">
Abb. D2-4: Quantil-NN, V0 gegen V2 (live) mit Median und 95-%-Band. V2 ist am 25.10. und 10.11. am deutlichsten besser, am 28.08. und 23.06. am deutlichsten schlechter.
</image>

<b>Sensitivität, wichtig für die Live-Entscheidung V2:</b>

- Der Herbstgewinn von V2 (Quantil-NN) von +3,96 % fällt ohne den 25.10.2026 auf +1,48 % (n = 90) und läge damit unter der 2-%-Schwelle.
- Dieser eine Tag liefert 0,24 der 0,37 €/MWh mittleren Pinball-Differenz, also etwa 64 %. Der 25.10. ist der Tag der Zeitumstellung, die Preise lagen um 0 €/MWh. V0 lag dort mit einem Median bis −240 €/MWh deutlich daneben.
- Der EXAA-Effekt beim Punkt-NN ist robust: −8,5 % mit und −7,7 % ohne seinen größten Tag (29.10.).
- Die Übernahme von V2 folgt der vorab festgelegten Regel. Die Sensitivität ist ein Befund und wird berichtet (Entscheidung Teja offen).

### 10.3d November: D-2 gegen D-3 Quantil-NN (beschreibend, 04.12.2026)

Skript <code>scripts/analysis/plot_november_quantiles.py</code> → <code>reports/nn_tuning/d2_variants/november_width.json</code>, n = 30 Tage, gesehen, ohne Modellwahl.

|  | D-3 Quantil-NN (live) | D-2 Quantil-NN V2 | Unterschied |
| --- | --- | --- | --- |
| Breite 95 % (€/MWh) | 209,8 | 155,8 | −25,7 %, an 28 von 30 Tagen enger, gepaarter t-Test p = 8e-9 |
| Breite 50 % (€/MWh) | 56,3 | 45,9 | −18,5 %, an 25 von 30 Tagen enger, p = 2,5e-5 |
| Überdeckung 50 / 95 % | 0,428 / 0,921 | 0,509 / 0,907 | Soll 0,50 / 0,95 |
| Pinball pro Tag | 12,59 | 9,48 | −24,7 % |

- D-2 ist schmaler und trifft beim 50-%-Intervall trotzdem öfter: Das Band liegt besser.
- Einschränkung: Die 95-%-Überdeckung von D-2 liegt mit 0,907 etwa 4 Prozentpunkte unter dem Soll. Spitzen wie am 09.11. (650 €/MWh) liegen außerhalb.

<image source="notion-file-block://42d79174-e0aa-81af-83ee-cc53b8511f12/20eb0d21-2b30-4816-8114-eb657ba20ad2?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_november_width.svg">
Abb. D2-5: November, Tagesmittel der Breite des 95- und 50-%-Intervalls und Pinball pro Tag, D-3 (grau gestrichelt) gegen D-2 (grün).
</image>

### 10.3e Runde 2: Δ Wind (Tuning auf dem Herbst, 04.12.2026)

<b>Entscheidung Teja 04.12.:</b> Die Tuningtage liegen jetzt im Herbst, 01.09.–31.10. (n = 61), mit Kontrolle auf dem November (n = 30). Damit ist der Live-Test 10.12.–10.01. der einzige unabhängige Test. Alle Backtest-Zahlen der gewählten Modelle sind ab jetzt In-Sample. Liste und Regel wurden vor jedem Ergebnis committet (<code>67bc8d9</code>).

- <b>Regel:</b> Eine Variante ist zulässig bei Tuning ≥ +2 % <b>und</b> November ≥ −2 %. Gewählt wird die mit dem größten Tuning-Gewinn.
- <b>Kombination:</b> Sind mehrere Varianten zulässig, folgt ein Kombinationslauf.
- <b>Basis:</b> die bisherigen Live-Konfigurationen, Punkt V0 und Quantil V2.
- <b>Skript:</b> <code>scripts/analysis/nn_d2_round2.py</code> → <code>reports/nn_tuning/D-2_round2.json</code>. Gerechnet wurde auf dem Mac.

<b>Diagnose vorab</b> (D-2, Herbst, n = 91, beschreibend):

- 63 % des Punkt-MSE entfallen auf den Fehler im Tagesniveau, im Sommer nur 24 %.
- Dieser Niveaufehler korreliert mit der Wind-Änderung von D gegenüber dem Ankertag D-1, r = −0,38. Im Sommer sind es nur −0,09.
- Die tatsächliche Niveauänderung (Ist D minus EXAA D-1) hängt im Herbst stark an der Wind-Änderung (r = −0,65). Diese Information hatte das NN bisher aber nicht, denn es sah nur den Wind von D.
- Der Bias wechselt jeden Monat das Vorzeichen (Sep −8,9, Okt +10,1, Nov −8,7).
- Beim Quantil-NN folgt die Bandbreite kaum der Schwierigkeit eines Tages (r = 0,09).

<b>Neues Merkmal</b> <code>Config(dwind=True)</code>:

- Windmittel Land (c5) bzw. Offshore des Liefertags minus das des Vortags, gebildet in <code>pipeline/nn/features.py</code>.
- Kein Datenleck: Die Zeile von D-1 trägt die Wetterprognose ihres eigenen, älteren Laufs.

| Punkt-NN (RMSE pro Tag) | Tuning Sep–Okt | GW p (Holm) | November | GW p |
| --- | --- | --- | --- | --- |
| Basis | 41,84 | – | 41,33 | – |
| P1 ohne Bias-Shift | +1,2 % | 0,67 | +0,3 % | 1,0 |
| P2 weight\_decay 1e-4, dropout 0 | −0,6 % | 1,0 | −2,7 % | 1,0 |
| P3 half\_life 60 | −2,1 % | 1,0 | −3,8 % | 1,0 |
| <b>P4 Δ Wind</b> | <b>37,48 (+10,4 %)</b> | <b>0,020</b> | <b>39,65 (+4,1 %)</b> | 0,52 |
| P5 10 Seeds | +0,6 % | 1,0 | +2,0 % | 0,32 |

| Quantil-NN (Pinball pro Tag) | Tuning | Überdeckung 50/95 % | November | Überdeckung 50/95 % |
| --- | --- | --- | --- | --- |
| Basis (V2) | 8,71 | 0,454 / 0,949 | 9,48 | 0,509 / 0,907 |
| Q1 ohne CQR | −2,5 % | 0,335 / 0,865 | −2,4 % | 0,378 / 0,844 |
| Q2 half\_life 60 | −7,3 % | 0,438 / 0,935 | −8,5 % | 0,452 / 0,901 |
| <b>Q3 Δ Wind</b> | <b>8,20 (+5,9 %)</b>, Holm p = 0,15 | 0,483 / 0,949 | <b>9,01 (+4,9 %)</b> | 0,458 / 0,909 |
| Q4 10 Seeds | +0,5 % | 0,458 / 0,947 | −0,3 % | 0,498 / 0,914 |

- <b>Übernommen live:</b> P4 und Q3. Sie sind jeweils die einzige zulässige Variante, ein Kombinationslauf entfällt deshalb. Festgehalten in <code>reports/nn_tuning/D-2.json</code> und <code>D-2_point.json</code> unter <code>live_config</code>.
- <b>Live-Rückfall:</b> Fehlt Δ Wind am Zieltag, läuft das Modell ohne Δ Wind (<code>pipeline.nn.live.without_dwind</code>, Flag im Log).
- <b>Nicht übernommen:</b> Seeds, half\_life und weniger Regularisierung bringen nichts. Ohne CQR bricht die Überdeckung ein, CQR bleibt also nötig.
- <b>Wirkung auf die Ursache:</b> Die Korrelation des Niveaufehlers mit Δ Wind sinkt von −0,37 auf −0,18, die Steigung von −9,0 auf −3,9 €/MWh je m/s (n = 91). Der Rest liegt auf dem Niveau von LEAR 364 (−0,18).

<image source="notion-file-block://42d79174-e0aa-8161-9df3-c055f5b60db0/25b4ebf1-468d-4107-8bc2-a2f79edb9f66?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_dwind_weekly.svg">
Abb. D2-6: Wochenmittel der Tagesverluste ohne (blau) und mit Δ Wind (grün), Punkt- und Quantil-NN. Grau hinterlegt: Kontrolle November. Der letzte Punkt (30.11.) ist ein einzelner Tag.
</image>

<image source="notion-file-block://42d79174-e0aa-811f-9166-f28e9f913f10/3813df62-76a2-49e9-8dfe-eabc9e2abb12?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_dwind_scatter.svg">
Abb. D2-7: Niveaufehler des Punkt-NN (Tagesmittel Ist − Prognose) gegen die Wind-Änderung Land zum Vortag, Herbst, n = 91.
</image>

<image source="notion-file-block://42d79174-e0aa-818b-a822-e80f985df865/990816e5-184c-4029-94dd-d088a98f8ee6?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_dwind_days.svg">
Abb. D2-8: Die 2 Tage mit dem größten Gewinn durch Δ Wind (14.11.: RMSE 39,6 → 9,5; 12.11.: 119,4 → 90,6) und die 2 mit dem größten Verlust (23.09.: 41,9 → 70,5; 16.11.: 27,0 → 46,6), mit dem 95-%-Band von Q3.
</image>

### 10.3f LEAR D-2 bekommt Δ Wind (Fairness, Teja 04.12.2026)

- <b>Begründung:</b> Δ Wind ist zusätzliche Information, nämlich die Wetterprognose für D-1. Nach der Fairness-Regel „gleicher Input je Cut-off“ bekommt LEAR sie ebenfalls. Das hat Vorrang vor „an LEAR sonst nichts ändern“.
- <b>Erwartung:</b> nur kleiner Effekt. Der Niveaufehler von LEAR 364 korreliert schon ohne Δ Wind nur mit r = −0,18 mit der Wind-Änderung (LEAR 112: −0,10; NN ohne Δ Wind: −0,38). LEAR hat kein Niveau-Ziel und verankert sich deshalb schwächer am Vortag.
- <b>Umsetzung:</b> zwei Tagesspalten <code>dwind_land</code> und <code>dwind_off</code>, mit derselben Formel wie beim NN (Test: identische Werte). Gesteuert über <code>cutoff_backtest.LEAR_DWIND = {"D-2"}</code>; damit 1 186 Spalten. D-3 bleibt unverändert bei 992 Spalten.
- <b>Backtest:</b> <code>results/cutoff_backtest/D-2/v3</code> (07.10.–03.12., 58 Tage, Cloud, Nacht 04./05.12.) dient der SQRA-Kalibrierung. Live liest D-2 <code>v3</code> (<code>LEAR_BACKTEST_TAG</code>) und bricht ab, wenn das <code>dwind</code>-Flag im Backtest nicht passt. D-2 <code>v2</code> ohne Δ Wind bleibt als Referenz liegen.
- <b>Ergebnis v3</b> (05.12., 01:43): alle 3 Fenster über 58 Tage × 96 Slots vollständig, ohne fehlende Werte; <code>gas</code> und <code>dwind</code> = true, X 421 × 1 186. Laufzeit in der Cloud mit 4 Prozessen: Fenster 364 89 min (Median 357 CPU-s je Tag), Fenster 112 15 min (60 CPU-s je Tag), Fenster 56 kürzer. RMSE pro Tag 07.10.–03.12. (n = 58, beschreibend) v3 gegen v2: Fenster 56 50,23 gegen 50,21, Fenster 112 47,23 gegen 47,93, Fenster 364 40,77 gegen 40,75. Δ Wind ändert LEAR also kaum, wie erwartet (siehe Korrelationen oben). Auf <code>main</code> seit <code>9945c8b</code>.

### 10.3g D-2: LEAR gegen NN (beschreibend, 05.12.2026)

<b>Frage:</b> Ist bei D-2 LEAR oder das NN besser, und lohnt das Mittel aus beiden? Verglichen werden Punktprognosen auf denselben Tagen: Punkt-NN live (P4, Δ Wind), LEAR 364 (v3), LEAR 112 und das Mittel NN + LEAR 364.

- <b>Einschränkung Herbst:</b> Das Punkt-NN wurde auf 01.09.–31.10. abgestimmt (Runde 2), seine Oktoberzahlen sind In-Sample. LEAR ist nicht abgestimmt.
- <b>Einschränkung Live-Modell:</b> Live wird nicht LEAR 364 eingereicht, sondern der SQRA-Median bzw. das Mittel NN + SQRA-Median. Der D-2-SQRA lässt sich hier nicht nachrechnen (60 LEAR-Kalibriertage fehlen vor 07.10.). „NN + LEAR 364“ ist ein Ersatz.
- <b>Sommer:</b> Die Sommerläufe (05.06.–31.08., Mac 05.12., <code>scripts/analysis/run_d2_summer.sh</code>) waren nicht Teil der Auswahl in Runde 2. Die Grundkonfiguration des NN stammt aber aus der D-3-Abstimmung auf diesen Tagen.

| RMSE pro Tag (€/MWh) | Herbst 07.10.–30.11. (n = 55) | Bias Herbst | Sommer 05.06.–31.08. (n = 88) |
| --- | --- | --- | --- |
| <b>NN + LEAR 364 (Mittel)</b> | <b>33,37</b> | +8,2 | <b>25,37</b> |
| LEAR 364 | 36,96 | +15,1 | 28,26 |
| Punkt-NN live (P4) | 38,71 | +1,4 | 26,25 |
| LEAR 112 | 42,90 | – | – |

| Vergleich (GW zweiseitig auf Tages-MSE) | Herbst p | Anteil Tage besser | Sommer p | Anteil Tage besser |
| --- | --- | --- | --- | --- |
| NN gegen LEAR 364 | 1,0 | 53 % NN | 0,215 | 53 % NN |
| Mittel gegen LEAR 364 | 0,147 | 62 % Mittel | <b>0,011</b> | 70 % Mittel |
| Mittel gegen NN | 0,072 | 69 % Mittel | 1,0 | 58 % Mittel |

- <b>Befund:</b> NN und LEAR sind gleich gut, ein Unterschied ist in keiner Jahreszeit nachweisbar. Ihre Tagesfehler hängen nur schwach zusammen; das Mittel ist deshalb in beiden Perioden am besten, im Sommer signifikant besser als LEAR.
- <b>Bias:</b> LEAR liegt im Herbst 15 €/MWh zu tief, vor allem 31.10.–07.11. (20–45 €/MWh) und tagsüber 11–16 Uhr. Das NN hat fast keinen Bias.
- <b>Folgerung:</b> Das Ensemble bleibt die Einreichung (bestätigt die Entscheidung P1 bei D-3).
- <b>Skript:</b> <code>scripts/analysis/plot_d2_lear_vs_nn.py</code> → <code>reports/nn_tuning/d2_lear_vs_nn/</code> (Herbst); Sommertests in <code>reports/d2_error_anatomy/summary.json</code> (<code>_tests</code>).

<image source="notion-file-block://42d79174-e0aa-8198-a2bd-c00c83a4276b/da944e7d-8a99-4620-bf04-d35f116381c7?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_lear_vs_nn_weekly.svg">
Abb. D2-9: Wochenmittel von RMSE und Bias pro Tag, D-2, Herbst 07.10.–30.11. (n = 55, Wochen mit ≥ 4 Tagen).
</image>

<image source="notion-file-block://42d79174-e0aa-8163-a324-d5b027d02ba8/547a2e7a-4419-467f-aa5d-2bd1005843e1?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_prices_daily.svg">
Abb. D2-10: Tagesmittel des Ist-Preises (schwarz) und der Prognosen, D-2, Herbst. Große Fehler entstehen bei Niveausprüngen (26.–29.10. Anstieg, 12.–14.11. Abfall).
</image>

### 10.3h Fehleranalyse D-2: Woher kommt der RMSE? (05.12.2026)

<b>Zerlegung</b> (exakt, je Tag): MSE = Niveau² + (σ\_Ist − σ\_Prognose)² + 2 σ\_Ist σ\_Prognose (1 − ρ), also Tagesniveau, Amplitude (Spitzen/Täler) und Form/Timing. Anteile an der Summe des quadratischen Fehlers:

| Modell | Niveau | Amplitude | Form | SSE in Top-10-%-Slots | SSE schlechteste 10 % Tage |
| --- | --- | --- | --- | --- | --- |
| Herbst NN live (P4) | <b>65 %</b> | 17 % | 18 % | 20 % | 32 % |
| Herbst LEAR 364 | <b>60 %</b> | 14 % | 26 % | 20 % | 41 % |
| Herbst Mittel | <b>65 %</b> | 14 % | 21 % | 19 % | 33 % |
| Sommer NN live (P4) | 24 % | <b>42 %</b> | 34 % | 46 % | 48 % |
| Sommer LEAR 364 | 21 % | <b>44 %</b> | 35 % | 44 % | 59 % |
| Sommer Mittel | 21 % | <b>45 %</b> | 34 % | 48 % | 55 % |

<b>1. Herbst: Tagesniveau, aber keine systematische Unterreaktion.</b>

- Die Steigung „Prognose auf Ist“ der Niveauänderung gegenüber dem Anker EXAA(D-1) liegt bei 0,59 (NN) bzw. 0,69 (LEAR). Das ist bei jeder MSE-optimalen Prognose \< 1 und daher kein Beleg für Unterreaktion.
- Der richtige Test ist die Mincer-Zarnowitz-Steigung „Ist auf Prognose“: NN 0,98 (p(=1) = 0,89), LEAR 1,03 (p = 0,70), R² 0,58 bzw. 0,72. Prognostizierte Niveauänderungen treten im Mittel in voller Höhe ein.
- 12 Merkmale geprüft (Wind, Δ Wind, Strahlung, Temperatur, Gas, ENS-Streuung, Wochentag, Wochenlast): außer Δ Gas 7 Tage (r = +0,27 bis +0,31, p = 0,02–0,04, alle Modelle) korreliert keines mit \|r\| > 0,25 mit dem Niveaufehler. Δ Wind wirkt bereits (NN: −0,38 → −0,17).
- <b>Deutung:</b> Der Restfehler ist mit dem Informationsstand von D-2 kaum erklärbar. Zwischen D-2 12:00 und Lieferung ändern sich Wind- und Solarprognosen, Ausfälle und der SDAC-Preis von D-1. Das stützt die Logik von Hypothese A (Information kommt erst bei D-1). Nicht kausal getestet.

<b>2. Spitzen: NN glättet, LEAR übertreibt, das Mittel trifft.</b>

| Herbst | Spitzenhöhe Prognose/Ist (Median) | MZ-Steigung Tagesform | mittlerer Fehler Top-10-%-Slots |
| --- | --- | --- | --- |
| NN live | 0,78 | 1,07 | +22,3 €/MWh |
| LEAR 364 | 1,19 | 0,80 | +12,7 €/MWh |
| Mittel | 0,96 | 0,99 | +17,5 €/MWh |

- Größter Fehler im Herbst bei 17–18 Uhr (RMSE NN 60 bzw. 54, LEAR 58 bzw. 52).
- LEAR-Spitzen schießen über (29.10. bis \~670 €/MWh bei Ist \~490; 11.11. bis \~720 bei Ist \~460), das NN bleibt darunter (09.11.).

<b>3. Sommer: wenige extreme Abendspitzen.</b>

- Fehler konzentriert auf 19–22 Uhr: RMSE NN 51–65, LEAR 57–74. LEAR liegt dort 16–20 €/MWh zu tief, das NN 5–6.
- Drei Tage dominieren: 24.06. (Spitze 539 €/MWh über dem Tagesmittel, Prognose NN 185), 23.06. (440 / 154), 18.06. (405 / 120).
- Keine systematische Dämpfung: Spitzenhöhe im Median 0,94–0,98, MZ-Steigung Tagesform 1,00–1,04. Die Modelle verpassen einzelne Knappheitsspitzen. Ursache (Windflaute nach Solar-Mittag, Ausfälle) ist Vermutung, nicht geprüft.
- Δ Wind wirkt im Sommer kaum: RMSE 26,53 (V0) → 26,25 (P4), −1,1 % (Herbst −10,4 %). Passt zum kleinen Niveauanteil im Sommer.

<b>Folgerung für den Live-Test (Winter):</b> Das Niveau dominiert; Δ Wind und Gas setzen dort an. Die Sommerspitzen sind für 10.12.–10.01. wenig relevant.

- <b>Skript:</b> <code>scripts/analysis/d2_error_anatomy.py</code> → <code>reports/d2_error_anatomy/</code> (<code>summary.json</code>, Abbildungen).

<image source="notion-file-block://42d79174-e0aa-8113-9e8a-d1bd90704f9b/e4fe42ac-96c9-4834-8014-3c0215985bf6?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_error_decomposition.svg">
Abb. D2-11: Anteile von Niveau, Amplitude und Form am quadratischen Fehler, Herbst (n = 55) und Sommer (n = 88).
</image>

<image source="notion-file-block://42d79174-e0aa-8167-b900-fb957bc85ae1/f4a1c1c7-58f6-4ca4-ab90-2fab5c41c024?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_error_reaction.svg">
Abb. D2-12: Niveauänderung gegenüber EXAA(D-1), Prognose gegen Ist, Herbst. Steigung Prognose\~Ist \< 1, Mincer-Zarnowitz-Steigung Ist\~Prognose ≈ 1.
</image>

<image source="notion-file-block://42d79174-e0aa-81ca-8f8f-f3e897218a61/34a646ae-f00f-4b38-9f25-2d04a131232e?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_error_hourly.svg">
Abb. D2-13: RMSE und mittlerer Fehler je Stunde, Herbst.
</image>

### 10.3i Gas im Punkt-NN D-2 (05.12.2026)

- <b>Anlass:</b> Fehleranalyse 10.3h, Niveaufehler korreliert bei allen Modellen mit der 7-Tage-Gasänderung; das Punkt-NN hatte kein Gas.
- <b>Vorab festgelegt</b> (Commit <code>f5407ef</code>, vor jedem Lauf): Basis Live-Punkt-NN (P4), G1 <code>gas="level"</code>, G2 <code>gas="level+chg"</code>; Regel wie Runde 2 (Tuning 01.09.–31.10. ≥ +2 % und November ≥ −2 %), GW zweiseitig, Holm über 2.
- <b>Einschränkung:</b> Der Hinweis auf Gas stammt von denselben Herbsttagen, die Auswahl ist nicht unabhängig.

| RMSE pro Tag | Tuning (n = 61) | November (n = 30) |
| --- | --- | --- |
| Basis P4 | 37,48 | 39,65 |
| <b>G1 gas = level</b> | <b>35,53 (+5,2 %)</b> | 39,32 (+0,8 %) |
| G2 gas = level + Änderung | 36,64 (+2,2 %) | 39,45 (+0,5 %) |

- <b>Ergebnis:</b> Beide zulässig, G1 mit größerem Tuning-Gewinn → live (<code>live_config</code> in <code>reports/nn_tuning/D-2_point.json</code>, auf <code>main</code> seit <code>731e8e6</code>, wirksam ab Nachttraining 06.12.).
- <b>Nicht signifikant:</b> GW zweiseitig p = 1,0 (einseitig 0,53; zweiseitig = 2 × einseitig, gekappt bei 1); gepaarter t-Test auf Tages-MSE p = 0,25 (Tuning) bzw. 0,68 (November); G1 besser an 61 % bzw. 63 % der Tage. Bei D-3 war Gas im Punkt-NN im Test schlechter (−2,7 %). Entscheidet der Live-Test.
- <b>Live:</b> Fehlt Gas, nimmt das Merkmal den letzten früheren Gastag (max. 3 Tage). Das Nachtmodell wird nur genutzt, wenn Spalten und Konfiguration gleich sind, sonst Training am Cut-off.
- <b>Skript:</b> <code>scripts/analysis/nn_d2_gas_point.py</code> → <code>reports/nn_tuning/D-2_point_gas.json</code>.

### 10.3j Wochenlast: Signal und Logger (05.12.2026)

<b>Offizielle Vorgabe</b> (VO (EU) 543/2013 Art. 6.1.c, Wortlaut nicht im Original gelesen, Hosts aus der Sitzung gesperrt): Wochenlastprognose mit Minimum und Maximum je Tag der Folgewoche, Veröffentlichung jeden Freitag spätestens 2 h vor Day-Ahead-Gate-Closure (≈ 10:00), Überarbeitung bei wesentlicher Änderung (laut ENTSO-E ≥ 10 % je MTU). Day-Ahead-Lastprognose (6.1.b): spätestens 2 h vor Gate Closure, also 10:00 an D-1 (relevant für den Cut-off D-1 10:00: mit 10-min-Regel nicht garantiert).

<b>Signal im Archiv</b> (<code>data/training/entsoe/load_week_DE_LU.csv</code>, Min/Max je Tag, beschreibend):

- <b>Qualität:</b> gegen die Day-Ahead-Lastprognose (n = 421 Tage) Maximum r = 0,89, MAPE 3,5 %; Minimum r = 0,84, MAPE 3,2 %.
- <b>Preise</b> (04.10.25–30.11.26, n = 412): allein erklärt die Wochenlast 8,9 % des Tagespreises und 3,5 % der Spitzenhöhe. Zusätzlich zu Kalender, Monat, Wetter und Gas: R² 0,880 → 0,880 (F-Test p = 0,99) bzw. 0,381 → 0,383 (p = 0,72). Ihr Inhalt steckt in Wochentag, Monat und Temperatur.
- <b>Modellfehler:</b> kein Zusammenhang mit dem Niveaufehler (alle p > 0,06). Spitzenfehler NN live (Herbst, n = 55): 4 Wochenlast-Merkmale erklären 24 % (F-Test p = 0,007); Treiber Änderung des Minimums gegenüber dem Vortag r = +0,44 (p = 0,0009), nach Herausrechnen des Wochentags r = 0,39 (p = 0,003). Spitzenfehler NN Montag +38, Dienstag +54, Freitag bis Sonntag 2–7 €/MWh. LEAR schwächer (r = 0,25 nach Wochentag, p = 0,06), Sommer kein Zusammenhang.
- <b>Einschränkungen:</b> 56 Tests (7 Merkmale × 2 Fehler × 4 Modelle), bester p nach Bonferroni ≈ 0,05. Das Archiv enthält die letzte Fassung jeder Prognose; Revisionen nach dem Cut-off würden den Zusammenhang überschätzen.
- <b>Bewertung:</b> Hinweis für die Winterspitzen des NN, nicht für das Niveau.
- <b>Skript:</b> <code>scripts/analysis/d2_week_load_signal.py</code> → <code>reports/d2_week_load/</code>.

<b>Logger</b> (<code>scripts/data/log_week_load.py</code>, VM alle 30 min um :07/:37, <code>scripts/live/register_logger.ps1</code>, seit 05.12. registriert):

- Fragt die Wochenlast für Liefertage heute−1 bis heute+10 ab und schreibt nach <code>data/training/entsoe/week_load_log/</code>: <code>polls.csv</code> (je Abfrage Status, revisionNumber, abgedeckte Tage), <code>changes.csv</code> (Erstsichtung und jede Wertänderung je Liefertag und Min/Max).
- <code>--report</code>: Erstsichtung je Liefertag gegen 11:50 an D-3/D-2 und Vergleich erstgesehener Wert gegen Archiv (Leckfrage).
- Offline getestet (<code>tests/test_week_load_logger.py</code>), gegen die echte API erst auf der VM.
- <b>Regel:</b> Erst nach ≥ 1 Woche Log entscheiden, ob die Wochenlast ins NN darf; dann als vorab festgelegte Variante nach der Regel von Runde 2.

<image source="notion-file-block://42d79174-e0aa-81ce-82aa-ef27dbac7a22/ca663b03-6616-49ca-b2b3-b89f74c26bbe?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_week_load_scatter.svg">
Abb. D2-14: Änderung des Wochenlast-Maximums gegenüber dem Vortag gegen Niveau- und Spitzenfehler (oben/unten), NN live und LEAR 364 im Herbst, NN V0 im Sommer.
</image>

### 10.3k Live-Betrieb ab 05.12.2026: erste Einreichungen und Wiederholungslogik

| Lauf | Liefertag | Laufzeit | Modelle | Einreichungen |
| --- | --- | --- | --- | --- |
| D-2 Nachttraining 02:30 | 07.12. | 41 min (einmalig: Wetter-Cache D-2 6 min, 2 SQRA-Tage nachgerechnet 18 min; LEAR 15 min, NN 1 min) | – | – |
| D-2 Haupt 11:00 | 07.12. | 405 s (IFS-Download 177 s, Prognosen laden/prüfen 141 s, Preise + EXAA 65 s) | LEAR 3 Fenster + beide NN aus dem Nachttraining | 6/6 um 11:07:30 (IDs 235840–235845) |
| D-3 Haupt 11:30 | 08.12. | 164 s | ebenso | 6/6 (IDs 235943–235948) |

- EXAA(D-1) bei D-2 um 11:01:51 vollständig abgerufen; SQRA jeweils 60 Kalibriertage, keine Flags.
- <b>Wiederholungslauf nur nach gescheitertem Hauptlauf (Teja 05.12.):</b> <code>run_cutoff.ps1 -Retry</code> wartet, solange der Hauptlauf noch läuft (Sperrdatei, höchstens bis 12:00), und prüft dann <code>live_cutoff --check-done</code>. Haben alle 6 Paare (Ensemble, SQRA, NN × Punkt, Quantil) ihren Bestätigungsmarker, endet er sofort (kein git, kein Log, keine Mail); sonst voller Lauf, der nur Fehlendes einreicht, nie nach 12:00. Test <code>tests/test_retry_check_done.py</code>; auf der VM am 05.12. für D-3 und D-2 neu registriert. Vorher lief die D-2-Wiederholung 11:15 komplett mit (ohne Doppel-Einreichung).
- <code>run_cutoff.ps1</code> zieht mit <code>git pull --rebase --autostash</code>, damit ein gleichzeitig schreibender Logger den Pull nicht blockiert.
- <b>Mail:</b> Am 05.12. kam keine Mail. <code>notify.py</code> läuft nach dem Log und bricht absichtlich nie ab; Prüfung mit <code>notify.py --test</code> auf der VM steht aus.

### 10.3l Schwächen der Live-NNs D-2 und Runde 4 (05.12.2026)

<b>Diagnose</b> (beschreibend, Live-Konfiguration: Punkt G1, Quantil Q3; Herbst 01.09.–30.11., n = 91; <code>scripts/analysis/plot_d2_live_nn.py</code> → <code>reports/d2_live_nn/</code>):

- <b>Spitzen gedämpft:</b> Amplitude Prognose/Ist 0,77; mittleres Tagesmaximum 268,6 vs. 292,6 €/MWh; Bias im obersten Preisdezil +31,1, im untersten −23,6 €/MWh (Ist minus Prognose).
- <b>Niveau:</b> 54 % des Punkt-MSE (Amplitude 24 %, Form 22 %); Mincer-Zarnowitz-Steigung Niveau 0,90 (p = 0,034 für Steigung = 1).
- <b>Wochentag:</b> RMSE pro Tag Montag 44,8, Sonntag 28,7 €/MWh.
- <b>Quantile:</b> Überdeckung 50/95 % 0,475/0,936, im obersten Preisdezil 95 %-Überdeckung 0,921; Breite des 95 %-Intervalls kaum mit dem Niveaufehler korreliert (r = 0,12).
- <b>Schlechteste Tage:</b> 34 % der quadrierten Fehler an den 10 % schlechtesten Tagen (z. B. 14.09.: Maximum 740 vs. 340 €/MWh).

<image source="notion-file-block://42d79174-e0aa-81e0-a078-dd23fa0f255c/e3d49358-389c-4096-a9a0-d71bd0a6233b?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_live_nn_weaknesses.svg">
Abb. D2-15: Schwächen der Live-NNs D-2 im Herbst (a–d: Bias je Preisdezil, Fehler je Stunde, je Wochentag, Quantil-Überdeckung).
</image>

<b>Runde 4: vier Lösungspakete</b> (Liste und Regel vorab committet <code>771df67</code>, vor jedem Lauf; nur Branch <code>claude/happy-curie-4b1a1s</code>, live unverändert):

- Paket 1 Spitzen: Spitzengewichtung im Verlust (w = 1 + 2 · 1\[y ≥ 90-%-Perzentil des Tages\]; PW1/QW1). Ein eigenes Spike-Modell wurde verworfen (13 von 431 Tagen > 500 €/MWh).
- Paket 2 Abend und Spitzen als Merkmal: Abendwind 17–21 Uhr und dessen Änderung zum Vortag (PE1/QE1), plus Tagesmaxima von Preis-Lag und EXAA (PE2/QE2).
- Paket 3 Punkt-Nachkalibrierung auf dem 28-Tage-Holdout: Amplitudenfaktor (PA1), Niveau-Schrumpfung (PL1); Montage: Niveau-Anker = letzter veröffentlichter Werktag (PM1).
- Paket 4 Quantil-Breite: CQR je Stundenblock (Nacht/Morgen/Mittag/Abend; QC1), zusätzlich asymmetrisch je Grenze (QC2).
- <b>Regel:</b> Gewinn ≥ +2 % auf Tuning (01.09.–31.10., n = 61), ≥ −2 % im November (n = 30) und im Sommer (05.06.–31.08., n = 88); Quantil zusätzlich 95 %-Überdeckung ≥ 0,90; GW zweiseitig, Holm. Basen auf dem neu gebauten Merkmals-Cache neu gerechnet (Quantil-Basis dadurch leicht anders als Q3 in 10.3e).

| Punkt: RMSE pro Tag | Tuning | November | Sommer |
| --- | --- | --- | --- |
| Basis (live G1) | 35,53 | 39,32 | 25,08 |
| PE1 Abendwind | −2,0 % | +3,2 % (GW p = 0,65) | +0,3 % |
| PE2 + Tagesmaxima | −2,7 % | +1,5 % | −1,7 % |
| PA1 Amplitude | −1,2 % | −1,0 % | −1,4 % |
| PL1 Niveau-Schrumpfung | −1,9 % | −1,9 % | +0,3 % |
| PW1 Spitzengewicht | −2,1 % | −2,6 % | −0,1 % |
| PM1 Werktags-Anker | −0,2 % | −2,2 % | −1,5 % |

| Quantil: Pinball pro Tag (Überdeckung 95 %) | Tuning | November | Sommer |
| --- | --- | --- | --- |
| Basis (live) | 8,21 (0,948) | 9,03 (0,910) | 5,94 (0,942) |
| QC1 CQR je Block | −0,4 % | +0,1 % | −0,8 % |
| QC2 CQR je Block, asymmetrisch | −4,4 % (0,899) | −1,7 % (0,886) | +0,4 % |
| QE1 Abendwind | −0,4 % | +3,7 % (0,922; GW p = 0,20) | −2,4 % |
| QE2 + Tagesmaxima | +0,3 % | +2,5 % | −3,8 % |
| QW1 Spitzengewicht | 0,0 % | −0,1 % | −1,4 % |

- <b>Ergebnis:</b> Keine Variante zulässig, alle Holm-p ≥ 0,12 → beide D-2-NNs unverändert, kein Kombinationslauf. Optionen bleiben im Code, Standard aus.
- <b>Interpretation:</b> Geschätzte Korrekturfaktoren liegen nahe 1 (Amplitude im Mittel 1,09 Herbst / 1,00 Sommer, Niveau 1,02 / 0,94; <code>fits.csv</code>). Zusammen mit 10.3h: Der Restfehler ist mit den vorhandenen Informationen kaum systematisch korrigierbar; die Dämpfung der Spitzen ist bei MSE-Verlust und unsicherem Niveau die erwartete Reaktion des bedingten Mittelwerts.
- <b>Einschränkungen:</b> Alle drei Zeiträume sind gesehen (In-Sample); Unterschiede überwiegend innerhalb ±4 %, kein Test signifikant. Abendwind (PE1/QE1) nur im November besser: Kandidat für eine spätere Prüfung im Live-Test, nicht übernommen.
- <b>Skript:</b> <code>scripts/analysis/nn_d2_round4.py</code> (<code>run</code>, <code>evaluate</code>) → <code>reports/nn_tuning/D-2_round4.json</code>, Läufe <code>results/nn_backtest/D-2/round4/</code>, <code>…/point/round4/</code>.

### 10.3m Architektur-Experiment D-2 Punkt: Tages-MLP und BiLSTM (06.12.2026)

<b>Frage:</b> Das Slot-MLP schätzt jede der 96 Viertelstunden einzeln. Es sieht nur die eigenen Slot-Werte plus Tagesaggregate, die Prognosen eines Tages entstehen unabhängig. Senkt ein Netz, das den ganzen Liefertag gemeinsam sieht und prognostiziert, den Fehler, vor allem den Profilanteil (Amplitude 0,77, siehe 10.3l)? Anlass: Teja 06.12. („LSTM kann besser mit Zeitreihen umgehen“). Am 02.12./03.12. war ein Vergleich kompakt gegen voller Tagesvektor zunächst geplant (6.2), dann gestrichen (7.3).

<b>Varianten</b> (Liste, Größen und Regel vorab committet, vor jedem Lauf; Branch <code>claude/quirky-cerf-pwizaq</code>, live unverändert). Gleiche 42 Merkmale, Skalierung, MSE-Verlust, 28-Tage-Holdout mit Early Stopping, Neufit, Bias-Shift, Dropout 0,1, Weight Decay 1e-3, 5 Seeds wie die Live-Basis (G1). Anders sind nur das Netz und die Batches (16 Tage statt 512 Viertelstunden):

- <b>DM Tages-MLP</b> (<code>Config(arch="day")</code>): ein Beispiel = ein Liefertag. Slot-Encoder 42 → 16 (ReLU, gleiche Gewichte für alle 96 Slots), verkettet 96 × 16 → 128 (ReLU, Dropout) → 96 Preise.
- <b>BL BiLSTM</b> (<code>Config(arch="bilstm")</code>): über MTU 1 → 96, vorwärts und rückwärts je 64 Einheiten, linearer Kopf je Slot. Leckfrei, weil alle Inputs aller 96 Slots zum Cut-off vorliegen und der Zielpreis nie Input ist.
- <b>Regel</b> wie Runde 4 (Punkt): Gewinn ≥ +2 % im Tuning (01.09.–31.10., n = 61), ≥ −2 % im November (n = 30) und im Sommer; GW zweiseitig auf Tages-MSE, Holm über die 2 Varianten. „Zulässig“ heißt nicht „live“: Ein Wechsel weicht von der Entscheidung vom 02.12. ab (MLP, LSTM nur als Rückfall) und braucht Tejas ausdrückliche Zustimmung.
- Basis auf dem aktuellen Merkmals-Cache neu gerechnet (Tuning 35,59 vs. 35,53 in Runde 4, November 39,32 vs. 39,32). Läufe auf dem Mac, nur Herbst.

| RMSE pro Tag (€/MWh) | Tuning (n = 61) | November (n = 30) |
| --- | --- | --- |
| Basis Slot-MLP (live G1) | 35,59 | 39,32 |
| DM Tages-MLP | 38,56 (−8,3 %, Holm p = 0,23) | 39,12 (+0,5 %, Holm p = 0,68) |
| BL BiLSTM | 35,86 (−0,8 %, Holm p = 1,0) | 38,65 (+1,7 %, Holm p = 1,0) |

<b>Fehlerzerlegung</b> (mittlerer Tages-MSE = Niveau + Amplitude + Form, wie 10.3h):

| (€/MWh)² | Tuning: Niveau / Amplitude / Form | November: Niveau / Amplitude / Form | Amplitude Prognose/Ist (Median, Tuning) | Formkorrelation (Median, Tuning) |
| --- | --- | --- | --- | --- |
| Basis | 759 / 442 / 367 | 1 241 / 321 / 393 | 0,90 | 0,948 |
| DM | 873 / 450 / 487 | 1 138 / 322 / 449 | 0,88 | 0,933 |
| BL | 665 / 508 / 433 | 1 199 / 389 / 394 | 0,81 | 0,933 |

<image source="notion-file-block://42e79174-e0aa-814b-a60c-e07c24ba90dd/0321b627-6fa6-45a1-94bc-2b89b35e11c4?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_point_arch_decomposition.svg">
Abb. D2-16: D-2 Punkt, Fehlerzerlegung je Architektur (Herbst, Tuning und November). Niveau + Amplitude + Form = mittlerer Tages-MSE.
</image>

- <b>Ergebnis:</b> Keine Variante zulässig. Beide verfehlen schon das Tuning-Kriterium (DM −8,3 %, BL −0,8 %), deshalb kann der Sommer die Entscheidung nicht mehr ändern und wurde nicht gerechnet. Das Slot-MLP bleibt, Optionen bleiben im Code, Standard <code>arch="mlp"</code>.
- <b>Gegen die Erwartung:</b> Der gemeinsame Blick auf den Tag verbessert das Profil nicht, sondern verschlechtert es. Der Formfehler steigt im Tuning von 367 auf 487 (DM) bzw. 433 (BL), die Formkorrelation sinkt von 0,948 auf 0,933. Das BiLSTM dämpft die Spitzen stärker (Amplitude 0,81 statt 0,90, Amplitudenfehler 508 statt 442). Das BiLSTM hat in beiden Sätzen kleinere Niveaufehler (665 statt 759, 1 199 statt 1 241), das Tages-MLP nur im November (1 138 statt 1 241, im Tuning 873 statt 759); der Profilzuwachs zehrt das auf.
- <b>Interpretation:</b> (1) Das Niveau ist der größte Fehleranteil (48 % im Tuning, 64 % im November) und hängt an der Information, nicht an der Architektur. (2) Das Tages-MLP hat nur ca. 336 Trainingstage statt ca. 32 000 Viertelstunden; es braucht 19 statt 6 Epochen bis zum Early Stopping (Median). Passt zur Begründung vom 02.12. („wenige Daten sprechen gegen mehr Parameter“). (3) Das Slot-MLP lernt das Tagesprofil über die Slot-Kodierung (sin/cos) und die Slot-Merkmale bereits gut (Formkorrelation 0,95). (4) Kein klarer LSTM-Vorteil, wie bei Lago et al. (2018) (Werte dort ungeprüft).
- <b>Laufzeit</b> (Mac, Median je Fit und Seed, <code>fits.csv</code>): Slot-MLP 1,32 s, Tages-MLP 1,32 s, BiLSTM 18,34 s (14 ×). Für die VM mit 2 Kernen wäre das BiLSTM auch ohne Gewinn ein Nachteil.
- <b>Einschränkungen:</b> Herbst ist gesehen (In-Sample), n = 61 bzw. 30, kein Test signifikant. Nur Punkt D-2, eine vorab festgelegte Netzgröße je Architektur ohne Abstimmung; Quantil-NN und D-3 nicht geprüft. Größere oder anders regularisierte Netze könnten anders abschneiden (nicht untersucht).
- <b>Skript:</b> <code>scripts/analysis/nn_d2_arch.py</code> (<code>run</code>, <code>evaluate</code>) → <code>reports/nn_tuning/D-2_point_arch.json</code>; Abbildung <code>scripts/analysis/plot_d2_arch.py</code> → <code>reports/nn_tuning/d2_arch/</code>; Läufe <code>results/nn_backtest/D-2/point/arch/</code>; Modelle <code>pipeline/nn/model.py</code> (<code>DayModel</code>, <code>make_model</code>), Tests <code>tests/test_nn_day.py</code>.

<b>Wo das BiLSTM besser ist und warum es insgesamt nicht gewinnt</b> (beschreibend, Herbst 01.09.–30.11., n = 91, gesehen; <code>scripts/analysis/plot_d2_arch_days.py</code> → <code>reports/nn_tuning/d2_arch/diagnostics.json</code>, <code>mtu.csv</code>):

- <b>Gepaart:</b> RMSE/Tag BiLSTM minus Slot-MLP im Mittel −0,04, im Median +0,72 €/MWh; BiLSTM besser an 40 von 91 Tagen. Der niedrigere Median der Tages-RMSE (28,8 vs. 30,4 im Tuning) ist ein Verteilungsvergleich, kein Vorteil am typischen Tag.
- <b>Besser:</b> Sonntag 25,3 vs. 28,8 (−12 %), Montag 43,8 vs. 45,0; Tage mittlerer Schwierigkeit (Drittel nach Slot-MLP) 30,9 vs. 33,4, an 57 % dieser Tage besser; Nacht 0–6 Uhr und 21–24 Uhr; kleinerer Niveaufehler (siehe oben); beste Woche 02.–08.11. 21,3 vs. 24,1.
- <b>Schlechter:</b> leichte Tage 22,0 vs. 19,2 (nur 26 % besser); Abend 16–21 Uhr RMSE 54,5 vs. 52,3, Bias um 20 Uhr ca. +19 vs. +16 €/MWh. Die Abendspitze (RMSE ca. 70 €/MWh um 19–20 Uhr bei allen) dominiert den RMSE.
- <b>Ursache 1, gleiche Information:</b> Fehler je Viertelstunde Slot-MLP vs. BiLSTM korrelieren mit 0,937 (Tages-RMSE 0,917). Beide verfehlen dieselben Ereignisse (14.09. Abendspitze 740 €/MWh, Prognosen ca. 330; Niveauabfall ab 12.11.). Der Engpass ist die Information zum Cut-off, nicht die Architektur.
- <b>Ursache 2, Glättung:</b> mittlere Änderung je 15 min: Ist 8,9, Tages-MLP 8,9, Slot-MLP 5,8, BiLSTM 4,2 €/MWh. Der rekurrente Zustand macht benachbarte Ausgaben ähnlich; steile Rampen werden abgeflacht (Amplitude 0,81).
- <b>Ursache 3, Struktur schon in den Merkmalen:</b> Lags derselben MTU, EXAA D-1, Tagesmittel, sin/cos; die 96-Slot-Sequenz bringt je Schritt kaum neue Information (alle Inputs gleichzeitig bekannt, Wetter aus 3-h-IFS-Schritten interpoliert, 7–9 effektive Dimensionen, 7.9).
- <b>Ursache 4, kleine Stichprobe:</b> ca. 336 Trainingstage; mittlere Seed-Streuung Slot-MLP 9,7, BiLSTM 11,6, Tages-MLP 18,1 €/MWh.
- <b>Mittel Slot-MLP + BiLSTM</b> (nicht vorab festgelegt, nur beschreibend): 36,15 vs. 36,82 €/MWh (−1,8 %), wegen der hohen Fehlerkorrelation klein; keine Entscheidungsgrundlage.

<image source="notion-file-block://42e79174-e0aa-811e-b26b-dbcbdff8ce3f/a00ef153-eedb-4180-ae5e-e732d3a12b12?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_point_arch_mtu.svg">
Abb. D2-17: D-2 Punkt, Herbst: RMSE und Bias je Viertelstunde für Slot-MLP, Tages-MLP und BiLSTM.
</image>

<image source="notion-file-block://42e79174-e0aa-81c5-b2eb-fa896a4183d9/6731cbcd-7005-4c84-bb73-ea2139a2ae38?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_point_arch_weeks.svg">
Abb. D2-18: Beste (02.–08.11.) und schlechteste Woche (09.–15.11.) nach dem Slot-MLP, Ist und drei Prognosen.
</image>

<image source="notion-file-block://42e79174-e0aa-8122-9153-da6ba664ac0f/5378506f-1f04-410f-a3b4-94c5b9edb896?space_id=44b79174-e0aa-8117-8f85-00031c2a2562&name=d2_point_arch_days.svg">
Abb. D2-19: Bester (So 13.09.) und schlechtester Tag (Mo 14.09.) nach dem Slot-MLP.
</image>

<b>Entscheidung (Teja, 06.12.2026):</b> D-2 Punkt bleibt beim Slot-MLP (live G1). Tages-MLP und BiLSTM werden nicht weiterverfolgt (kein Sommerlauf, kein Quantil-NN, kein D-3); Code bleibt mit Standard <code>arch="mlp"</code>.

### 10.3n EXAA-Rückfall live und neue Rückfallregel (07.12.2026)

<b>Ereignis 07.12. (D-2, Liefertag 09.12.)</b>, Quelle <code>results/live/D-2/2026-12-09/run_log.json</code>, VM-Logs <code>D-2_2026-12-07_1100.log</code> / <code>_1115.log</code>:

| Lauf | EXAA(08.12.) | Gerechnet | Eingereicht | Arena-IDs | Tagesmittel Punkt |
| --- | --- | --- | --- | --- | --- |
| Haupt 11:00 | Abruf 11:01:51 unvollständig | nur NN ohne EXAA (Rückfall), am Cut-off neu geschätzt (Nachtmodell passt wegen anderer Konfiguration nicht) | NN Punkt + Quantil (11:06) | 240374, 240375 | NN 261,6 €/MWh |
| Wiederholung 11:15 | Abruf 11:16:50 vollständig | LEAR 3 Fenster + SQRA + NN mit EXAA (Nachtmodelle) | Ensemble + SQRA Punkt/Quantil (11:19); NN übersprungen („already submitted“) | 240426–240429 | SQRA 224,0; Ensemble 233,3; NN mit EXAA 242,6 (nicht eingereicht) |

- <b>Folge für die Auswertung:</b> Am 09.12. ist das eingereichte Ensemble der Mittelwert aus SQRA und dem NN <b>mit</b> EXAA, der NN-Account trägt das NN <b>ohne</b> EXAA. Ensemble ≠ Mittel der beiden eingereichten Einzelmodelle. In der Live-Auswertung als Sonderfall kennzeichnen (Fußnote), nicht korrigieren.
- <b>Kosten des Rückfalls (Backtest, nicht live gemessen):</b> Ablation D-2 ohne EXAA (10.3b, Herbst, n = 91): Punkt-NN RMSE 41,67 → 45,23 (+8,5 %, GW p = 0,050, Holm 0,15), Quantil-NN Pinball 9,33 → 9,72 (+4,2 %, p = 0,52).

<b>Datenfehler gefunden und behoben (07.12.):</b> Die Wiederholung schrieb <code>payload_nn_*.json</code> mit ihrem eigenen, nicht eingereichten NN neu; die Marker <code>submitted_*.json</code> enthielten keine Werte. Wer den Ordner liest, hätte 242,6 statt 261,6 als eingereichtes NN gewertet.

- Fix in <code>live_cutoff.py</code>: Sobald der Marker existiert, schreibt ein späterer Lauf nach <code>payload_<model>_<kind>.unsent.json</code>; Marker speichern Payload und SHA-256-Hash; ein Ensemble auf einem anderen NN als dem eingereichten bekommt ein Flag. Test <code>tests/test_live_payload_path.py</code>.
- Datenkorrektur 09.12.: eingereichte NN-Payloads aus Commit <code>f77f192</code> wiederhergestellt, Version 11:15 als <code>.unsent</code> behalten. Alle 6 Payloads hashgleich mit den Arena-Quittungen (<code>results/live/submissions/D-2_*/…/latest.json</code>).

<b>Neue Rückfallregel D-2 (Entscheidung Teja 07.12.2026, ersetzt 10.3 „EXAA fehlt → nur NN ohne EXAA“ für den Hauptlauf):</b>

- Fehlt EXAA(D-1) im Hauptlauf 11:00, wird <b>nichts</b> eingereicht (Flag „EXAA missing at the main run: nothing submitted, waiting for the retry“, Problem-Push).
- Die Wiederholung 11:15 (<code>run_cutoff.ps1 -Retry</code> → <code>live_cutoff --final-attempt</code>) reicht alle 6 mit EXAA ein, oder nur das NN ohne EXAA, wenn EXAA dann noch fehlt.
- Ein Lauf ≤ 25 min vor dem Cut-off gilt ebenfalls als letzter Versuch (z. B. manueller Lauf).
- Begründung: EXAA kam am 07.12. 15 min nach dem Hauptlauf; der Rückfall kostet im Backtest 8,5 % RMSE (Punkt). Bekanntes Risiko: Scheitert auch die Wiederholung, fehlt die NN-Abgabe des Tages (vorher hätte der Hauptlauf den Rückfall gesichert).
- Ungeprüft: Der Pfad „EXAA fehlt um 11:00“ ist nur über Unit-Tests abgedeckt, nicht end-to-end; erste echte Prüfung beim nächsten Ausfall.

<b>EXAA-Verfügbarkeit bei ENTSO-E (Abrufzeitpunkte, bisher n = 2 Hauptläufe mit Messung):</b> 05.12. vollständig um 11:01:51; 07.12. um 11:01:51 unvollständig, um 11:16:50 vollständig. Für eine Aussage zur typischen Veröffentlichungszeit zu wenig; Messung läuft je Lauf weiter (<code>fetch EXAA</code>-Schritt im <code>run_log.json</code>).

<b>Monitoring:</b> Die Web-App (<code>webapp/</code>, GitHub Pages) kennzeichnet Teilabgaben („Fallback 2/6“), wartende Hauptläufe („wartet auf EXAA“) und behält den Rückfallhinweis nach vollständiger Wiederholung; Logs zeigen die vollständige Schrittliste aus <code>run_log.json</code>.

### 10.4 Offen

- <s>LEAR/SQRA D-2 fertigrechnen</s> (v3 mit Δ Wind, Nacht 04./05.12.). Erster D-2-Lauf auf der VM am 05.12. <b>mit Einreichung</b> (Liefertag 07.12., Teja OK); D-3 reicht am 05.12. ebenfalls ein (Liefertag 08.12.).
- <s>NN-Backtest D-2 mit und ohne EXAA</s> erledigt (10.3b, 10.3e).
- <s>VM-Zeitplan</s>: VM-Uhr in Pacific Time, <code>register_tasks.ps1</code> rechnet Berlin → lokal. D-3 02:00 / 11:30 / 11:45, D-2 02:30 / 11:00 / 11:15 Berlin (Training / Haupt / Wiederholung), damit beide nie gleichzeitig laufen. <s>Laufzeit D-2 messen</s>: 405 s am 05.12. (10.3k).
- Wiederholung mit <code>-Retry</code> auf der VM prüfen: am 05.12. 11:45 (D-3) sollte kein Log entstehen, <code>LastTaskResult</code> 0.
- Mail-Versand prüfen (<code>notify.py --test</code> auf der VM).
- Wochenlast-Logger nach ≥ 1 Woche auswerten (<code>log_week_load.py --report</code>), dann über eine Wochenlast-Variante im NN entscheiden (10.3j).
- Day-Ahead-Lastprognose (6.1.b) ebenfalls loggen, bevor D-1 10:00 gebaut wird (rechtliche Frist 10:00, unsere Regel braucht 09:50).
- Ab 06.12. reichen D-2 und D-3 für denselben Liefertag ein (gleiche 3 Accounts): prüfen, ob die Arena die Tracks über den Einreichzeitpunkt trennt (ungeprüft).
- EXAA-Veröffentlichungszeit bei ENTSO-E messen (Log je Lauf). Stand 07.12.: n = 2, einmal 11:01 vollständig, einmal erst zwischen 11:02 und 11:17 (10.3n).
- Neue Rückfallregel (10.3n) beim ersten echten EXAA-Ausfall prüfen: Hauptlauf ohne Einreichung, Wiederholung mit <code>--final-attempt</code>.
- Vergleich D-2 gegen D-3 nur beschreibend: keine Ein-Informations-Ablation, weil sich auch Wetterlauf und Lag d-2 ändern.

### 10.5 Referenzen

| Was | Wo |
| --- | --- |
| EXAA-Merkmal | <code>pipeline/features/exaa.py</code>, <code>tests/test_features_exaa.py</code> |
| Live-Abruf, Prüfung, Rückfall | <code>pipeline/operational/live_cutoff.py</code> |
| NN-Konfiguration D-2 | <code>reports/nn_tuning/D-2.json</code>, <code>D-2_point.json</code> |
| Runde 2 / Δ Wind | <code>scripts/analysis/nn_d2_round2.py</code>, <code>plot_d2_dwind.py</code>, <code>tests/test_nn_dwind.py</code>, <code>reports/nn_tuning/D-2_round2.json</code>, <code>reports/nn_tuning/d2_dwind/</code> |
| November D-2 vs D-3 | <code>scripts/analysis/november_d2_d3.py</code>, <code>plot_november_quantiles.py</code> |
| LEAR D-2 v3 | <code>results/cutoff_backtest/D-2/v3</code>, <code>cutoff_backtest.LEAR_DWIND</code> |
| Sommerläufe D-2 (P4, Q3, LEAR 56/112/364) | <code>scripts/analysis/run_d2_summer.sh</code>, <code>results/nn_backtest/D-2/point/summer/P4</code>, <code>results/nn_backtest/D-2/summer/Q3</code>, <code>results/cutoff_backtest/D-2/summer</code> |
| LEAR gegen NN | <code>scripts/analysis/plot_d2_lear_vs_nn.py</code>, <code>reports/nn_tuning/d2_lear_vs_nn/</code> |
| Fehleranalyse | <code>scripts/analysis/d2_error_anatomy.py</code>, <code>reports/d2_error_anatomy/</code> |
| Gas im Punkt-NN | <code>scripts/analysis/nn_d2_gas_point.py</code>, <code>reports/nn_tuning/D-2_point_gas.json</code>, <code>results/nn_backtest/D-2/point/gas/</code> |
| Wochenlast | <code>scripts/analysis/d2_week_load_signal.py</code>, <code>reports/d2_week_load/</code>, Logger <code>scripts/data/log_week_load.py</code>, <code>scripts/live/register_logger.ps1</code>, <code>tests/test_week_load_logger.py</code> |
| Wiederholungslogik | <code>live_cutoff --check-done</code>, <code>run_cutoff.ps1 -Retry</code>, <code>tests/test_retry_check_done.py</code> |
| Commits | <code>b8a4f0a</code>, <code>fb84071</code>, <code>67bc8d9</code>, <code>82421ac</code>, <code>bdd4846</code>, <code>80fb857</code>, 05.12.: <code>f5407ef</code> (Gas vorab), <code>0fb57a7</code> (Gas live), <code>655e06d</code> (Logger), <code>3ef4f11</code> (Wiederholung), <code>731e8e6</code> (Merge nach <code>main</code>), <code>f23bc19</code> (Fehleranalyse mit Sommer) (Branch <code>claude/happy-curie-4b1a1s</code>) |
