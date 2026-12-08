# Electricity Price Forecasting Using Machine Learning Techniques (Harikrishnan, Swathy), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/42379174e0aa81faa3efd66c8f9ae6b8 (last edited 2026-11-27T22:41:02.724Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="📌" color="gray_bg">
Quelle: Harikrishnan & Swathy (2025), IEEE WCCEST 2025 (Konferenz), DOI 10.1109/WCCEST66994.2025.11389946. Gelesen: Volltext des IEEE-PDFs im Projekt (Abbildungen nicht angesehen, nur Bildunterschriften). Von Teja nicht geprüft. Einschätzung: geringe Relevanz, nicht als Quelle für die Seminararbeit geeignet. Eigene Rechnungen und Vermutungen sind gekennzeichnet.
</callout>

## 1. Worum geht es

Vergleich von drei Regressionsmodellen (Random Forest, XGBoost, lineare Regression) zur Vorhersage der "System Marginal Price Estimate" SMPEP2 aus Last, Windprognose, früheren Preisschätzungen, Wetter und Kalendermerkmalen. Der Markt wird nicht benannt, der Datensatz stammt aus einem "open-source electricity market repository" mit "mehreren Monaten" Daten. Eine Preisprognose im Sinne von DE-LU Day-Ahead ist es nicht.

## 2. Motivation und angegebene Forschungslücke (aus der Einleitung)

<b>Behauptung der Autoren:</b> Frühere Arbeiten nutzten vorwiegend Black-Box-Modelle. Neu sei die Kombination aus korrelationsbasierter Merkmalsanalyse und einem Benchmarking von drei Regressionsmodellen mit Fokus auf Interpretierbarkeit.

<b>Eigene Einschätzung:</b> Die Lücke ist keine echte Forschungslücke. Korrelationsanalyse plus RF/XGBoost-Vergleich ist Standard (Lago et al., Nr. 4, behandeln das deutlich gründlicher mit Benchmark und Tests). Die Einleitung zitiert zudem Arbeiten, die mit dem Thema wenig zu tun haben (Hindi-Sentimentanalyse \[8\]), und ordnet Marcjasz et al. und Olivares et al. nur kurz ein, ohne sie als Vergleich heranzuziehen.

## 3. Methodik

- Vorverarbeitung: Forward-Fill oder Entfernen fehlender Werte; Zeitmerkmale (Tag, Monat, Jahr, PeriodOfDay), Label-Encoding von Holiday und DayOfWeek.
- Merkmalsauswahl: Pearson-Korrelationsmatrix (Abschnitt III.D) und Feature-Importance aus dem Random Forest (Abschnitt IV.A).
- Modelle: Random Forest (200 Bäume, begrenzte Tiefe), XGBoost, lineare Regression als Baseline. Weitere Hyperparameter nicht angegeben.
- Split: 80 % Training, 20 % Validierung; ob zufällig oder chronologisch, steht nicht im Text. Kein Testset.
- Metrik: ausschließlich R².

## 4. Datenquellen und Informationsstand

- Zielvariable SMPEP2; Eingaben u. a. SystemLoadEA, SystemLoadEP2, SMPEA, Windprognose, Temperatur.
- <b>Eigene Vermutung (aus den Variablennamen, im Text nicht erklärt):</b> "EA" und "EP2" stehen wohl für ex-ante und ex-post. Dann wären SystemLoadEP2 (ex-post-Last) und SMPEA (ex-ante-Preis, ein früher Schätzwert desselben Preises) zum Prognosezeitpunkt nicht oder nur teilweise verfügbar. Das wäre Datenleck bzw. ein Eingang, der das Ziel fast enthält. Der Text sagt nichts dazu, wann die Größen verfügbar sind.
- Der Text nennt die Aufgabe "a day in advance", die Zielgröße ist aber der Ex-post-Preis.

## 5. Kernergebnisse

