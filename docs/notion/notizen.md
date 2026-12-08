# Notizen

> Snapshot of the Notion page https://app.notion.com/p/42879174e0aa80a5beeeecdfdbba15a4 (last edited 2026-12-07T11:12:27.966Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags such as <b>, <code>, <table> kept). Images uploaded to Notion are not included; their originals are under reports/.

## Umsetzung 07.12.2026: D-1 Backtest NN und Live-Ablauf

- <b>Extraktion fertig</b> (VM): det 03 UTC 170 Läufe (19.06.–05.12.2026), 06 UTC 403 (ab 25.10.2025, fehlt 21.01./18.06.), 09 UTC 425. Trainingstabelle 405 Liefertage (26.10.2025–06.12.2026).
- <b>NN-Backtest</b> (01.09.–30.11.2026, n = 91, beschreibend, <code>scripts/analysis/eval_d1.py</code> → <code>reports/d1_backtest/summary.json</code>):

| Cut-off | Punkt RMSE/Tag | Quantil Pinball/Tag | Breite 95 % |
| --- | --- | --- | --- |
| D-1 07 | 33,32 | 7,66 | 140,6 |
| D-1 08 | 32,79 | 7,76 | 142,9 |
| D-1 09 | 32,82 | 7,79 | 143,0 |
| D-2 NN live (Referenz) | 36,78 | 8,47 | 147,2 |
| naiv d-1 | 57,62 | – | – |

- Überdeckung 50/95 % ca. 0,48/0,94. Nachbarn: 07 → 08 Punkt +1,6 % (GW p = 0,86), Quantil −1,4 % (p = 0,65); 08 → 09 nur Winter (n = 37) Punkt −0,2 %, Quantil −0,7 % (p = 1,0). Nulltest erfüllt: 08 und 09 an Sommertagen bitgleich. Einschränkung: Konfiguration stammt von D-2 und wurde auf denselben Herbsttagen gewählt → In-Sample-Charakter, der Live-Test zählt.
- <b>LEAR/SQRA</b> 01.09.–06.12. (für die Live-SQRA-Kalibrierung, SQRA ab 31.10.): 07 läuft in der Cloud, 08 und 09 (Winter) auf Tejas Mac. Ergebnisse folgen; danach Entscheidung E8 (Punkt-Ensemble).
- <b>Live-Wetter:</b> <code>scripts/data/fetch_icon_d2_dwd.py</code> holt ICON-D2 03/06 UTC von DWD Open Data (ca. 50 s je Lauf) im selben Format wie die LSDF-Extraktion. Verfügbarkeit (n = 1, Winter): 03 UTC vollständig 05:06, 06 UTC 08:05 Berlin.
- <b>Live-Ablauf</b> (<code>live_cutoff --cutoff D-1_07|08|09</code>): Trainingstabelle (06 UTC) + Live-Tabelle (Lauf des Cut-offs), Zielzeile aus der Live-Tabelle wie im Backtest; Rückfall 06 → 03 UTC mit Flag; ohne LEAR-Backtest nur NN. Replay 29.11. → 30.11.: Prognosen identisch zum Backtest (max. Abweichung 0,0).
- <b>VM-Zeitplan</b> (geplant, Berlin): Training 03:00/03:30/04:00, Abgabe 05:20/05:45/08:10, Wiederholung 06:15/07:00/08:35. Start erst nach Merge von <code>claude/d-1</code> in <code>main</code> (OK von Teja nötig).

## Entscheidung 06.12.2026: D-1 07/08/09 Uhr, Daten und Modelle

