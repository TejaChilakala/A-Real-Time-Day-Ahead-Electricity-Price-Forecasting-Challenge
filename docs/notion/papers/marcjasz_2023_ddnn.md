# Distributional neural networks for electricity price forecasting (Marcjasz, Narajewski, Weron, Ziel), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/42079174e0aa81179420e86e9926b91c (last edited 2026-11-27T22:40:58.787Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="📎" color="gray_bg">
Marcjasz, G., Narajewski, M., Weron, R., Ziel, F. (2023). Distributional neural networks for electricity price forecasting. Energy Economics 125, 106843. arXiv 2207.02832 (v2, 10.12.2022, hier gelesen).<br /><b>Quelle dieser Zusammenfassung:</b> Volltext des arXiv-PDF. Tabellen 1 und 2 aus dem extrahierten Text gelesen; Abbildungen 4, 5 und 6 auf den PDF-Seiten angesehen (Ablesungen aus Abbildungen sind ungefähr); Abbildung 7 nicht angesehen. Journalversion nicht geprüft. Eigene Rechnungen sind mit „eigene Rechnung“ gekennzeichnet. Von Teja noch nicht geprüft.
</callout>

## 1. Worum geht es?

Probabilistische Day-Ahead-Preisprognose für den deutschen Markt (stündlich, 24 Preise pro Tag, 01.01.2015 bis 31.12.2020). Die Autoren ersetzen die Ausgabeschicht eines Feed-forward-DNN durch eine parametrische Verteilung (Normalverteilung mit 2 Parametern, Johnson SU mit 4) und trainieren per Maximum Likelihood. Dieses verteilungsbasierte DNN (DDNN) wird gegen ein naives Bootstrap-Modell, LEAR + QRA/QRM und ein Punkt-DNN + QRA/QRM verglichen. Vier unabhängige Hyperparametersuchen liefern vier Netze je Typ, die durch zwei einfache Ensemble-Schemata kombiniert werden.

## 2. Motivation und angegebene Forschungslücke (aus der Einleitung)

<b>Was die Autoren sagen:</b>

- Der Handel braucht probabilistische Prognosen; Risikomanagement (z. B. Value-at-Risk, das ein Quantil ist) lässt sich mit Punktprognosen nicht betreiben.
- Die Literatur zur Punktprognose ist breit, die zur probabilistischen „much scarcer“ (mit Verweis auf die Reviews von Nowotarski und Weron 2018, Ziel und Steinert 2018, Hong et al. 2020).
- Probabilistische EPF besteht überwiegend aus Quantilregression (QRA), Bootstrapping von Residuen der Punktprognose und einigen RNN-basierten Modellen. Die einzigen bestehenden verteilungsbasierten Netze in der Energieprognoseliteratur nutzen Mischungen von Normalverteilungen mit CNN/GRU- oder RNN-Strukturen, die sie als komplex bezeichnen.
- Behauptete Lücke: Trotz der Einfachheit, in TensorFlow von einem Punkt- zu einem verteilungsbasierten Netz überzugehen, sei das DDNN in der EPF „has not been utilized yet“. Sie beanspruchen, die Ersten zu sein, die es betrachten, die Ersten in der EPF mit Johnson SU, und dass die Methode einfach, interpretierbar und quelloffen ist.
- Implizite Kritik an früheren Arbeiten: Hybride oder komplexe Modelle vermeiden oft einen richtigen Vergleich mit etablierten Benchmarks (Verweis auf Lago et al. 2021), daher vergleichen sie mit LEAR und einem DNN, den beiden dort empfohlenen Benchmarks.

<b>Eigene Einschätzung:</b>

