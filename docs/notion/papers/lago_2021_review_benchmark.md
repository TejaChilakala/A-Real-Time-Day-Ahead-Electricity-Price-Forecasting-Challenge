# Forecasting day-ahead electricity prices: A review of state-of-the-art algorithms, best practices and an open-access benchmark (Lago, Marcjasz, De Schutter, Weron), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/42079174e0aa8185a970f14d29f23aaf (last edited 2026-11-27T22:40:52.870Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="ℹ️" color="gray_bg">
Lago (TU Delft, EnergyVille, VITO), Marcjasz und Weron (Wroclaw University of Science and Technology), De Schutter (TU Delft). Gelesene Quelle: die <b>arXiv-Version v2 (2008.08004v2, 21.12.2020)</b>, nicht die Journalversion (Applied Energy 293, 116983, wie in der Leseliste angegeben). Zusammenfassung auf Basis des Volltexts, Tabellen direkt gelesen. <b>Von Teja noch nicht am Original geprüft.</b> Eigene Nachrechnungen und Einschätzungen sind als solche gekennzeichnet.
</callout>

## 1. Worum geht es?

Ein Review- und Benchmark-Paper zur <b>Punktprognose von Day-Ahead-Strompreisen</b>. Es leistet drei Dinge: (1) Es gibt einen Überblick über statistische, Deep-Learning- und Hybridmethoden seit 2014, (2) es schlägt <b>Best Practices</b> und eine Checkliste zur Bewertung neuer Methoden vor, und (3) es stellt einen <b>offenen Benchmark</b> bereit: fünf Datensätze (je sechs Jahre), zwei quelloffene Referenzmodelle (LEAR und DNN, plus jeweils Ensembles) mit ihren Prognosen und die Python-Bibliothek epftoolbox. Die Benchmark-Modelle werden anschließend auf allen fünf Datensätzen ausgewertet.

## 2. Motivation und angegebene Forschungslücke (aus der Einleitung)

- <b>Ausgangspunkt:</b> Mehr Erneuerbare machen die Preise volatiler und schwerer vorhersagbar. Fortschritte in der Preisprognose sind schwer nachzuverfolgen, weil, wie für alle großen Reviews angegeben, Studien unterschiedliche Datensätze, Software und Fehlermaße nutzen und statistische Strenge vermissen lassen.
- <b>Angegebene Probleme der bestehenden Forschung:</b>
  1. <b>Widersprüchliche ML-gegen-Statistik-Schlüsse:</b> Studien, die fortgeschrittene statistische Methoden vorschlagen, vergleichen sie nur mit einfachem ML und finden die Statistik besser. Studien, die ML-Methoden vorschlagen, vergleichen sie nur mit einfachen statistischen Modellen und finden ML besser.
  2. <b>Zu kurze Testzeiträume:</b> Oft vier Wochen oder sogar eine Woche, was Sondertage ignoriert und für ein Jahr nicht repräsentativ ist. Die Teststichproben sind zudem auf einen Markt beschränkt.
  3. <b>Nicht reproduzierbar:</b> fehlende Train/Test-Aufteilung, fehlende Modelleingaben, fehlende Datensatzbeschreibungen.
  4. <b>Schwache oder fehlende Benchmarks:</b> Neue Deep-Learning-Methoden werden mit einfacheren ML-Methoden verglichen, nicht mit Modellen auf dem Stand der Technik und nicht untereinander. Hybridmodelle (Zerlegung, Merkmalsauswahl, Clustering, Optimierung) werden selten mit etablierten Modellen verglichen, und der Beitrag ihrer einzelnen Komponenten wird nicht analysiert. Genauigkeitsmetriken sind teils unangemessen, Signifikanztests werden selten genutzt.
  5. Die Deep-Learning-Zahlen: 28 Deep-Learning-Paper in fünf Jahren (2016: 1, 2017: 0, 2018: 11, 2019: 16) und mehr als 100 Hybrid-Paper, laut den eigenen Scopus-Suchen der Autoren.
- <b>Angegebene Lücke und Antwort:</b> Wegen dieser Probleme sei „not clear which methods perform well“. Sie fordern (a) quelloffene Implementierungen einfacher, aber starker Methoden, (b) frei verfügbare Benchmark-Datensätze mit langen Testzeiträumen und (c) Best Practices.
- <b>Meine Einschätzung:</b> Die Lücke ist durch den eigenen langen Literaturüberblick der Autoren gut gestützt, aber ich habe die kritisierten Studien nicht einzeln geprüft. Es gibt einen eingebauten Interessenkonflikt: Die Autoren benchmarken Methoden, die sie oder ihre Gruppen entwickelt haben (siehe kritischer Punkt 1), die Frage „welche Methode ist Stand der Technik“ wird also teilweise durch ihre eigene Auswahl beantwortet. Der Review deckt nur Punktprognosen ab, probabilistische Prognosen (unsere Seminaraufgabe) liegen außerhalb seines Umfangs.

