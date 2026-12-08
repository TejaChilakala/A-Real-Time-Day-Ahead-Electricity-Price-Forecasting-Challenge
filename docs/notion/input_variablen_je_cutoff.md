# Input-Variablen je Cut-off (Übersicht)

> Snapshot of the Notion page https://app.notion.com/p/42579174e0aa813bb310dce874c5b759 (last edited 2026-12-02T07:39:21.155Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags such as <b>, <code>, <table> kept). Images uploaded to Notion are not included; their originals are under reports/.

Stand 28.11.2026 (vorläufig). Gilt für NN und unser LEAR gleich; Eisers Original-LEAR läuft zusätzlich unverändert als Referenz. Zeiten in MEZ (Winter). Jede Zelle zeigt, welcher Stand der Variable einfließt; „–“ = nicht verfügbar oder bewusst nicht genutzt. Ausführliche Fassung mit Dateipfaden: Projektdokument <code>claude/Variablen_je_Cutoff.md</code>.

<b>Änderung 28.11.:</b> D-2/D-3 nutzen ECMWF IFS (00-UTC-Lauf, 0,25°) statt ICON-EU. Gründe: exakte Einzelläufe bei Open-Meteo ab 03/2024, also gleicher Lauf in Training und live bei rund 14 statt 5 Monaten Training inklusive Winter (wichtig v. a. für die Temperatur als Ersatz der fehlenden Lastprognose); 00 UTC liegt mit großem Puffer vor 12:00 vor (Winter ca. 08:35, Sommer ca. 09:35); bei 2–4 Tagen Vorlauf etwa gleichwertig mit ICON-EU 06 UTC. Nachteile: Modellwechsel zwischen D-2 (IFS) und D-1 (ICON-D2); unterschiedliche Trainingsfenster (siehe Regeln). D-1 bleibt bei ICON-D2 (gleiche Wetter-Inputs wie Eisers LEAR, Fairness für Hypothese B). ICON-EU ist Rückfall, falls die IFS-Prüfung scheitert.

## Übersicht

