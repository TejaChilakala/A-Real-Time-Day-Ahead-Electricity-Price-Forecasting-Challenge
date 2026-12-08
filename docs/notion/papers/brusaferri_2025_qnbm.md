# From Distributional to Quantile Neural Basis Models: the case of Electricity Price Forecasting (Brusaferri, Ramin, Ballarino), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/42079174e0aa8111914ff9464a1c66f0 (last edited 2026-11-27T22:40:56.913Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="ℹ️" color="gray_bg">
Brusaferri, Ramin, Ballarino (CNR-STIIMA, Mailand). <b>arXiv-Preprint v1 (2509.14113, 17.09.2025)</b>, 7 Seiten. Der Text nennt keinen Veröffentlichungsort, und ich habe nicht geprüft, ob es inzwischen veröffentlicht wurde. Gelesene Quelle: das hochgeladene PDF, Volltext; Tabellen I und II und Abbildungen 1 bis 6 direkt auf den PDF-Seiten gelesen (die Abbildungen sind klein, meine Ablesungen sind daher ungefähr und als solche gekennzeichnet). <b>Von Teja noch nicht am Original geprüft.</b> Eigene Nachrechnungen und Einschätzungen sind als solche gekennzeichnet.
</callout>

## 1. Worum geht es?

Das Paper führt das <b>Quantile Neural Basis Model (QNBM)</b> ein, ein interpretierbares neuronales Netz für probabilistische Day-Ahead-Preisprognosen. Das Netz gibt in einem Durchlauf 99 Perzentile für jede Stunde des Folgetags aus, aufgebaut als Summe merkmalsspezifischer „Shape Functions“ (Idee des Neural Additive Model mit gemeinsamen Basisfunktionen und niedrigrangiger Gewichtsfaktorisierung), trainiert mit dem Pinball-Verlust. Es ist das Quantil-Gegenstück zum früheren NBMLSS-Modell der Autoren (arXiv 2411.13921), das Parameter einer Johnson-SU-Verteilung ausgibt. Test: Deutschland und Belgien, 01.10.2023 bis 30.09.2024, gegen ein verteilungsbasiertes DNN (J-DNN), NBMLSS und ein Quantil-Regressions-DNN (QR-DNN).

## 2. Motivation und angegebene Forschungslücke (aus der Einleitung)

- <b>Ausgangspunkt:</b> Probabilistische Preisprognosen werden von Versorgern, Händlern, Aggregatoren und Großverbrauchern gebraucht. Neuronale Netze (verteilungsbasierte DNNs, Quantil-Regressions-DNNs) sind genau, aber wie sie Eingangsmerkmale in Verteilungsparameter oder Quantile umsetzen, „remains largely inaccessible“ für Praktiker.
- <b>Angegebenes Problem:</b> Diese Undurchsichtigkeit begrenzt den Einsatz in kritischen Entscheidungen. Post-hoc-Erklärungen (Surrogate vom LIME-Typ, Erweiterungen mit Shapley-Werten) liefern nur lokale Näherungen, und eine verlässliche <i>globale</i> Interpretation solcher Netze sei „fundamentally challenging“ (Verweis auf Rudin 2019). Transparenz solle daher in die Architektur eingebaut werden (Neural Additive Models, NAMLSS, NBMLSS).
- <b>Angegebene Lücke:</b> NBMLSS stützt sich weiterhin auf eine parametrische Verteilung (wie das Baseline-DNN). Die Autoren schlagen daher ein <b>nichtparametrisches Quantil-Gegenstück</b> vor, inspiriert von Quantil-GAMs, plus eine rechentechnische Lösung (Matrixfaktorisierung), weil die Abbildung auf viele Quantile über einen mehrstufigen Horizont die Gewichtstensoren schnell wachsen lässt.
- <b>Meine Einschätzung:</b>
  - Die Lücke ist intern zur eigenen Modelllinie der Autoren (NBMLSS, dieselbe Gruppe). Es ist eine methodische Erweiterung, keine Lücke in dem, was das Feld prognostizieren kann. Das Paper behauptet nicht, dass es an Genauigkeit fehlt.
  - Der Interpretierbarkeitsbedarf wird behauptet, nicht gezeigt: keine Nutzerstudie, kein Beispiel, in dem eine Shape Function eine Entscheidung verändert hat. Rudins Argument wird als Stütze zitiert, aber das Paper räumt dann ein, dass die Shape Functions unter Konkurvität (korrelierte Merkmale) und Unterspezifikation leiden, was die Interpretierbarkeitsbehauptung schwächt.
  - Nichts in der Motivation betrifft Informationsstände, Cut-offs oder den Zeitpunkt von Eingaben.