- Die Lücke ist eng und teils definitorisch. Brusaferri et al. (2020) nutzten bereits ein Mixture-Density-RNN, also ein verteilungsbasiertes Netz, „zuerst“ gilt also nur für die einfache Feed-forward-Variante mit einer parametrischen Familie. Das spätere Paper Nr. 8 (Brusaferri et al. 2025) baut genau auf dieser Linie auf, was stützt, dass die Idee 2022 neu war, nicht aber, dass die Lücke heute noch offen ist.
- Die Motivation betrifft Methodenneuheit, nicht Information oder Zeitpunkt. Nichts im Paper fragt, welche Information zu welchem Cut-off verfügbar ist. Es berührt unsere Cut-off-Frage also nicht.
- Das Risikomanagement-Argument wird behauptet, nicht getestet. Das Fazit spricht von „important implications for managing portfolios“, aber es gibt keinen VaR-Backtest und keine Handels- oder Portfolioauswertung. Belege sind CRPS, MAE, RMSE und der Kupiec-Test für 50-%- und 90-%-Intervalle.
- „Einfach“ ist relativ: Das abgestimmte DDNN braucht 4 x 2048 Hyperparameter-Iterationen plus tägliches Neutraining (siehe Abschnitt 7).

## 3. Methodik

- Architektur: 2 versteckte Schichten, multivariate Ausgabe mit S = 24 Verteilungen (eine je Stunde), identische versteckte Schichten für DNN und DDNN, nur die Ausgabeschicht unterscheidet sich. Verlust: negative Log-Likelihood (DDNN), MAE (Punkt-DNN). Adam, Early Stopping mit Geduld 50, Batchgröße 32, max. 1500 Epochen, 20 % der gemischten Daten als Validierung im rollenden Neutraining.
- Regularisierung: L1 auf versteckten Schichten und Gewichten, optionales Dropout und L1 auf jedem Verteilungsparameter einzeln.
- Hyperparametersuche (Optuna): Eingabeauswahl (14 Indikatoren), Dropout, 16 bis 1024 Neuronen je Schicht, Aktivierung, L1-Raten, Lernrate. Hybrides Schema: 13 Rekalibrierungen auf 28-Tage-Batches innerhalb der 1456 Tage (1092 Training, 364 Validierung), 4-mal mit je 2048 Iterationen wiederholt. Das Out-of-Sample-Fenster beginnt am Tag nach den Validierungsdaten.
- Ensembling der vier Läufe: pEns (vertikal: gleichgewichtete Mischung der vier Verteilungen) und qEns (horizontal: Mittelung jedes Quantils). Die Mischung kann sehr breit oder bimodal werden, die Quantilmittelung bleibt unimodal und schärfer.
- Benchmarks: naive (Preis von D-1 oder D-7 je nach Wochentag, Bootstrap der In-Sample-Residuen); LEAR mit dem Lago-et-al.-Mittel über Kalibrierfenster von 56, 84, 1092 und 1456 Tagen; QRA (Quantilregression auf den vier einzelnen Punktprognosen) und QRM (auf deren Ensemblemittel), beide mit 182-Tage-Fenster und 99 Perzentilen; Punkt-DNN mit denselben Eingaben und derselben Abstimmung.
- Auswertung: MAE (mit dem Median der Vorhersageverteilung), RMSE (mit dem Mittelwert), CRPS approximiert durch den durchschnittlichen Pinball-Verlust über 99 Perzentile, Kupiec-Test je Stunde des Tages für 50-%- und 90-%-Intervalle (Anzahl der Stunden von 24, die bei 5 % bestehen), einseitige Diebold-Mariano-Tests auf der L1-Norm der täglichen CRPS-Verlustvektoren.

## 4. Daten und Informationsstand