| Input-Variable | Quelle (Training / live) | D-3 12:00 | D-2 12:00 | D-1 07:00 | D-1 08:00 | D-1 09:00 | D-1 10:00 | D-1 11:00 | D-1 12:00 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| <b>Preise</b> |  |  |  |  |  |  |  |  |  |
| Day-Ahead-Preis DE-LU (Lags) | ENTSO-E | d-3, d-7 | d-2, d-3, d-7 | d-1, d-2, d-7 | d-1, d-2, d-7 | d-1, d-2, d-7 | d-1, d-2, d-7 | d-1, d-2, d-7 | d-1, d-2, d-7 |
| Tagesstatistiken der Preis-Lags | berechnet | ja | ja | ja | ja | ja | ja | ja | ja |
| EXAA-Preis DE | ENTSO-E | – | – | – | – | – | – | – | ja (1) |
| <b>Last</b> |  |  |  |  |  |  |  |  |  |
| Lastprognose DE-LU | ENTSO-E | – | – | – | – | – | ja (2) | ja | ja |
| Lastprognose Nachbarn (FR, ggf. NL, AT) | ENTSO-E | – | – | – | – | – | ja (2) | ja | ja |
| Wochen-Lastprognose DE-LU | ENTSO-E | ja | ja | ja | ja | ja | nur falls Tageslast fehlt | – | – |
| <b>Netz</b> |  |  |  |  |  |  |  |  |  |
| MaxBex DE-LU (max. Import, max. Export) | JAO (jao-py) | – | – | – | – | – | ja (3) | ja | ja |
| <b>Wetter D-1: ICON-D2</b> |  |  |  |  |  |  |  |  |  |
| Wind 120 m (5 Regionen + Offshore) | Open-Meteo / Open-Meteo (4) | – | – | 03 UTC | 03 UTC | 06 UTC | 06 UTC | 06 UTC | 09 UTC Winter / 06 UTC Sommer (5) |
| Strahlung direkt + diffus (5 Regionen) | LSDF / DWD | – | – | 03 UTC | 03 UTC | 06 UTC | 06 UTC | 06 UTC | 09 UTC Winter / 06 UTC Sommer (5) |
| Schneehöhe DE | LSDF / DWD | – | – | 03 UTC | 03 UTC | 06 UTC | 06 UTC | 06 UTC | 09 UTC Winter / 06 UTC Sommer (5) |
| Böen DE | LSDF / DWD | – | – | 03 UTC | 03 UTC | 06 UTC | 06 UTC | 06 UTC | 09 UTC Winter / 06 UTC Sommer (5) |
| Ensemble-Streuung Wind + Strahlung | LSDF / DWD | – | – | 00 UTC | 00 UTC | 03 UTC | 03 UTC | 03 UTC | 06 UTC Winter / 03 UTC Sommer (5) |
| <b>Wetter D-2/D-3: ECMWF IFS (0,25°)</b> |  |  |  |  |  |  |  |  |  |
| Wind 100 m (5 Regionen + Offshore) | Google-Spiegel ECMWF Open Data / dasselbe (8) | 00 UTC D-3 | 00 UTC D-2 | – | – | – | – | – | – |
| Globalstrahlung (5 Regionen) (9) | Google-Spiegel ECMWF Open Data / dasselbe (8) | 00 UTC D-3 | 00 UTC D-2 | – | – | – | – | – | – |
| Schneehöhe DE (9) | Google-Spiegel ECMWF Open Data / dasselbe (8) | 00 UTC D-3 | 00 UTC D-2 | – | – | – | – | – | – |
| Temperatur DE (bevölkerungsgewichtet) | Google-Spiegel ECMWF Open Data / dasselbe (8) | 00 UTC D-3 | 00 UTC D-2 | – | – | – | – | – | – |
| Böen DE (9) | Google-Spiegel ECMWF Open Data / dasselbe (8) | 00 UTC D-3 | 00 UTC D-2 | – | – | – | – | – | – |
| Ensemble-Streuung Wind 100 m + Strahlung + Temperatur (IFS-ENS) | Google-Spiegel (enfo) / dasselbe (6, 9) | 00 UTC D-3 | 00 UTC D-2 | – | – | – | – | – | – |
| <b>Kalender</b> |  |  |  |  |  |  |  |  |  |
| Wochentag, Viertelstunde, Feiertage DE/AT (7) | Paket holidays | ja | ja | ja | ja | ja | ja | ja | ja |
| <b>Optional (nicht in der Basis)</b> |  |  |  |  |  |  |  |  |  |
| Wind 10 m ICON-D2 (Rückfall und Vergleich zu 120 m) | LSDF / DWD | – | – | 03 UTC | 03 UTC | 06 UTC | 06 UTC | 06 UTC | 09 UTC Winter / 06 UTC Sommer |
| Temperatur ICON-D2 | LSDF / DWD | – | – | 03 UTC | 03 UTC | 06 UTC | – | – | – |

## Anmerkungen