## 3. Methodik

- <b>Modelle:</b> LEAR (parameterreiches ARX-Modell, mit LASSO geschätzt, asinh-Varianzstabilisierung, tägliche Rekalibrierung, Lambda je Rekalibrierung per hybridem, günstigerem Verfahren als Kreuzvalidierung) und ein DNN (Feed-forward, 4 Schichten, ein Modell mit 24 Ausgaben, Adam; Hyperparameter und Merkmale vorab mit dem Tree-structured Parzen Estimator optimiert, 1500 Iterationen). 247 verfügbare Eingangsmerkmale für LEAR, 241 für das DNN.
- <b>Ensembles:</b> LEAR-Ensemble = arithmetisches Mittel über vier Kalibrierfenster (8 Wochen, 12 Wochen, 3 Jahre, 4 Jahre). DNN-Ensemble = Mittel von vier DNNs aus vier Läufen der Hyperparametersuche.
- <b>Auswertungsdesign:</b> die letzten 104 Wochen (zwei Jahre) jedes Datensatzes als Testzeitraum, tägliche Rekalibrierung, rollende Fenster. Hyperparameter werden vor dem Testzeitraum auf einem separaten Validierungsset gewählt.
- <b>Metriken:</b> rMAE (MAE geteilt durch den MAE der wöchentlichen Naive, Preis von vor 7 Tagen), MAE, MAPE, sMAPE, RMSE. Signifikanz über den multivariaten Giacomini-White-Test (L1-Norm des 24-Stunden-Fehlervektors, einseitig, als Heatmaps dargestellt).
- <b>Rechenzeit</b> für die tägliche Rekalibrierung, gemessen auf einem Laptop (Intel i7-6920HQ).

## 4. Datenquellen und Informationsstand

| Markt | Datensatzzeitraum | Testzeitraum | Exogene Day-Ahead-Prognosen |
| --- | --- | --- | --- |
| Nord Pool | 2013 bis 2018 | 27.12.2016 bis 24.12.2018 | Last, Wind |
| PJM (COMED) | 2013 bis 2018 | 27.12.2016 bis 24.12.2018 | Systemlast, zonale COMED-Last |
| EPEX-BE | 2011 bis 2016 | 04.01.2015 bis 31.12.2016 | Last und Erzeugung in Frankreich |
| EPEX-FR | 2011 bis 2016 | 04.01.2015 bis 31.12.2016 | Last und Erzeugung in Frankreich |
| EPEX-DE | 2012 bis 2017 | 04.01.2016 bis 31.12.2017 | zonale Last (Amprion), Wind und Solar der drei größten ÜNB |

Alle Preise sind stündlich. Preise stammen von ENTSO-E oder der Börse, Prognosen von den Webseiten der ÜNB oder Börsen.

<b>Eingaben jedes Modells für Tag d:</b> Preise von d-1, d-2, d-3, d-7, die Day-Ahead-Prognosen der beiden exogenen Variablen für d, d-1 und d-7 und eine Wochentags-Dummy.

<b>Informationsstand:</b> Ein impliziter Stand: Die Day-Ahead-Prognosen für Tag d gelten am Tag d-1 als verfügbar. Es wird keine Uhrzeit genannt, und es werden keine alternativen Informationsstände verglichen.

## 5. Kernergebnisse

Tabelle 3 (Testzeiträume siehe oben), Ensembles:

| Markt | rMAE DNN-Ens. | rMAE LEAR-Ens. | MAE DNN-Ens. | MAE LEAR-Ens. | MAE-Gewinn DNN-Ens. (eigene Rechnung) |
| --- | --- | --- | --- | --- | --- |
| Nord Pool | 0,403 | 0,420 | 1,667 | 1,738 | 4,1 % |
| PJM | 0,439 | 0,476 | 2,779 | 3,013 | 7,8 % |
| EPEX-BE | 0,573 | 0,604 | 5,821 | 6,140 | 5,2 % |
| EPEX-FR | 0,533 | 0,543 | 3,910 | 3,980 | 1,8 % |
| EPEX-DE | 0,377 | 0,395 | 3,441 | 3,609 | 4,7 % |

