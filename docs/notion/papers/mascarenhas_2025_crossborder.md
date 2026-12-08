# Leveraging Asynchronous Cross-border Market Data for Improved Day-Ahead Electricity Price Forecasting in European Markets (Mascarenhas et al.), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/41b79174e0aa815bbcdde98a2667482d (last edited 2026-11-27T22:41:06.049Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="ℹ️" color="gray_bg">
Mascarenhas, De Blauwe, Amelin, Kazmi (KU Leuven, DTU, KTH). Gelesene Quelle: der <b>arXiv-Preprint v1 (2507.13250v1, 17.07.2025)</b>, nicht die Journalversion (Applied Energy 404, 127077, wie in der Leseliste angegeben). Zahlen können in der Journalversion abweichen. Zusammenfassung auf Basis des Volltexts; Tabellen und Abbildungen direkt gelesen. <b>Von Teja noch nicht am Original geprüft.</b> Eigene Nachrechnungen sind als solche gekennzeichnet.
</callout>

## 1. Worum geht es?

Die Gate-Closure-Zeiten (GCT) der europäischen Day-Ahead-Märkte sind nicht harmonisiert. AT und DE-LU (15-Minuten-Produkte) schließen um <b>10:15</b>, CH um <b>11:00</b>, die meisten anderen Zonen um 12:00. Preise der früher schließenden Märkte sind daher bereits bekannt, bevor BE und SE3 schließen. Forschungsfrage: <b>Lässt sich diese asynchron veröffentlichte Preisinformation nutzen, um Prognosen in Märkten mit späterer GCT zu verbessern?</b> Zielzonen sind Belgien (BE) und Schweden SE3. DE-LU ist hier <b>Input, nicht Ziel</b>. Das Paper betrachtet außerdem Rechenzeit und Interpretierbarkeit.

## 2. Motivation und angegebene Forschungslücke (aus der Einleitung)

- <b>Praktische Motivation:</b> Day-Ahead-Preise schwanken stark (Pay-as-clear, unelastische Nachfrage, wachsende Erneuerbare und Elektrifizierung). Die Energiekrise 2021 bis 2023 verursachte große Verluste in der energieintensiven Industrie. Genaue Prognosen erlauben flexiblen Verbrauchern, Last zu verschieben, und Händlern, besser zu bieten.
- <b>Zwei Beobachtungen:</b> (1) Die europäischen Spotmärkte sind preislich zunehmend gekoppelt (SDAC). (2) Die Gate-Closure-Zeiten unterscheiden sich zwischen den Zonen, sodass Preise einer früher schließenden Zone bekannt sind, bevor eine später schließende Zone schließt.
- <b>Angegebene Lücke:</b> Ob sich diese GCT-Unterschiede für Prognosen nutzen lassen, sei nach Wissen der Autoren „not yet explored“. Sie merken an, dass grenzüberschreitende Flüsse in der Preisprognose typischerweise nicht berücksichtigt werden und Merkmale von Nachbarmärkten nur gelegentlich als Kovariaten verwendet werden (z. B. französische Netzlast für Belgien, Van der Heijden et al. 2021).
- <b>Implizite Kritik an bestehender Forschung:</b> (a) Modelle hängen stark von der Qualität der Eingangskovariaten ab, (b) tiefe und hochdimensionale Modelle sind Black Boxes und brauchen Interpretierbarkeit, um Vertrauen aufzubauen, (c) Genauigkeit wird meist ohne Zeitkomplexität untersucht, obwohl eine Prognose zwischen der Veröffentlichung der Kovariaten und dem Gate Closure fertig sein muss.
- <b>Meine Einschätzung:</b> Die Lückenbehauptung wird durch Ziel et al. (2015) teilweise widerlegt, siehe kritischer Punkt 11. Van der Heijden et al. (2021, IEEE Access 9, 119954-119966, „Electricity price forecasting in European day ahead markets: A greedy consideration of market integration“) wirkt wie eng verwandte Vorarbeit. Noch nicht gelesen, Kandidat für die Leseliste (Referenz \[13\] in diesem Paper). Die Kritik (c) ist nicht an eine bestimmte Studie gebunden.

## 3. Methodik

- <b>Modelle:</b> LEAR (LASSO, Lambda per Kreuzvalidierung) und ein DNN (Hyperopt/TPE), beide nach Lago et al. (2021). <b>Nur Punktprognosen.</b>
- <b>Ensemble:</b> arithmetisches Mittel aus 2 Modellen × 4 Kalibrierfenstern (56, 112, 365, 730 Tage) = 8 Prognosen.
- <b>Konfigurationen:</b> Base (nur Fundamentaldaten), dazu Preise aus AT, DE-LU, AT/DE-LU und AT/DE-LU/CH.
- <b>Test:</b> ganzes Jahr 2024. Untere und obere 5 % der Preise werden getrennt bewertet.
- <b>Metriken:</b> MAE, RMSE, rMAE (gegen die wöchentliche Naive, Preis von vor 7 Tagen), sMAPE, R². Signifikanz über den einseitigen Giacomini-White-Test (absolute Fehler, alle 24 Stunden gemeinsam).
- <b>Weitere Experimente:</b> Rekalibrierungshäufigkeit (täglich, wöchentlich, monatlich, einmalig), Laufzeit, Pearson-Korrelation und „Absolute Normalized Contribution“ (ANC) der LEAR-Koeffizienten.

