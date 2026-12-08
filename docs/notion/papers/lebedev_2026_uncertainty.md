# Analyzing Uncertainty Quantification in Statistical and Deep Learning Models for Probabilistic Electricity Price Forecasting (Lebedev, Das, Pappert, Schlüter), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/42079174e0aa81fd9e07f6fc4287415b (last edited 2026-11-27T22:40:55.141Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="ℹ️" color="gray_bg">
Lebedev, Das (Hochschule Ulm / Universität Ulm), Pappert (TU Dortmund), Schlüter (Hochschule Ulm). <b>IEEE Access, Bd. 14, 2026, S. 52162 bis 52189</b>, DOI 10.1109/ACCESS.2026.3672716, veröffentlicht am 11. März 2026. Gelesene Quelle: das <b>veröffentlichte IEEE-Access-PDF</b> (Volltext; Tabellen 1 bis 3 und Abbildungen 4 und 5 direkt auf den PDF-Seiten gelesen). Tabellen 5 bis 11 und Abbildungen 6 bis 16 (Handel, DM/GW-Tests, PIT-Plots) sind nur aus der Textbeschreibung bekannt. <b>Von Teja noch nicht am Original geprüft.</b> Eigene Nachrechnungen und Einschätzungen sind als solche gekennzeichnet. Code: [github.com/lebeand/uq-epf](http://github.com/lebeand/uq-epf) (PyTorch).

<b>Versionswarnung:</b> Der arXiv-Preprint (2509.19417) ist nicht identisch mit der Journalversion. Ein arXiv-Abstract, den ich früher sah, sagte, LEAR-basierte Modelle schnitten gut ab; der veröffentlichte Abstract sagt, <b>XGBoost-basierte</b> Modelle schnitten gut ab. Nur die Journalversion zitieren und verwenden. (Meine kurze Beschreibung dieses Papers in einer früheren Chatnachricht stammte aus dem arXiv-Abstract und war daher teilweise falsch.)
</callout>

## 1. Worum geht es?

Ein Vergleich von <b>18 probabilistischen Prognosemodellen für stündliche deutsche (DE-LU) Day-Ahead-Preise</b>, getestet vom 01.12.2023 bis 30.11.2024. Frage: Lohnt es sich, in einem verteilungsbasierten tiefen neuronalen Netz (DDNN) <b>Modellunsicherheit</b> zu berücksichtigen (Ensembles, Monte-Carlo-Dropout, Deep Evidential Regression, Conformal Prediction), und wie schneiden diese Varianten gegenüber LEAR- und XGBoost-Punktmodellen in Kombination mit Quantile Regression Averaging (QRA), GARCH oder Conformal Prediction ab? Am Ende kommt eine stilisierte Batteriehandelsauswertung hinzu.

## 2. Motivation und angegebene Forschungslücke (aus der Einleitung)

- <b>Ausgangspunkt:</b> Mehr Erneuerbare und geopolitische Ereignisse (Krieg in der Ukraine) machen die Preise volatiler. Risikomanagement braucht verlässliche probabilistische oder Intervallprognosen, weil Punktprognosen die Unsicherheit aus Modellwahl, Daten und Parameterkalibrierung ignorieren.
- <b>Angegebene Lücke (Behauptung der Autoren):</b>
  1. Bestehende Forschung behandelt meist <b>datenbedingte (aleatorische) Unsicherheit</b>; Unsicherheit aus <b>Modellwahl und Kalibrierung (epistemisch)</b> werde „often overlooked“.
  2. Ihre Einbeziehung (Ensembles, Bayes-Ansätze) erhöht Komplexität und Rechenaufwand, und „it remains to be verified whether the additional effort pays off“.
  3. „To the authors' best knowledge“ gibt es keine tiefere Analyse dieser Frage in der Strompreisprognose.
  4. Sie kündigen außerdem eine Diskussion an, <b>welches Bewertungsmaß angemessen ist</b>.
- <b>Warum Deutschland:</b> volatile Preise mit mehreren Strukturbrüchen, also ein guter Stresstest für Unsicherheitsmethoden.
- <b>Implizite Kritik:</b> Komplexe Unsicherheitsmethoden werden Preismodellen hinzugefügt, ohne zu prüfen, ob sie einfache, günstige Alternativen schlagen.
- <b>Meine Einschätzung:</b>
  - Die Lücke ist plausibel, aber von den Autoren abgesichert („to the best knowledge“). Das Paper selbst baut auf verwandter Arbeit zu Unsicherheit über Punktprognosen auf (Marcjasz et al. DDNN, Lipiecki et al. für das Conformal-Setup). Neu ist der gemeinsame Vergleich an einem DDNN, nicht die einzelnen Methoden. Ich habe die Behauptung nicht gegen Nr. 11, Nr. 12 oder Kath und Ziel (2021) geprüft.
  - Das Design isoliert nicht sauber, ob sich das <i>Modellieren der Modellunsicherheit</i> lohnt. Ensembles und MC-Dropout verändern durch Mittelung auch die Mittelwertprognose. Die Autoren schreiben selbst, dass die Gewinne bei den Punktprognosen aus den Schätzverfahren stammen, nicht aus der Modellierung der Unsicherheit (Diskussion). Die Schlagzeile mischt also einen Varianzreduktionseffekt mit einem Unsicherheitseffekt.
  - Die angekündigte Diskussion des Bewertungsmaßes: Ich habe keine eigene Behandlung gefunden. Sie berichten viele Metriken und schließen, dass kein Modell bei allen gewinnt.
  - Nichts in der Motivation betrifft Informationsstände oder Cut-offs.

## 3. Methodik

- <b>Deep-Learning-Modelle (alle mit derselben Architektur, 2 versteckte Schichten mit je 1.024 ReLU-Einheiten):</b> DDNN (negative Log-Likelihood), Ensembles aus 5 und 10 DDNNs (zufällige Initialisierung; Gauß-Mischung), MC-Dropout mit 10 und 30 Vorwärtsdurchläufen, Evidential Deep Neural Network (EvDNN, Student-t-Vorhersageverteilung) sowie Conformal-Varianten (DDNN-CP, Ens10-CP, MCD30-CP, EvDNN-CP).
- <b>Statistische Modelle:</b> LEAR und XGBoost als Mittelwertprognosen, jeweils mit (a) QRA über vier Mittelwertprognosen mit unterschiedlichen Fensterlängen, (b) einem GARCH-Modell auf den Residuen (24 Stundenmodelle, Normalverteilung), (c) Conformal Prediction. Naiver Benchmark mit historischer Simulation (Gauß).
- <b>Aufteilung:</b> Training 12.10.2018 bis 30.11.2022, Validierung 01.12.2022 bis 30.11.2023, Test 01.12.2023 bis 30.11.2024.
- <b>Trainingsprotokoll:</b> Die neuronalen Netze werden <b>einmal</b> auf dem festen Trainingsset trainiert (Adam, Batchgröße 32, Early Stopping, 10 Läufe gemittelt, Hyperparameter per Optuna TPE mit 200 Versuchen). LEAR und XGBoost werden <b>für jede Prognose auf rollenden Fenstern neu angepasst</b> (LEAR-Fenster 56, 84, 1092 und 1461 Tage, gemittelt). Die LASSO-Strafe und die XGBoost-Hyperparameter wurden einmal nur auf dem 1461-Tage-Fenster abgestimmt und für alle Fenster wiederverwendet.
- <b>Conformal Prediction:</b> absolute Residuen je Stunde als Nonkonformitätsscores, Validierungsset als Kalibrierset, rollendes Fenster der jüngsten Scores derselben Stunde, symmetrische Intervalle.
- <b>Metriken:</b> MAE, RMSE; Intervallmetriken PICP (Überdeckung), MAACE (mittlerer absoluter durchschnittlicher Überdeckungsfehler über nominale Niveaus von 2 bis 98 %), MPIW (Intervallbreite); CRPS approximiert durch den Pinball-Verlust über 99 Quantile (Faktor 2 weggelassen); PIT-Histogramme. Paarweise Diebold-Mariano- und Giacomini-White-Tests auf dem CRPS-Verlust (GW-Instrument <code>z_t = (1, d_t)</code>), über Läufe gemittelt, ohne Korrektur für multiples Testen.
- <b>Handelsauswertung:</b> Batterie mit 2 MWh Kapazität und 90 % Wirkungsgrad, eine Kauf- und eine Verkaufsstunde pro Tag, Limitpreise aus den Grenzen der Vorhersageintervalle, keine Transaktionskosten.

## 4. Datenquellen und Informationsstand

- <b>Quelle:</b> SMARD (Bundesnetzagentur): stündliche DE-LU-Day-Ahead-Preise (EPEX SPOT), Day-Ahead-Lastprognose, Day-Ahead-Prognose Erneuerbarer (Wind und PV), 01.10.2018 bis 30.11.2024. Tage mit fehlenden Lastprognosen wurden entfernt (65 von 2.253 Tagen; alle bis auf 8 wegen des Austritts Österreichs aus der gemeinsamen Gebotszone), die Daten beginnen daher am 12.10.2018.
- <b>151 Eingangsmerkmale:</b> Preise der letzten drei Tage und des gleichen Wochentags der Vorwoche (4 x 24 = 96), Day-Ahead-Lastprognose (24), Day-Ahead-Prognose Erneuerbarer (24), Wochentags-Dummies (7). Meine Prüfung: 96 + 24 + 24 + 7 = 151.
- <b>Informationsstand:</b> Ein impliziter Stand. Die Day-Ahead-Prognosen für Tag d gelten bei der Prognose als verfügbar; der Text verweist auf die EPEX-Auktion um die Mittagszeit, nennt aber keine Uhrzeit für die ÜNB-Prognosen. Keine Nachbarmärkte, keine EXAA, keine alternativen Informationsstände.

## 5. Kernergebnisse

Tabelle 1 (Testjahr, Durchschnitt von 10 Läufen; Einheiten in der Tabelle nicht angegeben, vermutlich EUR/MWh):

| Modell | MAE | RMSE | CRPS | MAACE |
| --- | --- | --- | --- | --- |
| Naive-HS (val) | 24,878 | 36,685 | 9,634 | 9,107 |
| DDNN | 17,209 | 25,684 | 6,392 | 5,286 |
| Ens10 | 16,577 | 24,942 | 6,087 | 2,370 |
| MCD30 | 16,116 | 24,426 | 5,897 | 1,962 |
| MCD30-CP | 16,116 | 24,426 | 5,942 | 1,736 |
| EvDNN | 15,940 | 24,566 | 7,510 | 4,937 (siehe kritischer Punkt 7) |
| LEAR-GARCH | 12,671 | 21,414 | 4,662 | 3,317 |
| LEAR-QRA | 12,671 | 21,414 | 4,670 | 2,865 |
| LEAR-CP | 12,671 | 21,414 | 4,666 | 1,305 |
| XGBoost-GARCH | 12,020 | 20,534 | 4,492 | 5,100 |
| XGBoost-QRA | 12,020 | 20,534 | 4,503 | 3,265 |
| XGBoost-CP | 12,020 | 20,534 | 4,493 | 1,090 |

- <b>Punktprognosen:</b> XGBoost ist am besten (MAE 12,020). Meine Rechnung: 5,1 % niedrigerer MAE als LEAR und 30,2 % niedriger als das DDNN. LEAR selbst liegt 26 % unter dem MAE des DDNN (eigene Rechnung: 12,671 gegenüber 17,209).
- <b>Probabilistische Genauigkeit (CRPS):</b> Die drei XGBoost-Varianten liegen innerhalb von 0,2 % beieinander (4,492 bis 4,503), die LEAR-Varianten bei 4,662 bis 4,670, die DDNN-Familie bei 5,897 bis 6,392 (EvDNN 7,510). XGBoost-GARCH liegt 29,7 % unter dem DDNN (eigene Rechnung).
- <b>Kalibrierung:</b> XGBoost-CP hat den niedrigsten MAACE (1,090), dann LEAR-CP (1,305) und MCD30-CP (1,736). Beim nominalen 90-%-Niveau: PICP von XGBoost-CP 90,87 %, DDNN 81,47 % (überkonfident). MPIW von XGBoost-CP 51,91 gegenüber 58,76 beim DDNN, also etwa 11,7 % schmaler und besser abgedeckt (eigene Rechnung). Alle DL-Modelle sind überkonfident; die Naive und die GARCH-Varianten sind zu breit.
- <b>Modellunsicherheit im DDNN:</b> Ens10 senkt den CRPS um 4,8 %, MCD30 um 7,7 % (eigene Rechnung), den MAE um 6,4 % und den RMSE um 4,9 %. <b>Die 7,4 % (MAE) und 7,7 % (CRPS) im Abstract stammen von verschiedenen Modellen:</b> 7,4 % ist das EvDNN, dessen CRPS um 17,5 % <i>schlechter</i> ist als das des DDNN (eigene Rechnung), 7,7 % ist MCD30. Ensembles und MC-Dropout halbieren außerdem die Standardabweichung zwischen den Läufen.
- <b>Das EvDNN scheitert bei der Unsicherheit:</b> PICP von nur 4,8 % beim 50-%-Niveau und 13,4 % bei 90 %.
- <b>Signifikanz (Tests der Autoren):</b> Die drei XGBoost-Varianten sind statistisch gleichauf und schlagen fast alles außer LEAR-CP und LEAR-QRA; alle DL-Varianten sind statistisch nicht voneinander zu unterscheiden, und Conformal und MC-Dropout „do not yield measurable gains“ beim CRPS gegenüber ihren Basismodellen.
- <b>Handel (nur Text, Tabellen nicht gelesen):</b> Der Gewinn erreicht sein Maximum bei einem modellspezifischen Konfidenzniveau (etwa 50 % bei NN-Modellen, 30 % bei der Naiven, 70 % bei LEAR-GARCH und QRA, 90 % bei LEAR-CP, 60 bis 70 % bei XGBoost). Bei 70 %: Ensemble +3,7 % und MC-Dropout +8,4 % Gewinn gegenüber dem DDNN. Schluss der Autoren: Bessere Intervallprognosen bedeuten nicht zwingend höheren Gewinn.

## 6. Was man lernen kann

- Ein günstiges und starkes probabilistisches Rezept: ein täglich neu angepasstes Punktmodell (LEAR oder XGBoost) plus <b>Conformal-Kalibrierung</b>. Es lieferte die beste Kalibrierung und, zusammen mit GARCH und QRA, den besten CRPS.
- Die Conformal-Konstruktion (stundenspezifische Residuenscores) folgt Lipiecki et al. (Nr. 11) und ließe sich auf unsere LEAR-Baseline setzen.
- <b>Kalibrierung und Schärfe getrennt</b> berichten (PICP/MAACE, MPIW, PIT), neben dem CRPS. Ein Modell kann guten CRPS und schlechte Kalibrierung haben (XGBoost-GARCH: bester CRPS, MAACE 5,1).
- CRPS über 99 Pinball-Quantile ist eine praktische Näherung.
- Mittelung über 10 Läufe und Berichten der Standardabweichungen zeigt, wie instabil einzelne NN-Läufe sind (DDNN-MAACE 5,286 mit SD 2,735).
- Offener PyTorch-Code für alle 18 Modelle und die Datenpipeline.

## 7. Kritische Punkte

1. <b>Ungleiches Rekalibrierungsprotokoll:</b> Die NNs werden einmal auf Daten bis Nov 2022 trainiert (im Testjahr bis zu zwei Jahre veraltet), die statistischen Modelle werden für jede Prognose neu angepasst. Die Autoren räumen das ein. „Die Komplexität von Deep Learning zahlt sich nicht aus“ beschreibt daher dieses Protokoll, nicht die Modellklassen. Es widerspricht auch Lago et al., wo das DNN-Ensemble das LEAR-Ensemble in allen fünf Märkten bei täglicher Rekalibrierung beider schlug; hier liegt der MAE des DDNN 36 % über LEAR (eigene Rechnung).
2. <b>Die Schlagzeile im Abstract wird vom eigenen Test der Autoren nicht gestützt:</b> 7,4 % und 7,7 % stammen von zwei verschiedenen Modellen (EvDNN für den MAE, MCD30 für den CRPS), das EvDNN ist beim CRPS schlechter, und ihr DM-Test findet die DL-Varianten ununterscheidbar.
3. <b>Unsicherheitsmodellierung und Ensembling sind vermengt:</b> Der Gewinn bei der Punktprognose stammt aus der Mittelung, wie die Autoren sagen. Keine Ablation trennt Varianzreduktion von besserer Unsicherheit.
4. <b>Ein Markt, ein Testjahr, stündliche Auflösung:</b> Die Autoren betonen Strukturbrüche 2021 und 2022, testen aber nur Dez 2023 bis Nov 2024. Rankings können periodenspezifisch sein. Die Daten enden vor den 15-Minuten-Day-Ahead-Produkten (01.10.2025).
5. <b>Unklare und inkonsistente statistische Tests:</b> Die Einheit der Verlustreihe (stündlich oder täglich) wird nicht genannt, obwohl Stunden innerhalb eines Tages stark abhängig sind. P-Werte werden über Läufe gemittelt, was kein gültiger gemeinsamer Test ist. Keine Korrektur für multiples Testen (zugegeben, „exploratory“). Die Abbildungsunterschriften nennen 130 Vergleiche je Modellpaar, die Anhangstabellen 100.
6. <b>Die Conformal-Kalibrierung ist mehrdeutig (offene Prüfung):</b> Das Kalibrierset ist das Validierungsjahr, aber die Formeln nutzen ein rollendes Fenster der jüngsten Scores, und die Fensterlänge wird in den von mir gelesenen Abschnitten nicht genannt. Wenn Scores von Testtagen ins Fenster eingehen, werden die Conformal-Modelle online rekalibriert, das DDNN aber nicht, was einen Teil ihres Kalibrierungsvorteils erklären würde. Ich konnte das nicht prüfen; der GitHub-Code würde es klären.
7. <b>Numerische Inkonsistenzen:</b> (a) Der EvDNN-MAACE beträgt im Text „etwa 44 %“, und Tabelle 2 (PICP 4,8 % bei nominal 50 %) passt dazu, aber Tabelle 1 nennt 4,937. (b) „Ensemble reduces MAACE by 3 points (49 %)“: Tabelle 1 ergibt 2,9 Punkte (55 %) für Ens10 (eigene Rechnung); die 3,6 Punkte (67 %) für MC-Dropout passen zu MCD30-CP (5,286 auf 1,736), nicht zu MCD30. (c) „Eight augmentations“ gegenüber neun Modellen in der Liste. (d) Die Naive-Regel nennt für den Vortagspreis nur Dienstag und Freitag. Geringfügig, aber die Zahlen sollten vor dem Zitieren am Code geprüft werden.
8. <b>Abstimmungsasymmetrie:</b> LEAR und XGBoost werden einmal auf dem 1461-Tage-Fenster abgestimmt und für alle Fenster wiederverwendet (Lago stimmt die LASSO-Strafe täglich neu ab); Breite und Tiefe der NNs sind auf 2 x 1024 festgelegt und nie abgestimmt. Der 5-%-Vorsprung von XGBoost vor LEAR kann teilweise darauf beruhen.
9. <b>Die Handelsauswertung ist stilisiert:</b> ein 1-MWh-Zyklus pro Tag, keine Transaktionskosten, und das Konfidenzniveau mit maximalem Gewinn wird je Modell auf dem Testset gewählt. Kein Signifikanztest auf den Gewinnen (soweit ich dem Text entnehmen konnte).
10. <b>Gauß-Annahmen</b> (GARCH normal, Mischungen Gauß) für Preise mit schweren Rändern; das DDNN hat Wahrscheinlichkeitsmasse an den PIT-Grenzen. Von den Autoren anerkannt.
11. <b>Das Scheitern des EvDNN wird mit dem „Zero-Gradient-Problem“ erklärt</b>, was eine Hypothese ist und nicht getestet wurde.
12. <b>Informationsmenge nicht geprüft:</b> ÜNB-Day-Ahead-Last- und Erneuerbaren-Prognosen gelten als verfügbar; der Veröffentlichungszeitpunkt relativ zu Gate Closure und die Prognoseversion in SMARD werden nicht diskutiert.

## 8. Offene Lücken (Ausblick der Autoren und eigene Einschätzung)

- Autoren: andere Märkte; Hybride aus Unsicherheitsmethoden (Ensembles aus MC-Dropout, verteilungsbasierte Modelle mit Conformal-Kalibrierung, Deep Ensembles mit Conformal Prediction); Post-hoc-Kalibrierung „not yet fully explored“; adaptive Ensemblegröße; Familien mit schweren Rändern (Student-t, Skew-t, JSU, generalisierte Hyperbolische) in den GARCH-Modellen; LEAR-Verteilungen als Kalibrierungsanker für NN-Ausgaben; Speicherhandel, wo Unsicherheit eine größere Rolle spielen könnte.
- Nicht abgedeckt: 15-Minuten-Auflösung, Nachbarmärkte oder EXAA, mehrere Informationsstände oder Cut-offs, Veröffentlichungszeitpunkte der Eingaben, rekalibrierte (täglich neu trainierte) NNs im Vergleich.

## 9. Bezug zum Seminar

- <b>Probabilistische Referenz auf deutschen Daten mit offenem Code:</b> XGBoost und LEAR mit Conformal-Kalibrierung sind starke, günstige Baselines für unsere Quantilprognosen und ein direkter Konkurrent für alles Neuronale, was wir bauen. Vergleich mit Isotonic Distributional Regression (Nr. 11) und Conformal-Arbeiten (Nr. 12).
- <b>Lehre zum Protokoll:</b> Alle Modellklassen unter demselben Rekalibrierungsschema vergleichen. Lagos Checkliste (tägliche Rekalibrierung) hätte das NN-Setup hier markiert; das Ranking kippt gegenüber Lagos Ergebnis.
- <b>Auswertungsvorlage:</b> CRPS oder Pinball, PICP/MAACE, MPIW und PIT, dazu DM/GW-Tests. Tägliche Verlustvektoren verwenden (wie bei Lago) und p-Werte nicht über Läufe mitteln.
- <b>Cut-off-Lücke:</b> nicht berührt. Ein impliziter Informationsstand, Eingaben als verfügbar angenommen, stündlich, keine EXAA, keine Nachbarmärkte, und die Daten enden vor den 15-Minuten-Produkten.