## 3. Methodik

- <b>Architektur:</b> Ein gemeinsames Netz erzeugt nz Basisfunktionen für jedes Eingangsmerkmal; eine lineare Projektion W macht daraus merkmalsspezifische Shape Functions; ein Tensor V kombiniert die Shape Functions zum Quantil für jede Stunde und jedes Quantilniveau (Gl. 1 bis 3). Alles ist additiv, es gibt also keine expliziten Merkmalswechselwirkungen. Niedrigrangige Faktorisierung (Rang 16) von W und V hält den Speicher handhabbar. ReLU-Aktivierungen, Dropout und Reversible Instance Normalisation (RevIN) gegen Verteilungsverschiebung.
- <b>Training:</b> Pinball-Verlust über 99 Perzentile, Adam, max. 800 Epochen, Early Stopping nach 20 Epochen ohne Verbesserung auf einer zufälligen 20-%-Validierungsstichprobe, Batchgröße 128. Hyperparameter auf dem Jahr vor dem Testzeitraum abgestimmt (Optuna für die früheren Modelle; für das QR-DNN ein Gitter über Einheiten, Dropout und Lernrate; QNBM-Einheiten in 32, 64, 128 abgestimmt). <b>Modelle wöchentlich rekalibriert</b> im Testjahr; fünf Neustarts je Modell, Prognosen per Quantilmittelung kombiniert.
- <b>Baselines:</b> J-DNN und NBMLSS (Johnson SU) aus der früheren NBMLSS-Studie übernommen, einschließlich RevIN und Quantilmittelung; QR-DNN neu gebaut (zwei versteckte Schichten, ReLU, Dropout).
- <b>Metriken:</b> PICP (50, 90, 98 %), Kupiec-Test, MAE, CRPS approximiert durch den mittleren Pinball-Verlust über 99 Perzentile, multivariater Diebold-Mariano-Test auf dem CRPS, Kalibrierungsplots.

## 4. Datenquellen und Informationsstand

- Daten der ENTSO-E-Transparenzplattform für Deutschland und Belgien, aufbereitet von Aliyon und Ritvanen (2024) und im NBMLSS-Paper erweitert; stündlich; bis 30.09.2024. Training ab 01.01.2019.
- <b>Eingaben für Tag d:</b> Preise von d-1, d-2 und d-7, die stundenweisen Day-Ahead-Prognosen von Last sowie Wind- und Solarerzeugung für Tag d und zyklische (Sinus- und Kosinus-)Kodierungen von Kalendermerkmalen.
- <b>Informationsstand:</b> Ein impliziter Stand. Veröffentlichungszeitpunkte der ENTSO-E-Prognosen relativ zur Auktion werden nicht diskutiert. Keine Nachbarmärkte, keine EXAA, keine alternativen Cut-offs.

## 5. Kernergebnisse

Tabelle II (Testset; MAE und CRPS in den Einheiten der Tabelle, vermutlich EUR/MWh):

| Markt | Modell | PICP 50 % | PICP 90 % | PICP 98 % | MAE | CRPS |
| --- | --- | --- | --- | --- | --- | --- |
| DE | J-DNN | 54,3 | 91,4 | 97,8 | 10,499 | 3,809 |
| DE | QR-DNN | 40,6 | 83,1 | 95,7 | 10,629 | 3,858 |
| DE | NBMLSS | 53,8 | 91,3 | 97,9 | 10,230 | 3,728 |
| DE | QNBM | 52,2 | 91,1 | 98,1 | 10,411 | 3,789 |
| BE | J-DNN | 48,5 | 89,0 | 97,0 | 13,431 | 4,847 |
| BE | QR-DNN | 40,7 | 84,4 | 96,4 | 13,432 | 4,863 |
| BE | NBMLSS | 48,7 | 87,9 | 97,1 | 12,758 | 4,644 |
| BE | QNBM | 47,3 | 88,9 | 97,9 | 12,826 | 4,653 |