## 4. Datenquellen und Informationsstand

| Gruppe | Quelle | Auflösung |
| --- | --- | --- |
| Preise DE-LU, AT | ENTSO-E | 15 min |
| Preis CH | ENTSO-E | stündlich |
| Last-, Wind-, Solarprognosen (BE: Last, Wind on/offshore, Solar; SE3: Last, Wind onshore) | ENTSO-E | stündlich |
| Temperatur- und Feuchteprognosen | Open-Meteo | stündlich |
| Kalender | Wochentag, Feiertag | täglich |

<b>Informationsstände:</b> (a) vor 10:15 nur Fundamentaldaten, (b) ab 10:15 AT/DE-LU, (c) ab 11:00 zusätzlich CH. Die Prognose gilt für den Folgetag (GCT 12:00).

## 5. Kernergebnisse

<b>Belgien (Tabelle 2, MAE in EUR/MWh):</b>

| Modell | MAE | RMSE |
| --- | --- | --- |
| Naive (wöchentlich) | 28,22 | 40,99 |
| Ensemble Base | 13,01 | 19,68 |
| Ensemble DE-LU | 10,22 | 14,67 |
| Ensemble AT/DE-LU | 10,45 | 15,13 |
| Ensemble AT/DE-LU/CH | 10,18 | 14,85 |

- Bestes Modell nach MAE: −21,8 % gegenüber Base (Paper), −24,5 % beim RMSE.
- Extremwerte BE: obere 5 %, MAE 30,99 auf 18,98 (−38,8 %). Untere 5 %, MAE 19,29 auf 12,76 (−33,9 %). In den unteren 5 % schlägt <b>der bloße DE-LU-Preis als Prognose</b> (MAE 12,30) jedes Ensemble.

<b>Schweden SE3 (Tabelle 5):</b> Base 11,79, bestes Modell Ensemble DE-LU 10,89 (MAE). Der Zusatznutzen ist deutlich kleiner. Mehr Märkte verschlechtern die Prognosen teilweise. In den unteren 5 % ist AT allein am besten (5,61); in den oberen 5 % verschlechtert CH das Ensemble (47,68 gegenüber 42,25 für AT/DE-LU).

<b>Rekalibrierung (LEAR, Tabellen 8 und 9):</b>

| Häufigkeit | BE MAE | SE3 MAE |
| --- | --- | --- |
| täglich | 9,92 | 11,55 |
| wöchentlich | 10,58 | 11,72 |
| monatlich | 12,17 | 12,53 |
| einmalig | 44,44 | 15,02 |

Für BE ist eine einmalige Kalibrierung <b>schlechter als die Naive</b> (44,44 gegenüber 28,22). Die Laufzeit liegt selbst bei täglicher Rekalibrierung im Bereich von Sekunden bis Minuten.

<b>Interpretierbarkeit:</b> Für BE ist der DE-LU-Preis von Tag d das wichtigste Merkmal, und drei der fünf wichtigsten Merkmale sind Preise. Für SE3 kommen Wind, Last und Temperatur unter die ersten fünf. Die Autoren sehen ein Risiko des „Copy-Paste“ ausländischer Preise bei lokalen Extremereignissen, fanden dafür 2024 aber keine Hinweise.

## 6. Was man lernen kann

- <b>Früh veröffentlichte Preise einer eng gekoppelten Zone sind die stärkste Zusatzinformation</b>, größer als jeder Gewinn durch den Modelltyp. Das stützt die EXAA-Befunde und die Cut-off-Forschungsfrage.
- <b>Der Nutzen hängt von der Marktkopplung ab:</b> BE profitiert stark von DE-LU, SE3 wenig. Mehr Zonen sind nicht automatisch besser.
- <b>Extreme Preise brauchen eine eigene Auswertung</b>, weil der Gesamt-MAE sie verdeckt.
- <b>Rekalibrierung zählt:</b> täglich ist am besten, aber wöchentlich kostet LEAR nur etwa 7 % (BE) und 1,5 % (SE3) MAE (eigene Rechnung) und spart viel Rechenzeit.
- Methodisch wiederverwendbar: Giacomini-White auf Tagesbasis, getrennte Auswertung extremer Perzentile, ANC, um zu prüfen, ob ein Modell nur fremde Preise kopiert.

## 7. Kritische Punkte