1. An österreichischen Feiertagen gibt es keine EXAA-Auktion. Dann rechnet der 12:00-Cut-off wie 11:00. Freitags gilt die Auktion für Samstag bis Montag.
2. Nur wenn die Lastprognose laut Logger mindestens 20 min vor 10:00 vorliegt, sonst erst ab 11:00.
3. Entscheidung 02.12.: MaxBex (max. Import/Export = <code>minDE</code>/<code>maxDE</code> der Max Net Positions) ab Cut-off 10:00. Laut JAO-Monitoring (<code>lastModifiedOn</code>, Liefertage 24.11.–01.12.2026) erscheinen MaxBex und Max Net Positions täglich um 09:50–09:52 (Frist 10:30). Ausnahme von der 20-Minuten-Regel: Live ab 09:51 minütlich abfragen; liegt <code>maxNetPos</code> bis 09:57 vor, Prognose mit MaxBex, sonst Rückfall auf das Modell ohne MaxBex (wie 09:00). Im Training bei 10:00 an allen Tagen enthalten; volle Monitoring-Historie (ab 01.10.2025) später zur Absicherung prüfen. Bei D-2/D-3 nicht verfügbar, weil die Kapazitäten erst am Vortag berechnet werden.
4. D-1 (ICON-D2, Wind 120 m): nur wenn Open-Meteo die Einzelläufe ab 19.06.2026 archiviert hat, sonst Wind 10 m aus LSDF/DWD. Verfügbarkeit kritisch: 06 UTC ist beim DWD ca. 08:20 fertig, plus Open-Meteo-Verzug und 10 min Wartezeit; für 09:00 per Logger prüfen (ebenso 09 UTC für 12:00). D-2/D-3 (IFS): überholt am 29.11., siehe Anmerkung 8. Früherer Plan Open-Meteo Single Runs (das Datum 14.03.2024 gilt laut Open-Meteo für IFS HRES 9 km, nicht sicher für 0,25°); damals zu prüfen: Variablen ab 10/2025 (wind\_speed\_100m, Strahlung, snow\_depth, temperature\_2m, wind\_gusts\_10m) und durchgehend gleiche Auflösung (0,25°, kein Sprung auf 9 km im Fenster). Rückfall bei gescheiterter Prüfung: ICON-EU 06 UTC über Open-Meteo.
5. Entscheidung 28.11.: saisonal gemischt für bessere Prognosen. Winter (MEZ) 09 UTC: beim DWD ca. 11:21 fertig, 20-Minuten-Regel verlangt 11:40, also nur ca. 19 min Reserve; fällt er aus oder kommt zu spät, gilt 06 UTC (Stand 11:00), protokolliert. Sommer (MESZ) 09 UTC erst ca. 12:21 fertig, daher 06 UTC. Das Ensemble kommt immer vom Lauf davor (sonst bricht der Nulltest 07 vs. 08). Folge für Hypothese A: Der Schritt 11 → 12 enthält im Winter EXAA plus neueren Wetterlauf; den reinen EXAA-Effekt misst eine Ablation am 12:00-Cut-off (gleicher Lauf, mit vs. ohne EXAA).
6. Archiv des IFS-Ensembles (ENS, 00 UTC) im Google-Spiegel vorhanden (Kurztest 29.11., siehe 9): 50 Mitglieder, mindestens ab 28.09.2025. Streuung bei D-2/D-3 basiert auf Wind 100 m (nicht 10 m wie bei ICON-D2-EPS) und Globalstrahlung.
7. Feiertage werden wie Sonntage behandelt.
8. Entscheidung 29.11.: IFS für D-2/D-3 aus ECMWF Open Data über den Google-Spiegel (Paket ecmwf-opendata, source="google"), in Training und live; Rückfall live source="ecmwf" bzw. "aws" (byte-gleiche Dateien). Gründe: Originaldateien statt Open-Meteo-Aufbereitung, Mittel über alle Gitterzellen je Region (inkl. Offshore), kein Tageslimit, gleiches Format wie Max' LSDF-Archiv. Max' LSDF-IFS-Archiv selbst ist lückenlos (00 UTC ab 28.09.2025), reicht aber nur 0–48 h voraus und ist daher für D-2 (ca. 46–71 h) und D-3 (ca. 70–95 h) unbrauchbar; Schnee, Böen und Ensemble fehlen dort. Bedingung: Kurztest der Index-Dateien (Schritte bis 96 h, Parameter 100u/100v/ssrd/2t/sd/10fg, Ensemble enfo). Scheitert er, kommt IFS komplett aus Open-Meteo, in Training und live. Open-Meteo bleibt sicher für ICON-D2 Wind 120 m. LSDF ICON-D2 ab 19.06.2026 am 29.11. als lückenlos geprüft (inkl. h\_snow, vmax\_10m, EPS).
9. Ergebnis Kurztest Google-Spiegel (29.11., Index-Dateien der Läufe 20250928/00z und 20260619/00z, Schritte 48/72/96 h, alle HTTP 200): Bedingung aus 8 im Wesentlichen erfüllt. 100u, 100v, ssrd, 2t in allen Dateien. Einschränkungen: (a) Strahlung nur global (ssrd), keine Aufteilung direkt/diffus; (b) Schneehöhe sd fehlt 2025 (Lauf 28.09.2025), im Juni 2026 vorhanden; Beginn offen. Für Variante (b) ab 01.10.2025 offen: snow\_depth aus Open-Meteo ecmwf\_ifs (dort 10/2025 vorhanden) oder Schnee in Variante (b) weglassen; (c) Böen: 10fg bei 48/72 h, bei 96 h nur 10fg3 (Maximum der letzten 3 h). Für D-3 (ca. 71–95 h) einheitlich 3-stündliche Maxima bilden; Beginn von 10fg3 prüfen; (d) Ensemble enfo: 100u, 100v, ssrd mit je 50 Mitgliedern (pf); Kontrolllauf cf 2025 in der Datei, 2026 nicht. Nicht geprüft: GRIB-Inhalte selbst, nur Index-Dateien.
10. Entscheidung 02.12. (Merkmale D-3, für D-2 analog): LEAR-Format wie Eiser (eine Zeile je Liefertag, ein LASSO je Viertelstunde), damit LEAR, SQRA, Auswertung und Einreichung unverändert laufen. Preise D-3 und D-7 je 96 Viertelstunden plus Tagesmittel/-max/-min; Wochenlast Min/Max des Liefertags; IFS 00 UTC von D-3 im nativen 3-h-Takt (8 Werte je Tag, nicht auf Stunden interpoliert, da IFS in diesem Vorlauf nur 3-stündlich vorliegt): Wind 100 m für c5 plus Offshore N1, N2, N3, O; Strahlung c5 (ssrd je Schritt dekumuliert); Temperatur DE bevölkerungsgewichtet; Schnee und Böen DE als Tageswert; Ensemble-Streuung DE als Tagesmittel (Wind, Strahlung, Temperatur); Kalender wie Eiser. Rund 330 Merkmale (c25 wäre bei ca. 420 Trainingstagen zu viel). Kein Datenleck: Trainingsziele von LEAR und SQRA nur bis Liefertag D-3, weil am Cut-off nur diese Preise bekannt sind (Eiser trainiert bis D-1).