- Eingaben: Day-Ahead-Preise von D-1, D-2, D-3, D-7; Day-Ahead-Lastprognose für D (plus D-1, D-7); Day-Ahead-Prognose Erneuerbarer für D (Wind onshore + offshore + Solar; plus D-1); EUA-, Kohle-, Gas- und Ölschlusskurse von D-2; Wochentags-Dummies.
- Die Autoren geben an, dass die Prognose an D-1 „vor der Day-Ahead-Auktion“ mit Information „um 11:30 MEZ“ erstellt wird, weshalb Brennstoffe und EUA mit Lag 2 eingehen. Sie prüfen die Veröffentlichungszeiten der Last- und Erneuerbaren-Prognosen nicht. Das ist dieselbe ungeprüfte Annahme wie bei Lago, Lebedev und Brusaferri (siehe offene Prüfungen in [Literatur.md](http://Literatur.md)).
- Kein EXAA-Preis, keine Preise von Nachbarmärkten, nur ein Informationsstand.
- Auflösung: stündlich. Der 15-Minuten-Day-Ahead-Markt (seit 01.10.2025) liegt außerhalb der Daten.
- Testzeitraum: Out-of-Sample 27.12.2018 bis 31.12.2020, davon gehen die ersten 182 Tage in die QRA-Kalibrierung, sodass 554 Auswertungstage bleiben (eigene Rechnung: 736 Tage minus 182 = 554, konsistent). Er schließt 2020 ein (COVID, negative Preise), aber nicht die Preiskrise 2021 bis 2022.

## 5. Kernergebnisse

Tabelle 1 (wie gedruckt; Prozentwerte eigene Rechnung):

| Modell | MAE | RMSE | CRPS | Kupiec 50 % (bestandene Stunden) | Kupiec 90 % |
| --- | --- | --- | --- | --- | --- |
| naive | 9,336 | 14,358 | 3,585 | 21 | 23 |
| LEAR-Ens (Punkt) | 4,372 | 6,375 | n. v. | n. v. | n. v. |
| LEAR-QRA | 4,161 | 6,676 | 1,575 | 10 | 8 |
| LEAR-QRM | 4,285 | 6,788 | 1,662 | 6 | 3 |
| DNN-Ens (Punkt) | 3,610 | 5,850 | n. v. | n. v. | n. v. |
| DNN-QRA | 3,668 | 5,845 | 1,399 | 6 | 10 |
| DNN-QRM | 3,670 | 5,821 | 1,412 | 9 | 8 |
| DDNN-N-pEns | 3,663 | 5,962 | 1,351 | 2 | 6 |
| DDNN-N-qEns | 3,670 | 5,962 | 1,348 | 13 | 20 |
| DDNN-JSU-pEns | 3,542 | 6,146 | 1,304 | 1 | 4 |
| DDNN-JSU-qEns | 3,564 | 6,174 | 1,299 | 14 | 13 |

- Probabilistische Genauigkeit (CRPS): DDNN-JSU-qEns ist am besten (1,299). Eigene Rechnung: 17,5 % niedriger als LEAR-QRA (1,575), etwa 7 % niedriger als DNN-QRA (1,399), 3,6 % niedriger als das normale DDNN-qEns (1,348). Das Paper sagt, JSU sei „ca. 3 bis 4 %“ besser als normal, konsistent. Die DM-Heatmap (Abbildung 6) zeigt die JSU-qEns-Spalte gegen jedes andere Modell auf dem 0-bis-5-%-Niveau signifikant, mit der schwächsten Zelle gegen JSU-pEns (ungefähr von der Farbskala abgelesen). QRA schlägt QRM sowohl bei LEAR als auch beim DNN.
- Einzelne Läufe unterscheiden sich stark: Der CRPS weicht zwischen den vier Hyperparametersätzen eines Modells um bis zu 10 % ab. Ensembling ist daher für das Ergebnis wesentlich, kein Detail.
- Neuronale Netze schlagen LEAR auch bei Punktmetriken: eigene Rechnung: Der MAE von DNN-Ens ist 17,4 % niedriger als bei LEAR-Ens (3,610 gegenüber 4,372), der RMSE 8,2 % niedriger (5,850 gegenüber 6,375).
- <b>Aus der Verteilung abgeleitete Punktprognosen (relevant für unsere Quantil-zuerst-Idee):</b>
  - Median-basierter MAE: DDNN-JSU-pEns hat den besten MAE insgesamt (3,542, eigene Rechnung: 1,9 % unter dem Punkt-DNN-Ens). Die Autoren betonen, dass DDNN-JSU der einzige Ansatz ist, der das Punkt-DNN-Ensemble beim MAE schlägt.
  - Mittelwert-basierter RMSE: Die DDNNs sind schlechter als jedes andere NN-Modell. Eigene Rechnung: JSU-qEns 6,174 liegt 5,5 % über DNN-Ens (5,850) und 6,1 % über DNN-QRM (5,821); normal 5,962 liegt 1,9 % und 2,4 % darüber. Das Paper schreibt „ca 2 % (normal) und 7 % (JSU) schlechter“; die JSU-Zahl lässt sich aus Tabelle 1 nicht reproduzieren (wir erhalten 5 bis 6 %), die „7 %“ sollten daher nicht ohne Prüfung zitiert werden.
  - Bei LEAR dasselbe Muster: Der Mittelwert der QRA-Quantile ergibt einen RMSE von 6,676 gegenüber 6,375 beim direkt geschätzten LEAR-Ens (eigene Rechnung: 4,7 % schlechter), während der MAE (Median) besser ist (4,161 gegenüber 4,372, 4,8 % besser). Beim DNN liegen QRA-Mittelwerte gleichauf mit dem direkten Punkt-DNN (5,845 gegenüber 5,850).
- Kalibrierung (Kupiec): schlecht für alle Modelle. QR-basierte Verfahren bestehen höchstens in 10 von 24 Stunden, die pEns-DDNNs in 1 bis 6 Stunden, die qEns-DDNNs in 13 bis 20. Der naive Benchmark, nach jeder Genauigkeitsmetrik das schlechteste Modell, hat die beste Überdeckung (21 und 23 Stunden). Guter CRPS bedeutet also nicht gute unbedingte Überdeckung.
- Hyperparameter (Tabelle 2): Die vier Läufe enden in sehr unterschiedlichen Konfigurationen (z. B. JSU Lauf 1: 565 und 962 Neuronen, Lauf 2: 940 und 58); Softplus wird in der ersten Schicht häufig gewählt, Dropout und Gewichtsregularisierung fast nie. Durchgehend gewählte Eingaben: Preise von D-1 und D-2, DA-Last- und RES-Prognosen von D, RES von D-1, jüngster Gaspreis (Abbildung 7 nicht angesehen, aus dem Text übernommen).

## 6. Was man lernen kann

- Eine verteilungsbasierte Ausgabeschicht ist ein günstiger Weg, aus einem Punkt-DNN eine vollständige Vorhersageverteilung zu bekommen, und sie verbesserte den CRPS in diesem Setting um etwa 7 % gegenüber QRA auf demselben Netz (eigene Rechnung).
- Johnson SU erfasst Schiefe und schwere Ränder stündlicher Preise besser als die Normalverteilung (sichtbar in den In-Sample-Histogrammen, Abbildung 3).
- Das Ensemblen von vier Netzen per Quantilmittelung stabilisiert die Ergebnisse; einem einzelnen Netz ist nicht zu trauen (10 % Streuung).
- Das Paper liefert direkte Evidenz zur Ableitung von Punktprognosen aus einer Vorhersageverteilung: Der Median funktioniert, der Mittelwert kostet RMSE (siehe unten).

## 7. Kritische Punkte und Limitationen

- <b>Evidenz gegen den Mittelwert-aus-Verteilung-Weg für den RMSE:</b> In diesem Paper liefert der Verteilungsmittelwert einen schlechteren RMSE als die Punktprognose. Ein plausibler Grund (eigene Hypothese, hier nicht getestet): Die JSU-Ränder sind sehr breit, und der Mittelwert reagiert stark darauf. Abbildung 4 stützt das visuell: In der Beispielwoche im September 2020 reicht das JSU-98-%-Intervall um die Preisspitze am 15.09. auf etwa 700 bis 750 EUR/MWh, während die realisierte Spitze unter 200 liegt (ungefähre Ablesung aus der Abbildung, die y-Achse dieses Panels reicht von 0 bis 600+ gegenüber 0 bis 200 bei den anderen Panels). Ob der Mittelwert genau darauf empfindlich ist, bleibt offen.
- <b>Das Punkt-DNN wurde mit MAE trainiert</b> (Abschnitt 4.3.3), nicht mit MSE. Sein guter RMSE (5,850) ist daher kein RMSE-optimierter Baseline-Wert. Ein direkt auf MSE trainiertes DNN könnte beim RMSE besser abschneiden, was den Abstand zum Verteilungsmittelwert vergrößern würde. Nicht getestet.
- <b>Protokoll:</b> Die Hyperparameter wurden einmal auf 2015 bis 2018 abgestimmt, die Netze täglich auf einem rollenden Fenster von 1456 Tagen neu trainiert. Der Vergleich mit LEAR ist bei der Rekalibrierung einigermaßen fair (LEAR wird ebenfalls täglich neu angepasst), anders als im Setting von Lebedev et al. (Nr. 7), wo die NNs einmal trainiert wurden. Das passt zur Idee, dass das Trainingsprotokoll die Rangfolge zwischen NN und LEAR bestimmt, aber Märkte und Zeiträume unterscheiden sich, daher ist das nur eine vorsichtige Beobachtung.
- <b>Statistik:</b> Die DM-Tests sind einseitig und paarweise, ohne Korrektur für multiples Testen über die vielen in Abbildung 6 gezeigten Paare. DM wird nur auf den CRPS angewandt, nicht auf MAE oder RMSE. Unterschiede bei RMSE und MAE sind daher nicht auf Signifikanz getestet. Nur vier Ensemblemitglieder, ein Testzeitraum, ein Markt.
- Der Abstract sagt, der Ansatz „significantly outperforms state-of-the-art benchmarks“; das gilt für den CRPS, aber beim RMSE ist das DDNN schlechter als die Benchmarks. Der Abstract sagt das nicht.
- Die Kalibrierung ist schlecht (Kupiec), was der Abstract nicht erwähnt; das CRPS-Ranking und das Überdeckungsranking widersprechen sich.
- Das Fazit verknüpft die Ergebnisse mit dem Portfolio-Risikomanagement, ohne eine risikobasierte Auswertung.
- Die Annahme einer Information um 11:30 MEZ wird genannt, aber nicht geprüft (Veröffentlichungszeiten der ENTSO-E-Last- und RES-Prognosen).
- Der Testzeitraum endet 2020: keine Krisenzeit, nicht das Regime negativer Preise der späteren Jahre, nur stündliche Auflösung.

## 8. Offene Lücken (aus diesem Paper ersichtlich)

- Keine Auswertung unter mehreren Informationsständen oder Cut-offs.
- Keine 15-Minuten-Auflösung; die Skalierung auf 96 Ausgaben pro Tag wird nicht untersucht.
- Keine Auswertung aus der Verteilung abgeleiteter Punktprognosen gegen ein MSE-trainiertes Netz.
- Keine risikobasierte oder Handelsauswertung.
- Weder EXAA- noch grenzüberschreitende Information genutzt.

## 9. Bezug zum Seminar

- Cut-off-Frage: nicht behandelt, ein Informationsstand mit ungeprüfter Annahme (wie Nr. 4, 7, 8). Schließt die Lücke nicht.
- Quantil-zuerst-Punktprognose (Tejas Idee): Dieses Paper ist die direkteste Evidenz in der Leseliste. Median-Weg: funktioniert (bester MAE). Mittelwert-Weg: schlechterer RMSE als die direkte Punktprognose, sowohl beim DDNN als auch bei LEAR + QRA. Ob die Challenge die Punktprognose nach MAE oder RMSE bewertet, ist daher wichtig; die Metrik muss in den Energy-Arena-FAQs geprüft werden. Zählt der RMSE, braucht die Quantil-zuerst-Idee einen direkten Vergleich auf unseren eigenen Daten, bevor sie begründet ist.
- Vergleichbarkeit der Baseline: Das LEAR-Protokoll von Marcjasz et al. (Mittel über Kalibrierfenster, QRA mit 182 Tagen) gehört zur selben Linie wie die Eiser-Baseline (LEAR + SQRA), was dieses Paper zu einer natürlichen methodischen Referenz für den Benchmark macht.
- Johnson SU als parametrische Familie ist ein Kandidat für unser eigenes verteilungsbasiertes Modell, mit dem oben genannten Vorbehalt zur Randbreite.