- <b>Das DNN-Ensemble ist in allen fünf Märkten das genaueste Modell</b> nach rMAE und MAE, und die Autoren berichten es als statistisch signifikant besser als jedes andere Modell (Giacomini-White-Heatmaps).
- <b>Ensembles schlagen Einzelmodelle:</b> Das LEAR-Ensemble ist signifikant besser als jedes einzelne LEAR-Modell, und das DNN-Ensemble schlägt das beste einzelne DNN in allen fünf Märkten.
- <b>Das RMSE-Ranking ist nicht einheitlich:</b> Bei den Ensembles hat LEAR den niedrigeren RMSE in EPEX-BE (15,974 gegenüber 16,127) und EPEX-FR (10,676 gegenüber 11,738). Die Autoren stellen den RMSE als weniger relevant zurück.
- <b>Rechenzeit je täglicher Rekalibrierung:</b> LEAR 1 bis 10 Sekunden, LEAR-Ensemble 20 bis 25 Sekunden, DNN 2 bis 5 Minuten, DNN-Ensemble 8 bis 20 Minuten. LEAR ist 30- bis 100-mal günstiger und die empfohlene Option, wenn eine Entscheidung innerhalb von Sekunden nötig ist.
- <b>Befunde zu Metriken:</b> MAPE ist unzuverlässig. In EPEX-DE ist er etwa zehnmal größer als sMAPE (95,76 % gegenüber 14,19 % für das DNN-Ensemble) wegen Preisen nahe null und negativer Preise. MAE und rMAE ordnen Modelle identisch (sie unterscheiden sich nur durch den naiven Nenner, rMAE dient also dem Vergleich über Datensätze).

## 6. Was man lernen kann

<b>Die Checkliste der Autoren für angemessene EPF-Forschung</b>, direkt als Qualitätsmaßstab für unsere eigene Arbeit nutzbar:

- Testdatensatz von mindestens einem Jahr, als letztes Segment der Daten gewählt, ohne Überlappung mit Trainings- oder Validierungsdaten
- Vergleich mit quelloffenen Modellen auf dem Stand der Technik, mit Angabe der Rechenkosten
- offene Datensätze und offener Code, Aufteilung, Daten und Eingaben ausdrücklich angegeben
- mehr als ein Markt
- rMAE als eine der Genauigkeitsmetriken (nie MAPE allein), statistische Tests der Unterschiede
- tägliche Rekalibrierung statt einer Schätzung für den ganzen Testzeitraum
- Hyperparameter vorab auf einem Validierungsset gewählt, nicht auf dem Testset

Weitere übertragbare Punkte:

- <b>Ensembles von Kalibrierfenstern</b> (einige kurze plus einige lange) schlagen jedes einzelne Fenster, und selbst ein arithmetisches Mittel hilft. Die Ensemblegröße sollte bei Daten mit schweren Rändern klein bleiben (etwa 4 bis 10).
- <b>Der tägliche Giacomini-White-Test auf dem 24-Stunden-Verlustvektor</b> (L1) ist der Standardweg zum Vergleich von Prognosen. Die univariate Stundenvariante zeigt, wo im Tagesverlauf ein Modell gewinnt.
- <b>Rechenzeit zählt:</b> Ein Modell, das mehr als 30 bis 60 Minuten braucht, ist für den Spotmarkt kaum nutzbar. Ein langsameres Modell sollte dann besser sein als alle Modelle auf dem Stand der Technik, ein schnelleres besser als LEAR.

## 7. Kritische Punkte