## Regeln

- Ein Lauf bzw. Datensatz gilt als verfügbar, wenn er laut Logger mindestens 20 min vor dem Cut-off vollständig vorliegt; identisch für Training und live.
- Jede Variable kommt im Training und live aus derselben Quelle.
- Trainingsfenster D-1: ab 19.06.2026 (ab dann alle ICON-D2-Läufe im LSDF).
- Trainingsfenster D-2/D-3: zwei Varianten. (a) Ab 19.06.2026 für den kontrollierten Vergleich der Cut-offs (gleiche Datenmenge wie D-1); (b) ab 01.10.2025 (Viertelstundenpreise) als Betriebsmodell für die Challenge, inklusive Winter. Beide werden berichtet.
- Läufe werden immer explizit angefordert (Single Runs mit run=…, DWD-Dateien mit Laufstunde), nie „neuester Lauf“.
- Ausfallkette live: (1) zugeordneter Lauf über den Hauptweg; (2) derselbe Lauf desselben Modells über den zweiten Weg (DWD Open Data bzw. Open-Meteo; bei IFS direkt über ecmwf-opendata); (3) vorheriger Lauf desselben Modells, also Informationsstand des vorherigen Cut-offs. Nie ein anderes Modell als im Training. Jeder Rückfall wird protokolliert.
- Lastprognose: Pflichtfrist 10:00, laut Eiser eher ca. 10:30; per Logger und historisch über ENTSO-E-Exportdateien (UpdateTime) prüfen. Fehlt sie, rechnet der Cut-off wie der vorherige.
- Sommer (MESZ): D-1 09:00 nur 03 UTC (Ensemble 00 UTC), D-1 12:00 nur 06 UTC (Ensemble 03 UTC); IFS 00 UTC für D-2/D-3 auch im Sommer rechtzeitig (ca. 09:35 MESZ).

## Merkmale je Viertelstunde