- <b>QNBM erreicht das Niveau der anderen Modelle, schlägt sie aber nicht.</b> Eigene Rechnung: QNBM hat einen um 1,8 % (DE) und 4,3 % (BE) niedrigeren CRPS als das QR-DNN, aber einen um 1,6 % (DE) und 0,2 % (BE) höheren CRPS als NBMLSS. NBMLSS hat in beiden Märkten den niedrigsten MAE und CRPS; in BE liegt sein MAE 5,0 % unter dem des J-DNN (eigene Rechnung).
- <b>Das QR-DNN ist überkonfident:</b> nur etwa 41 % Überdeckung beim 50-%-Niveau und 83 bis 84 % bei 90 %. Die Autoren vermuten Quantil-Overfitting (nicht getestet). QNBM liegt bei 90 und 98 % nah am Nominalwert.
- <b>Signifikanz (meine Lesart von Abb. 1, DM-p-Werte auf dem CRPS, Farbskala 0 bis 0,10):</b> In DE ist nur NBMLSS von J-DNN und QR-DNN unterscheidbar (p etwa 0,03 bis 0,05); QNBM unterscheidet sich von keinem Modell signifikant. In BE sind NBMLSS und QNBM beide signifikant besser als J-DNN und QR-DNN und untereinander nicht verschieden. Die Richtungskonvention der Heatmap wird nicht genannt, daher als ungefähr behandeln.
- <b>Ränder:</b> Die Autoren berichten, dass die beiden nichtparametrischen Modelle nicht die sehr großen negativen oder nahezu null liegenden Preisspitzen zeigen, die in den Quantilen der verteilungsbasierten Modelle auftreten (Abb. 4, eine visuelle Stichprobe aus dem DE-Testset).
- <b>Interpretation (Abb. 5 und 6):</b> Shape Functions für die 5-%- und 95-%-Quantile in DE über den Tag. Die Autoren lesen daraus: Erneuerbaren-Prognosen sind weniger wichtig, Lasteffekte sind in Spitzenstunden steiler, und die fünf Neustarts liefern ähnliche Shape Functions.

## 6. Was man lernen kann

- Ein neuronales Modell, das <b>99 Perzentile in einem Durchlauf</b> mit Pinball-Verlust ausgibt, ist machbar und in diesem Aufbau so genau wie die parametrischen Alternativen.
- Direkte Quantilnetze können schlecht kalibriert sein (QR-DNN-Überdeckung 41 % bei 50 %), Kalibrierungsprüfungen oder nachträgliche Conformal-Kalibrierung sollten daher nicht ausgelassen werden.
- Shape Functions je Quantilniveau sind ein Weg zu zeigen, <i>welche Eingaben das untere oder obere Quantil antreiben</i> und in welcher Stunde. Das ist die Art Erklärung, die der Betreuer gewünscht hat (warum Quantile über die Cut-offs schmaler werden), setzt aber ein neuronales additives Modell voraus.
- Das Ensemblen von fünf Neustarts per Quantilmittelung ist Standard und günstig.

## 7. Kritische Punkte