| Modell | R² Training | R² Validierung | Abstand (eigene Rechnung) |
| --- | --- | --- | --- |
| Random Forest | 0,7309 | 0,6544 | 7,65 Prozentpunkte |
| XGBoost | 0,6173 | 0,5913 | 2,6 Prozentpunkte |
| Lineare Regression | 0,4821 | 0,4727 | 1,0 Prozentpunkte |

Die Autoren schließen, Ensembles seien linearen Modellen überlegen, RF sei am besten. Ein Vergleich mit einer I-SEM-Studie (Liu & Harkin, 2024) steht in Tabelle II, ist aber kein Vergleich auf gleichen Daten.

## 6. Was man lernen kann

Wenig. Bestenfalls als Beispiel, wie man es nicht machen sollte (Leckagerisiko, R² als einziges Maß, keine Benchmarks). Die Referenzen \[13\] (Srivastava et al., Merkmalsauswahl) und \[18\] (Liu & Harkin, Irland) könnten als eigene Quellen interessant sein, ohne dass das hier geprüft wäre.

## 7. Kritische Punkte und Limitationen

- <b>Mögliche Datenlecks</b> durch ex-post-Last und ex-ante-Preis als Eingaben (Vermutung, siehe Punkt 4).
- <b>Merkmalsauswahl vor dem Split auf dem ganzen Datensatz</b> (Korrelation und RF-Importance, Reihenfolge laut Abschnitt IV.A): Information aus der Validierungsmenge fließt in die Auswahl ein.
- <b>Nur R²</b>, kein MAE, RMSE, kein Vergleich mit Naive-Modell, keine Zeitreihenvalidierung, keine Signifikanztests.
- <b>Ungleiche Behandlung der Modelle:</b> Der RF hat 200 Bäume mit begrenzter Tiefe, XGBoost wird nicht genauer beschrieben; kein Tuning dokumentiert.
- <b>Behauptung "RF überfittet nicht" ist durch die Tabelle nicht gedeckt:</b> Der RF hat den größten Abstand zwischen Training und Validierung (7,65 Prozentpunkte gegenüber 2,6 bei XGBoost). Dass XGBoost schon auf dem Training nur 0,6173 erreicht, deutet eher auf Unteranpassung als auf besseres Generalisieren (Vermutung).
- <b>Markt und Zeitraum nicht benannt</b>, Daten "mehrere Monate", nicht reproduzierbar.
- <b>Zitierfehler (am Literaturverzeichnis geprüft):</b> \[1\] ist als Esposito et al. im Text, aber Lucas et al. im Verzeichnis; \[2\] Bessa et al. im Text, Dudek im Verzeichnis; \[15\] Marcjasz, Taylor, Weron statt Marcjasz, Narajewski, Weron, Ziel, Band 122/Art. 106806 statt Band 125/106843 (nach unserer Quelle für Nr. 6); Olivares et al. doppelt (\[7\] und \[14\]), \[14\] mit Band 37(4), 1426-1444, nach unserer Liste ist es 39(2), 884-900; \[8\] bis \[12\] sind fachfremd (Hindi-Sentimentanalyse, Bauwesen, Hassrede, IoT-Intrusion, Instrumentenerkennung); \[3\] ist ein Blogbeitrag.
- Nach Aussage des Textes soll Olivares et al. den RF um "rund 5 %" übertreffen; nicht geprüft.

## 8. Offene Lücken

Kein Markt, keine Zeitreihenvalidierung, keine Probabilistik, keine Fehlermetriken in EUR/MWh, keine Benchmarks, keine Informationsstände.

## 9. Bezug zum Seminar

Praktisch keiner. Weder DE-LU noch Day-Ahead mit klarem Cut-off noch probabilistisch. Nicht als Quelle zitieren. Wert nur als Negativbeispiel für Evaluationsfehler (Leckage, R² als Alleinmetrik), falls in der Seminararbeit ein Absatz zu schwacher Evaluationspraxis nötig ist; dafür wären Lago et al. (Nr. 4) die bessere, zitierfähige Quelle.