1. <b>Die Autoren benchmarken ihre eigenen Methoden:</b> Das DNN stammt von Lago, De Ridder und De Schutter (2018), LEAR von Uniejewski, Nowotarski und Weron (2016), die Fensterensemble-Idee von Marcjasz, Serafin und Weron (2018) und Hubicka, Marcjasz und Weron (2019). Lago, Marcjasz, De Schutter und Weron sind Autoren dieses Papers. „Stand der Technik“ wird durch die eigene Lesart der Literatur der Autoren bestimmt, eine unabhängige Bestätigung fehlt.
2. <b>Veralteter Benchmark, stündlich, Punktprognosen:</b> Die Daten enden 2016 bis 2018, vor den 15-Minuten-Produkten, der Aufspaltung der Zone DE-LU und den neueren Regimen mit negativen Preisen. Der deutsche Testzeitraum (2016 bis 2017) schließt Österreich ein. Ob die Rangfolge DNN vor LEAR heute noch gilt, zeigt das Paper nicht.
3. <b>Die deutschen Eingaben decken nur einen Teil des Systems ab:</b> Zonale Last eines ÜNB (Amprion) sowie Wind und Solar von drei der vier ÜNB. Ob diese Prognosen tatsächlich vor Gate Closure veröffentlicht wurden, wird nicht geprüft. Eiser et al. behaupten, die ENTSO-E-Erneuerbaren-Prognosen erschienen erst nach Auktionsschluss, was für jeden Benchmark eine Warnung ist, der Day-Ahead-Prognosen als verfügbar annimmt.
4. <b>Nur Punktprognosen:</b> Die Best Practices (Kalibrierung, Überdeckung, geeignete Scoring-Regeln) für probabilistische Prognosen, die unsere Aufgabe braucht, sind nicht abgedeckt.
5. <b>Der DNN-Vorteil ist klein und metrikabhängig:</b> 1,8 % bis 7,8 % niedrigerer MAE (eigene Rechnung) und beim RMSE für BE und FR nicht besser. Das Argument der Autoren für lineare Metriken (Kosten sind linear im Preis) ist vernünftig, aber nicht die einzige Sicht, weil Spitzen das Risiko dominieren.
6. <b>Die beiden Modelle sind unterschiedlich abgestimmt:</b> LEAR optimiert Lambda bei jeder täglichen Rekalibrierung neu, während die DNN-Hyperparameter und -Merkmale einmal vor dem zweijährigen Testzeitraum festgelegt werden (die Gewichte werden täglich neu trainiert). Der Vergleich behandelt die Anpassungsfähigkeit ungleich.
7. <b>Statistische Aussagen beruhen auf Heatmaps:</b> Ich konnte die p-Werte nicht aus dem Text ablesen. Eine Korrektur für multiple Vergleiche über die vielen Modellpaare und fünf Märkte wird nicht erwähnt.
8. <b>Die Checkliste ist für ein Seminar streng:</b> „Mehrere Märkte“ und „mindestens ein Jahr Testdaten“ lassen sich in einer vierwöchigen Live-Challenge nicht erfüllen. Eine Abweichung muss benannt und begründet werden.
9. <b>Die Rechenzeiten stammen von einem Laptop von 2016</b> und sind als nichtdeterministische Bereiche angegeben. Sie zeigen relative, nicht absolute Kosten.

## 8. Offene Lücken (Ausblick der Autoren und eigene Einschätzung)

- Langfristige saisonale Komponenten wurden aus Gründen der Einfachheit aus LEAR ausgelassen.
- Andere Hybridmodelle wurden weder untereinander noch mit LEAR und DNN verglichen, das beste Hybridmodell bleibt daher unbekannt.
- Probabilistische Prognosen, multivariate gegenüber univariater Modellierung und Intraday- oder Ausgleichspreise liegen außerhalb des Papers.
- Nicht abgedeckt: 15-Minuten-Auflösung, Marktdesign nach 2018, Verfügbarkeitszeitpunkte der Eingaben, mehrere Informationsstände oder Cut-offs.

## 9. Bezug zum Seminar

- <b>Grundlage der Pipeline, auf der wir aufbauen:</b> Eiser et al. und Mascarenhas et al. nutzen beide LEAR und dessen Aufbau aus diesem Paper. Mascarenhas nutzt zusätzlich das DNN und das Fensterensemble (deren Fenster 56, 112, 365 und 730 Tage gegenüber 56, 84, 1092 und 1456 Tagen hier).
- <b>Kontrast zu Eiser et al.:</b> Lago et al. finden, dass die Mischung kurzer und langer Fenster jedes einzelne Fenster schlägt und dass tägliche Rekalibrierung zählt. Eiser et al. finden das längste getestete Fenster (364 Tage) auf nur 89 Tagen Daten am besten. Es lohnt sich, das im eigenen Setting zu testen.
- <b>Checkliste als Designstandard:</b> Eiser et al. erfüllen sie nicht (89 Tage, ein Markt, kein Vergleich mit anderen Modellfamilien), was Teil unserer Lücke ist. Für unser Paper lassen sich tägliche Rekalibrierung, Hyperparameter vorab, rMAE neben MAE, ein Giacomini-White-Test auf Tagesverlustvektoren, berichtete Laufzeit und offener Code erfüllen. Ein Testjahr und mehrere Märkte lassen sich nicht erfüllen, und das sollte benannt werden.
- <b>Benchmark-Rolle:</b> Das DNN ist die natürliche nichtlineare Referenz für unser neuronales Kontrollmodell. Der Nenner der wöchentlichen Naive in rMAE ist derselbe, den Mascarenhas verwendet.
- <b>Cut-off-Lücke:</b> nicht berührt. Dieses Paper nutzt einen impliziten Informationsstand und prüft nie, wann Eingaben veröffentlicht werden, die Frage „wie ändert sich die Information über die Cut-offs“ bleibt also offen.