1. <b>Kein Genauigkeitsgewinn, kleine Unterschiede:</b> QNBM ist beim CRPS 0,2 % bis 1,6 % schlechter als NBMLSS und 1,8 % bis 4,3 % besser als das QR-DNN. Ein Testjahr, zwei Märkte, fünf Neustarts. Keine Streuung über die Läufe berichtet.
2. <b>Die Baselines sind nicht identisch aufgebaut:</b> J-DNN- und NBMLSS-Zahlen stammen aus dem früheren Paper und enthalten RevIN und Quantilmittelung; beim neu gebauten QR-DNN erwähnt der Text RevIN nicht, und es wurde per Gittersuche über einen anderen Raum abgestimmt als QNBM. Der QNBM-Vorteil gegenüber dem QR-DNN kann teilweise von RevIN oder der Abstimmung kommen.
3. <b>Interpretierbarkeit wird nur qualitativ gezeigt:</b> Shape Functions für zwei Quantilniveaus in einem Markt, nach Augenmaß beurteilt. In der Größe von Abb. 5 und 6 wirken die meisten nahezu geradlinig (meine Lesart kleiner Vorschaubilder), was bedeuten würde, dass die nichtlineare Flexibilität kaum genutzt wird und eine lineare Quantilregression dieselben Effekte zeigen könnte. Die Autoren räumen Konkurvität, Unterspezifikation und ungetestete Merkmalswechselwirkungen ein und empfehlen von Experten gewählte Merkmale und Ensembles.
4. <b>Rein additive Struktur:</b> Preise hängen von Wechselwirkungen ab (zum Beispiel Last gegen Erneuerbaren-Einspeisung). Das Modell kann sie nicht explizit abbilden.
5. <b>Die Aussage zu Preisspitzen an den Rändern ist anekdotisch:</b> Sie beruht auf einer visuellen Stichprobe (Abb. 4), ohne randspezifische Metrik.
6. <b>Die Definition der Punktprognose fehlt:</b> Der MAE wird für Modelle berichtet, die nur Quantile ausgeben, aber der Text sagt nicht, wie eine Punktprognose abgeleitet wird (Median? Mittel der Perzentile?). Das ist wichtig für jedes Design „Punktprognose aus den Quantilen“.
7. <b>Quantil-Crossing</b> bei 99 unabhängigen linearen Ausgaben wird nicht diskutiert; es wird keine Monotoniebedingung und kein Sortierschritt erwähnt.
8. <b>Wöchentliche Rekalibrierung und ein stündliches Setting vor den 15 Minuten;</b> die Daten enden im Sep 2024.
9. <b>Unklare Berichterstattung:</b> Die Zahlen in Klammern in Tabelle II (neben jedem PICP-Wert) werden im Text nicht definiert (ich vermute Kupiec-Testergebnisse, kann es aber nicht bestätigen); das Modell heißt an manchen Stellen QNMB und an anderen QNBM; die Abstimmung wird an einer Stelle als Optuna und an anderer als Gittersuche beschrieben.
10. <b>Informationsmenge nicht untersucht:</b> ENTSO-E-Day-Ahead-Last- und Erneuerbaren-Prognosen gelten als verfügbar; ihr Veröffentlichungszeitpunkt relativ zur Auktion wird nicht geprüft.
11. <b>Starke Selbstzitation und kein Peer Review:</b> Drei der wichtigsten Bausteine sind eigene frühere Arbeiten der Autoren (NBMLSS, die konformalisierten NN-Ensembles, die Datensatzerweiterung); dies ist ein arXiv-Preprint.

## 8. Offene Lücken (Ausblick der Autoren und eigene Einschätzung)

- Autoren: Konkurvität (Annäherung der Rashomon-Menge, automatische Merkmalsauswahl), mehr Regularisierung und architektonische Verbesserungen, andere Märkte und Anwendungen.
- Nicht abgedeckt: Genauigkeitsverbesserungen, 15-Minuten-Auflösung, mehrere Informationsstände oder Cut-offs, Wechselwirkungen zwischen Merkmalen, eine quantitative Bewertung der Interpretierbarkeit, kohärente Punktprognosen aus den Quantilen.

## 9. Bezug zum Seminar

- <b>Als Modell niedrige Priorität:</b> Ein neuronales Netz bringt zur Cut-off-Frage nichts, und das Paper zeigt keinen Genauigkeitsgewinn gegenüber einfacheren neuronalen Baselines, geschweige denn gegenüber LEAR oder Gradient Boosting (die Lebedev et al. bei täglicher Neuanpassung auf deutschen Daten stärker fanden).
- <b>Möglicher Einsatz zur Erklärung:</b> Wenn der Betreuer eine Erklärung will, warum Quantile über die Cut-offs schmaler werden, sind Shape Functions je Quantil und Stunde eine Option. Eisers Merkmalsbeiträge (ANC) oder ein lineares Quantilmodell bieten bereits einen einfacheren Weg, und die oben genannten Interpretierbarkeitsvorbehalte gelten.
- <b>Warnung für die Idee „erst Quantile, dann Punktprognose daraus“:</b> Eine 99-Perzentile-Ausgabe ist genau das Gitter, das man bräuchte, aber das Paper sagt nicht, wie es seine Punktprognose ableitet, und sein QR-DNN-Baseline war stark überkonfident. Die Kalibrierung müsste geprüft werden, bevor man dem Mittelwert traut.
- <b>Cut-off-Lücke:</b> nicht berührt.
