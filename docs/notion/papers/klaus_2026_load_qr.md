# Day-Ahead Load Forecasting in DE-LU using Linear Quantile Regression (H. Klaus, SS 2026), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/41b79174e0aa810ab71afe38e0c973a9 (last edited 2026-11-27T22:40:40.532Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="ℹ️" color="gray_bg">
Seminararbeit SS 2026 (KIT, Lehrstuhl für Energiewirtschaft, Autorin Hannah Klaus, Abgabe 15.07.2026), <b>kein peer-reviewtes Paper</b>. Evaluation live auf der Energy Arena (Challenge ID 22, DE-LU, 7.6. bis 7.7.2026, 30 Tage). Alle Zahlen stammen aus der Arbeit.
</callout>

## 1. Worum geht es?

Die Arbeit entwickelt ein <b>probabilistisches Day-Ahead-Lastprognosemodell für DE-LU</b> auf Basis slot-spezifischer <b>linearer Quantilsregression (QR)</b> und betreibt es live in der Energy-Arena-Challenge. Sie fragt:

1. <b>RQ1:</b> Ist slot-spezifische lineare QR für probabilistische Day-Ahead-Lastprognosen geeignet?
2. <b>RQ2:</b> Welche Rolle spielen Wetter- und Temperaturdaten?
3. <b>RQ3:</b> Wie robust ist das Modell gegenüber dem Saisonwechsel im Live-Betrieb?

Das Ergebnis ist bewusst kritisch: Das Modell war in der Entwicklung gut, fiel über den gesamten Zeitraum aber hinter den Naive-Benchmark zurück. Die Arbeit zerlegt die Fehler in nachvollziehbare Ursachen.

## 2. Methodik

- <b>Architektur:</b> 96 Viertelstunden-Slots × 5 Quantile (0,10 / 0,25 / 0,50 / 0,75 / 0,90) = <b>480 lineare QR-Modelle</b>, jeweils unabhängig geschätzt. Ausgaben werden auf nicht-negativ und monoton geordnet gezwungen.
- <b>Training:</b> 90-Tage-Rolling-Window, Pipeline zustandslos (täglich vollständiges Neufitten), Outlier-Filterung. Täglicher Cron-Job mit Retry bis Marktschluss. Konfiguration eingefroren am 6.6.2026.
- <b>24 Features in vier Gruppen:</b>
  - Kalender: zyklische Kodierung von Wochentag, Monat, Tag im Jahr, Wochenende, Feiertag, Brückentag.
  - Wetter: bevölkerungsgewichtete Temperaturprognose, Temperatur², Temperaturänderung, Heiz- und Kühlgradtage (hdd16, cdd18).
  - Interaktionen Temperatur × Kalender (z. B. temp\_x\_weekend).
  - Autoregressive Terme: Lags (1, 7, 14 Tage), robuster Median-Lag, gleitende Mittelwerte.
- <b>Entwicklung in Versionen:</b> Der wichtigste Schritt war der Wechsel von stündlichen globalen Modellen mit Interpolation zu nativer 15-Minuten-Auflösung (ca. fünffache Stichprobe, sinnvolle Quantilspreizung). Version 4 ergänzte Feiertage aus den zwei Vorjahren im Training, Version 5 stabilisierte die Features.
- <b>Metriken:</b> Weighted Interval Score (WIS, primär), Linear Quantile Score, MAE des Medians, Coverage bei 50 % und 95 %, jeweils gegen den NaiveBenchmark der Plattform.

## 3. Datenquellen

| Gruppe | Quelle | Auflösung |
| --- | --- | --- |
| Last (Training und Ground Truth) | SMARD (Modul 5000410, DE-LU) | 15 min |
| Temperatur (Prognose und Historie) | Open-Meteo API | 15 min (96 Slots) |
| Kalender | Wochentage, Feiertage, Brückentage | täglich |
| Evaluation | Energy Arena, Challenge 22 | täglich |

## 4. Kernergebnisse