- <b>Wetter:</b> ICON-D2 (deterministisch) aus dem KIT-LSDF, Regionsmittel je Lauf (<code>scripts/data/extract_lsdf_icon_d2.py</code>, Branch <code>claude/d-1</code>). Gemessen auf der VM: 38 s je Lauf (altes Format) bzw. 28 s (neues Format ab 17.11.2026); Strahlung viertelstündlich. Abdeckung det 06 UTC ab 25.10.2025, 09 UTC ab 28.07.2025, 03 UTC erst ab 19.06.2026.
- <b>E1 Laufmix (wie Eiser):</b> 07/08 Uhr trainieren auf der 06-UTC-Historie, live kommt der 03-UTC-Lauf. Grund: mit 03 UTC allein hätte das NN am 01.09. nur 74 Trainingstage, SQRA im Backtest erst ab 13.10. (n ≈ 49). Bewusste Abweichung von der Regel „identisch in Training und live“: Die Trainingsläufe sind 3 h frischer, das Modell vertraut dem Wetter daher eher zu stark. Wird als Limitation berichtet.
- <b>E2:</b> 07 Uhr ohne, 08 Uhr mit ENTSO-E-Wochenlast (zwei Modelle). Die Wochenlast liegt zu beiden Cut-offs vor, 07 → 08 ist damit eine Merkmals-Ablation, keine neu eintreffende Information.
- <b>E3:</b> NN-Konfiguration = D-2 live ohne EXAA, fest. Varianten nur vorab gelistet, 2-%-Regel. <b>E7:</b> Slot-MLP.
- <b>E4 Merkmale:</b> Wind 10 m (c5 + Offshore; das LSDF hat keine 100 m), Globalstrahlung = direkt + diffus (c5, 15 min), Temperatur bevölkerungsgewichtet (LEAR: Heizgradtage), keine Böen.
- <b>E5:</b> Modelle zuerst ohne EPS-Streuung, Streuung später als vorab festgelegte Ablation. <b>E6:</b> Wochenlast ohne vorherige Auswertung des Loggers (Revisionsrisiko ungeprüft). <b>E8:</b> Punkt-Einreichung (Ensemble ja/nein) erst nach dem Backtest.

## Entscheidung 02.12.2026: NN-Architektur MLP, LSTM als Rückfall

- Wir bauen ein <b>Quantil-MLP</b> (wie geplant). Anlass: Hinweis aus der Zwischenpräsentation, ein Kollege sei mit MLP gescheitert und LSTM sei für Zeitreihen besser.
- Begründung: In der Strompreisprognose ist das MLP („DNN“) Standard (Lago et al. 2021: offener Benchmark = LEAR + DNN). In Lago et al. 2018 liegen DNN, LSTM und GRU alle im Spitzenfeld, ein klarer LSTM-Vorteil ist nicht belegt (genaue sMAPE-Werte noch ungeprüft). Day-Ahead: alle 96 Preise entstehen gleichzeitig in einer Auktion, Information steckt vor allem in Prognosen für den Zieltag und festen Preis-Lags. Wenige Daten (ca. 14 Monate) sprechen gegen mehr Parameter; MLP ist auf CPU schneller; die Forschungsfrage (nichtlinear vs. linear) beantwortet ein MLP genauso.
- <b>Code-Vorgabe:</b> austauschbare Modellschnittstelle (<code>fit</code>, <code>predict_quantiles</code>), Merkmale je Tag × Slot mit Zeitindex, damit ein LSTM ohne neue Datenaufbereitung einsetzbar ist.
- <b>Vorab festgelegtes Wechselkriterium:</b> Wechsel auf LSTM, wenn das MLP auf den <b>Validierungswochen</b> (nie Testtage) schlechter als der naive Benchmark ist oder nicht stabil trainiert. „Schlechter als LEAR“ ist kein Wechselgrund (Hypothese B setzt das nicht voraus). Spätester Wechseltermin 12.12.2026.

Schneehöhe von 01.10.25 bis 21.11.25 fehlt in IFS von D-2/D-3 —> Einfach auf 0 gesetzt, weil wird eh kein Schnee liegen hier

Bei der Aufbereitung der Schneedaten, müssen wir nur Punkte aus Deutschland nehmen, da sonst Punkte in den Alpen die Statistik verfälschen würden

Wetterdaten IFS pro Lauf für D-2 und D-3

| Datei | Bedeutung | Einheit | Variable |
| --- | --- | --- | --- |
| <code>u100.nc</code> | Wind in 100 m Höhe, <b>Ost-West-Anteil</b> | m/s | 14 |
| <code>v100.nc</code> | Wind in 100 m Höhe, <b>Nord-Süd-Anteil</b> | m/s | 14 |
| <code>ssrd.nc</code> | <b>Globalstrahlung</b> am Boden (Sonne, für PV), seit Laufstart aufaddiert | J/m² | 15 |
| <code>sd.nc</code> | <b>Schneehöhe</b> als Wasseräquivalent | m | 16 |
| <code>t2m.nc</code> | <b>Temperatur</b> in 2 m Höhe | Kelvin | 16b |
| <code>fg10.nc</code> | <b>Stärkste Böe</b> in 10 m Höhe in der letzten 1 Stunde (Schritte bis 90 h) | m/s | 16d |
| <code>fg310.nc</code> | <b>Stärkste Böe</b> in 10 m Höhe in den letzten 3 Stunden (Schritte ab 93 h) | m/s | 16d |
| <code>manifest.json</code> | Protokoll: welche Schritte vorhanden sind, Prüfsummen, Quell-URLs, wann die Daten veröffentlicht wurden | – | – |

<p />