| Cut-off-Gruppe | Wetter | Sonstiges |
| --- | --- | --- |
| D-1 | 15 (6 Wind, 5 Strahlung, 1 Schnee, 1 Böen, 2 Ensemble) | Preise, Last, MaxBex (2, ab 10:00), EXAA (12:00), Kalender |
| D-2, D-3 | 16 (6 Wind 100 m, 5 Strahlung, 1 Schnee, 1 Temperatur, 1 Böen, 2 Ensemble), ohne Ensemble 14 | Preise, Wochenlast, Kalender |

## Trainingsdaten je Input-Variable

Trainingsfenster: D-1 (07–12 Uhr, ICON-D2) ab 19.06.2026; D-2/D-3 (12 Uhr, IFS) in zwei Varianten: (a) ab 19.06.2026 für den Vergleich der Cut-offs, (b) ab 01.10.2025 inklusive Winter als Betriebsmodell für die Challenge. Alle Fenster bis zum Vortag der Prognose (rollierende Neukalibrierung). Für Preis-Lags (bis d-7) und rollierende Statistiken jeweils ca. 2 Wochen früher laden.

<table header-row="true">
<colgroup>
<col width="55" />
<col />
<col />
<col />
<col />
<col />
</colgroup>
<tr>
<td>
Nr.
</td>
<td>
Variable
</td>
<td>
Cut-offs
</td>
<td>
Trainingsdaten (Zeitraum, Stand)
</td>
<td>
Quelle → Abrufweg
</td>
<td>
Status
</td>
</tr>
<tr>
<td>
Ziel, 1, 1b
</td>
<td>
Day-Ahead-Preis DE-LU (Zielgröße, Lags, Tagesstatistiken)
</td>
<td>
alle
</td>
<td>
Viertelstunden ab 01.10.2025
</td>
<td>
ENTSO-E → entsoe-py <code>query_day_ahead_prices("DE_LU")</code>
</td>
<td>
verfügbar
</td>
</tr>
<tr>
<td>
2
</td>
<td>
Lastprognose DE-LU (Day-Ahead)
</td>
<td>
D-1 10/11/12 Uhr
</td>
<td>
ab Fensterbeginn, Viertelstunden
</td>
<td>
ENTSO-E → entsoe-py <code>query_load_forecast("DE_LU")</code>
</td>
<td>
verfügbar
</td>
</tr>
<tr>
<td>
3
</td>
<td>
Lastprognose FR, NL, AT
</td>
<td>
D-1 10/11/12 Uhr (AT ggf. ab 09 Uhr)
</td>
<td>
ab Fensterbeginn
</td>
<td>
ENTSO-E → entsoe-py <code>query_load_forecast(...)</code>
</td>
<td>
verfügbar
</td>
</tr>
<tr>
<td>
4
</td>
<td>
Wochen-Lastprognose DE-LU (Min/Max je Tag)
</td>
<td>
D-3 bis D-1 09:00
</td>
<td>
ab Fensterbeginn
</td>
<td>
ENTSO-E → entsoe-py <code>query_load_forecast(..., process_type="A31")</code>
</td>
<td></td>
</tr>
<tr>
<td>
5
</td>
<td>
EXAA-Preis DE
</td>
<td>
D-1 12:00
</td>
<td>
ab Fensterbeginn
</td>
<td>
EXAA via ENTSO-E → Abruf wie im Eiser-Repo
</td>
<td>
verfügbar
</td>
</tr>
<tr>
<td>
6
</td>
<td>
MaxBex DE-LU (max. Import/Export)
</td>
<td>
D-1 10/11/12 Uhr
</td>
<td>
geladen 01.10.2025–29.11.2026, stündlich, lückenlos (Repo data/training/jao)
</td>
<td>
JAO → jao-py <code>JaoPublicationToolPandasClient</code> (Core)
</td>
<td></td>
</tr>
<tr>
<td>
7
</td>
<td>
Wind 120 m (5 Regionen + Offshore)
</td>
<td>
D-1
</td>
<td>
ab 19.06.2026, Läufe 03/06/09 UTC
</td>
<td>
ICON-D2 via Open-Meteo → Single Runs API, <code>models=icon_d2</code>, <code>run=…</code>
</td>
<td></td>
</tr>
<tr>
<td>
8
</td>
<td>
Wind 10 m (Rückfall/Vergleich)
</td>
<td>
D-1
</td>
<td>
ab 19.06.2026, Läufe 03/06/09 UTC
</td>
<td>
ICON-D2 → LSDF <code>icon-d2__LL__u_10m</code>, <code>v_10m</code>
</td>
<td>
yes
</td>
</tr>
<tr>
<td>
9
</td>
<td>
Strahlung direkt + diffus (5 Regionen)
</td>
<td>
D-1
</td>
<td>
ab 19.06.2026, Läufe 03/06/09 UTC
</td>
<td>
ICON-D2 → LSDF <code>aswdir_s</code>, <code>aswdifd_s</code>
</td>
<td>
yes
</td>
</tr>
<tr>
<td>
10
</td>
<td>
Schneehöhe DE
</td>
<td>
D-1
</td>
<td>
ab 19.06.2026, Läufe 03/06/09 UTC
</td>
<td>
ICON-D2 → LSDF <code>h_snow</code>
</td>
<td>
yes
</td>
</tr>
<tr>
<td>
11
</td>
<td>
Temperatur 2 m (optional)
</td>
<td>
D-1 07–09 Uhr
</td>
<td>
ab 19.06.2026, Läufe 03/06 UTC
</td>
<td>
ICON-D2 → LSDF <code>t_2m</code>
</td>
<td>
yes
</td>
</tr>
<tr>
<td>
12
</td>
<td>
Böen DE
</td>
<td>
D-1
</td>
<td>
ab 19.06.2026, Läufe 03/06/09 UTC
</td>
<td>
ICON-D2 → LSDF <code>vmax_10m</code>
</td>
<td>
yes
</td>
</tr>
<tr>
<td>
13
</td>
<td>
Ensemble-Streuung Wind + Strahlung
</td>
<td>
D-1
</td>
<td>
ab 19.06.2026, Läufe 00/03/06 UTC (jeweils Lauf vor dem Hauptlauf)
</td>
<td>
ICON-D2-EPS → LSDF <code>icon-d2-eps__LL__…</code>
</td>
<td>
yes
</td>
</tr>
<tr>
<td>
14
</td>
<td>
Wind 100 m (5 Regionen + Offshore)
</td>
<td>
D-2/D-3
</td>
<td>
(a) ab 19.06.2026 / (b) ab 01.10.2025, Lauf 00 UTC
</td>
<td>
IFS 0,25° → Google-Spiegel ECMWF Open Data (<code>100u</code>, <code>100v</code> → Betrag)
</td>
<td>
Index geprüft 29.11., vorhanden
</td>
</tr>
<tr>
<td>
15
</td>
<td>
Globalstrahlung (5 Regionen)
</td>
<td>
D-2/D-3
</td>
<td>
wie 14
</td>
<td>
wie 14 (<code>ssrd</code>, seit Laufstart aufsummiert in J/m² → Differenz je Schritt; direkt/diffus nicht angeboten)
</td>
<td>
Index geprüft 29.11., vorhanden
</td>
</tr>
<tr>
<td>
16
</td>
<td>
Schneehöhe DE
</td>
<td>
D-2/D-3
</td>
<td>
ab 21.11.2025 (374 Läufe); 01.10.–20.11.2025 = 0 (Entscheidung 30.11.)
</td>
<td>
wie 14 (<code>sd</code>, Wasseräquivalent; Gletscherwert 10 m bei der Aggregation ausschließen)
</td>
<td>
gesichert
</td>
</tr>
<tr>
<td>
16b
</td>
<td>
Temperatur DE (bevölkerungsgewichtet)
</td>
<td>
D-2/D-3
</td>
<td>
wie 14
</td>
<td>
wie 14 (<code>2t</code>, in Kelvin)
</td>
<td>
Index geprüft 29.11., vorhanden
</td>
</tr>
<tr>
<td>
16c
</td>
<td>
Ensemble-Streuung
</td>
<td>
D-2/D-3
</td>
<td>
wie 14
</td>
<td>
IFS-ENS → Google-Spiegel (enfo; <code>100u</code>, <code>100v</code>, <code>ssrd</code>, <code>2t</code>), gespeichert nur als Regionsmittel je Mitglied; Temperatur bevölkerungsgewichtet (Entscheidung 30.11., siehe Regionen-Seite)
</td>
<td>
Index geprüft 29.11., 50 Mitglieder ab mind. 28.09.2025
</td>
</tr>
<tr>
<td>
16d
</td>
<td>
Böen DE
</td>
<td>
D-2/D-3
</td>
<td>
wie 14
</td>
<td>
wie 14 (<code>10fg</code> bei 48/72 h, bei 96 h nur <code>10fg3</code>; Wechsel zwischen 72 und 96 h, genauer Schritt offen)
</td>
<td>
vorhanden; für D-3 einheitlich 3-h-Maxima (Anm. 9)
</td>
</tr>
<tr>
<td>
17
</td>
<td>
Kalender (Wochentag, Viertelstunde, Feiertage DE/AT)
</td>
<td>
alle
</td>
<td>
beliebig
</td>
<td>
Python-Paket <code>holidays</code>
</td>
<td>
verfügbar
</td>
</tr>
</table>