| Kennzahl | Modell | NaiveBenchmark |
| --- | --- | --- |
| WIS gesamt | 2.148,35 | 1.466,03 |
| Coverage 50 % (Plattform) | 33,61 % | 33,4 % |
| Coverage 95 % (Plattform) | 62,15 % | 67,92 % |
| WIS Woche 1 | 2.203,06 (Platz 7 von 8) | 1.453,87 |
| WIS Woche 2 | 1.856,45 (Platz 5 von 8) | 1.238,26 |

In der Entwicklungsphase lag das Modell nach Angabe der Arbeit ca. 25 % besser als der NaiveBenchmark (WIS).

<b>Drei getrennte Fehlerursachen:</b>

1. <b>Post-Holiday-Unterschätzung</b> (7.–8.6.: 8.000–10.000 MW zu niedrig): Die Lag-Features tragen die niedrige Last der Feiertage in den ersten Werktag hinein. Gegenmittel laut Arbeit: tagtyp-spezifische Lags (Montag auf den Freitag statt auf den Sonntag beziehen).
2. <b>Concept Drift im Saisonwechsel:</b> Das von März bis Mai geprägte Trainingsfenster kodiert ein höheres Lastniveau als der Frühsommer. Ab Mitte Juni systematische Überschätzung um 5.000–10.000 MW, getragen vor allem von den Lags. Abendfehler nach ca. 20:00 Uhr (Coverage unter 25 %).
3. <b>Externer Datenfehler am 30.6.:</b> Die Open-Meteo-API lieferte konstant 21,0 °C für alle 96 Slots statt eines Tagesgangs. Das Modell überschätzte die Abendlast um 4.500–6.100 MW. Es gab keine Eingabevalidierung.

<b>Zwei weitere Defekte, die die Arbeit selbst aufdeckt:</b>

- <b>Zeitstempelfehler:</b> Die Lokalisierung nach Europe/Berlin war über die Sommerzeitumstellung vom 29.3. nicht definiert. Dadurch fiel die Temperatur still auf eine monatliche Klimatologie zurück. Die instabilen Temperaturkoeffizienten (hdd16, temp\_sq, cdd18) sind daher eher dieser Fehler als echter Drift.
- <b>Falsche Quantilsniveaus:</b> Eingereicht wurden 0,10/0,90 statt der Challenge-Vorgabe 0,025/0,975. Der Effekt auf den WIS ist gering (8,8 %). Die Coverage ist aber gegen den wahren Wert zu lesen: das q10–q90-Band deckte 60,46 % statt 80 % ab, das q25–q75-Band 35,08 % statt 50 %.

<b>Befund Dispersion:</b> Die Intervalle sind zu schmal, und zwar symmetrisch (Überschreitung unten/oben ca. 19–20 % beim 80-%-Band). Der Median ist also nicht systematisch verzerrt. Das Quantilspektrum ist zudem überproportional zum Median hin komprimiert.

<b>Feature-Befund:</b> Nur lag\_1d ist auf dem 5-%-Niveau signifikant. Die Temperaturfeatures haben große Effektgrößen, aber hohe Unsicherheit (wenige Beobachtungen pro Slot, korrelierte Prädiktoren).

## 5. Was man lernen kann

- <b>Fehler, die man erklären kann, sind mehr wert als ein undurchsichtiger Erfolg.</b> Nur so entsteht ein priorisierter Weg zur Verbesserung.
- <b>Lags tragen die Prognose, brechen aber an Kalender-Diskontinuitäten</b> (Feiertage, Brückentage). Kalendervariablen allein fangen das nicht ab.
- <b>Feste Rolling-Windows sind bei Saisonwechsel anfällig.</b> Mechanismen gegen Drift gehören in einen Dauerbetrieb.
- <b>Kleine Stichproben pro Slot</b> (90 Beobachtungen) machen äußere Quantile instabil.
- <b>Live-Betrieb braucht Eingabevalidierung</b> (z. B. Mindest-Tagesgang der Temperatur, Plausibilitätsgrenzen) und Tests für Zeitumstellungen.
- <b>Quantilsniveaus und Coverage immer gegen die tatsächlich eingereichten Niveaus prüfen.</b>