1. <b>Zahleninkonsistenz SE3:</b> Text, Abstract und Fazit nennen eine MAE-Verbesserung von „9 %“ gegenüber Base (Fazit: 0,9 EUR/MWh bzw. 9,2 %). Tabelle 5 ergibt (11,79 − 10,89) / 11,79 ≈ <b>7,6 %</b> (eigene Rechnung). Die RMSE-Zahl (13,5 %) ist konsistent. Die 9,2 % lassen sich aus den Tabellen nicht reproduzieren. Die Journalversion hat das womöglich korrigiert.
2. <b>„Bestes Modell“ für BE hängt von der Metrik ab:</b> AT/DE-LU/CH liegt beim MAE (10,18 gegenüber 10,22) und sMAPE knapp vorn, aber <b>Ensemble DE-LU hat den besseren RMSE</b> (14,67 gegenüber 14,85). Der Unterschied von 0,04 EUR/MWh ist winzig. Ob er signifikant ist, lässt sich nur grob aus der Heatmap ablesen.
3. <b>„Jeder zusätzliche Markt verbessert BE signifikant“ passt nicht zur Tabelle:</b> DE-LU allein (MAE 10,22) ist besser als AT/DE-LU (10,45). Die Heatmap in Abbildung 2 gibt es nur als Bild. Optisch liegen einige Zellen bei p-Werten nahe 0,05. Die Aussage im Text ist eine Vereinfachung. Am Original prüfen.
4. <b>Die Reihenfolge der Konfigurationen ist inkonsistent:</b> Abschnitt 2.2.1 fügt nacheinander DE-LU, dann AT, dann CH hinzu. In den Ergebnissen ist „Ensemble AT“ der erste Schritt. AT und DE-LU veröffentlichen beide um 10:15, jede Reihenfolge zwischen ihnen ist daher künstlich.
5. <b>Abbildung 4 ist keine Echtzeitauswertung:</b> Die Stufen entstehen, indem getrennt trainierte Konfigurationen Uhrzeiten (10:15, 11:00) zugeordnet werden. Sie zeigt nicht, was ein Modell zu diesen Zeiten tatsächlich hätte liefern können.
6. <b>Verfügbarkeitszeitpunkte nicht geprüft:</b> Das Paper nimmt an, dass Preise ab 10:15 und 11:00 verfügbar sind. Reale Veröffentlichungslatenz auf ENTSO-E und die Veröffentlichungszeiten der Last-, Wind- und Solarprognosen werden nicht diskutiert. Unklar bleibt auch, ob die Open-Meteo-Daten archivierte Prognoseläufe oder nachträglich berechnete Werte sind. Das Paper sagt es nicht.
7. <b>Nur Punktprognosen, ein Jahr, zwei Zielzonen, zwei Modelle.</b> Keine Quantile, keine Kalibrierung, nichts zur Intervallbreite. Die Autoren räumen das teilweise selbst ein.
8. <b>Der Naive-Benchmark ist großzügig:</b> Die wöchentliche Naive (Preis von vor 7 Tagen) ist ein schwacher Benchmark. Verbesserungen sollten gegen Base gelesen werden, das das Paper ebenfalls als „Ensemble Base“ liefert.
9. <b>Überzogene Sprache:</b> Formulierungen wie „truly remarkable gains“ im Fazit sind nicht durch einen ökonomischen Test (z. B. Handelsergebnisse) gedeckt.
10. <b>Laufzeitanomalie:</b> CW365 läuft länger als CW730 (unerklärt).
11. <b>Der Neuheitsanspruch ist zu stark:</b> Das Paper behauptet, die Frage sei „not yet explored“. Ziel et al. (2015), hier nur für LASSO zitiert, nutzten bereits die früher veröffentlichten EXAA-Preise zur Prognose später schließender Märkte (AR-Modelle, 2007 bis 2014). Neu sind das aktuelle Umfeld, Fundamentaldaten, das DNN/LEAR-Ensemble, Interpretierbarkeit und Laufzeit.

## 8. Offene Lücken

- Zielzone <b>DE-LU</b> mit eigener früherer Information (z. B. EXAA) nicht untersucht.
- <b>Probabilistische Prognosen</b> und Quantilbreiten über die Informationsstände fehlen.
- Mehr als drei Informationsstände, feinere Cut-offs und der Veröffentlichungszeitpunkt der Last werden nicht berücksichtigt.
- Nichtlineare Modelle über das DNN hinaus (baumbasierte Verfahren) sowie andere Jahre und Zonen (Ausblick der Autoren).
- Ökonomischer Nutzen (Handelsergebnis) nicht getestet.

## 9. Bezug zum Seminar

- Das Paper bestätigt das <b>Muster</b>: Mit früher veröffentlichten Preisen einer gekoppelten Zone sinkt der Fehler deutlich. Passt zu H1/H2 und zum EXAA-Befund bei Eiser et al.
- <b>Cut-off-Lücke nicht geschlossen:</b> Es werden nur drei Informationsstände verglichen, für Punktprognosen, in BE und SE3, nicht in DE-LU, ohne Quantile. Ob jemand DE-LU über acht Cut-offs mit Quantilbreiten untersucht hat, ist nach Ziel et al. (2015) und Uniejewski & Ziel zu entscheiden.
- Als <b>Methodik</b> übertragbar: Giacomini-White, extreme Perzentile, ANC, Rekalibrierungshäufigkeit als Kontrollfrage.
- Vorsicht in der Argumentation: Einen Sprung durch EXAA zu zeigen und dasselbe für die Last (ENTSO-E) zu behaupten, ist erst nach eigener Auswertung zulässig.