Zusätzlich nötig (keine Merkmale):

- ICON-D2-Gitterkoordinaten (clat/clon), einmalig von DWD Open Data, um die LSDF-Dateien (Ikosaedergitter) den Regionen zuzuordnen.
- Regionen: Eisers K-Means-Cluster (Repo, Ordner <code>data/</code>) plus 4 Offshore-Regionen N1, N2, N3, O (Entscheidung 30.11.), Details auf der Seite <mention url="https://app.notion.com/p/42879174e0aa8182ba61f4e8fcc7f001">Regionen: Land-Cluster und Offshore</mention>; dazu Bevölkerungsschwerpunkte für die Temperatur.
- LSDF-Pfad: <code>\\os.lsdf.kit.edu\kit\iip\projects\energy\climateData\icon_by_Max_Kleinebrahm\JJJJMMTT_LL\</code>

Hinweise zum Download:

1. Open-Meteo-Limit unter 10.000 Aufrufen pro Tag, jeder Punkt zählt einzeln. Grob bei ca. 60 Punkten: ICON-D2 3 Läufe × ca. 160 Tage ≈ 29.000 Aufrufe; IFS 1 Lauf × ca. 420 Tage ≈ 25.000 Aufrufe. Download über ca. 6 Tage verteilen, früh starten, lokal zwischenspeichern.
2. Last und MaxBex: Im Archiv steht die letzte Fassung. Spätere Korrekturen nach 12:00 wären im Training enthalten (kleines Leakage-Risiko). Ab jetzt speichert der Logger die erste Fassung; für die Historie als Vorbehalt in der Arbeit nennen.
3. Sommerzeit: Sommertage im Fenster (19.06.–25.10.2026) bekommen die Sommer-Lauf-Zuordnung (z. B. 09:00 → 03 UTC). Das Training wendet je Tag dieselbe Lauf-Regel an wie der Live-Betrieb.

## Quellen und Wege

- <b>ENTSO-E:</b> Python-Paket entsoe-py (Preise, Lastprognosen, Wochenlast, EXAA).
- <b>JAO:</b> Python-Paket jao-py, Core Day-Ahead Publication Tool.
- <b>LSDF:</b> <code>\\os.lsdf.kit.edu\kit\iip\projects\energy\climateData\icon_by_Max_Kleinebrahm\</code>, Ordner je Lauf (JJJJMMTT\_LL), Original-DWD-Dateien (GRIB2, Ikosaedergitter); alle Läufe ab 19.06.2026, läuft täglich weiter.
- <b>DWD Open Data:</b> [opendata.dwd.de](http://opendata.dwd.de), ICON-D2 und ICON-D2-EPS live (Dateien ca. 1 Tag vorgehalten).
- <b>Open-Meteo:</b> Single Runs API (archivierte Einzelläufe nach Startzeit), ICON-D2 für Wind 120 m, ECMWF IFS 0,25° für D-2/D-3 (Archiv ab 14.03.2024). Free API ohne Service-Garantie.
- <b>Kalender:</b> Python-Paket holidays.