## 6. Kritische Punkte

1. <b>Nur 30 Tage, ein einziger Lauf, ein einziges Modell.</b> Für die Aussage „nicht robust gegenüber Saisonwechsel“ gibt es keinen Vergleich mit einem adaptiven Modell oder kürzerem Fenster. Die Drift-Erklärung ist eine plausible, aber ungetestete Hypothese.
2. <b>Die Drift-Evidenz ist teilweise konfundiert.</b> Die Arbeit selbst räumt ein, dass der Zeitstempelfehler einen Teil des vermeintlichen Drifts erklärt. Übrig bleibt der Lag-Bias. Das wird nicht durch ein Experiment getrennt.
3. <b>Eingereichtes Modell weicht von der Spezifikation ab</b> (Quantilsniveaus). Die Coverage-Zahlen der Plattform (33,61 % / 62,15 %) stimmen nicht mit den neu berechneten (35,08 % / 60,46 %) überein, und die Gründe dafür werden nur teilweise erklärt.
4. <b>Der NaiveBenchmark wird nicht definiert.</b> Dass nur lag\_1d signifikant ist, legt nahe, dass das Modell im Kern eine Persistenz mit Korrekturen ist. Das erklärt vermutlich den fehlenden Vorsprung, wird aber nicht belegt.
5. <b>Datumsangaben prüfen:</b> Der 23.6.2026 ist ein Dienstag, nicht ein Montag, und Pfingsten 2026 war am 24./25.5. Die Einordnung als „erster Werktag nach dem langen Pfingstwochenende“ ist damit nicht nachvollziehbar.
6. <b>Verweise uneinheitlich:</b> Der Text verweist für die Behebung der Fehler auf Section IV.B, dort stehen aber nur Ausblick und Limitationen. Die Behebung ist nicht dokumentiert.
7. <b>Keine Vergleichsmodelle</b> (Gradient Boosting, GAM, TSO-Prognose) und kein Vergleich mit der ENTSO-E-Lastprognose.
8. <b>Beschränkte Wetterbasis:</b> Eine einzelne Punktprognose von Open-Meteo, keine Ensemble-Unsicherheit.

## 7. Offene Lücken (laut Arbeit und eigener Einordnung)

- <b>Adaptive Fenster und Online-Learning</b> gegen Concept Drift.
- <b>Tagtyp-spezifische Lags</b> (Montag auf den Freitag).
- <b>Meteorologische Ensembles</b> statt einer Punktprognose, um Wetterunsicherheit in die Intervalle zu bringen.
- <b>Konforme Kalibrierung</b> der Intervalle über ein kurzes, rollendes Validierungsfenster.
- <b>Eingabevalidierung</b> und Fallback auf Klimatologie bei unplausiblen Daten.
- <b>Nichtlineare Modelle</b> (QGAM, QRNN, Boosting) für Lasten unterhalb der Netzebene.
- <b>Test über einen vollen Jahreszyklus</b> statt 30 Tagen.

## 8. Bezug zum Seminar

- Gleiche Plattform (Energy Arena), gleicher Lehrstuhl, gleiche Zone und gleiche 15-Minuten-Auflösung wie das Preis-Paper, aber <b>ein anderes Prognoseziel</b>: die Last, nicht der Preis.
- Die Last ist im Preis-Paper ein <b>Input</b> (ENTSO-E-Lastprognose, Feature-Wichtigkeit im Fundamentalmodell 30,9). Für frühe Cut-offs, an denen sie noch nicht vorliegt, ist eine eigene Lastprognose ein möglicher Ersatz.
- <b>Unterdispersion</b> (zu schmale Intervalle) hier steht der <b>Überdeckung</b> (zu breite Intervalle) im Preis-Paper gegenüber. Beide nutzen kleine Fenster pro Slot und Quantile.
- Der Befund „schmaler ist nicht besser“ gilt für die Analyse der Quantile über die Cut-offs.
