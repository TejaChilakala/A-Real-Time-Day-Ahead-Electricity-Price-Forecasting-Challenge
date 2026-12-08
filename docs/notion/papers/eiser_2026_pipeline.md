# Open, Operational Probabilistic Forecasting Pipeline for Day-Ahead Electricity Prices (DE-LU), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/41b79174e0aa81329c50d4683db07b68 (last edited 2026-11-27T22:40:46.009Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="ℹ️" color="gray_bg">
SSRN-Preprint ([ssrn.com/abstract=6901658](http://ssrn.com/abstract=6901658)), <b>nicht peer-reviewed</b>. Code und Daten: [github.com/philipprisk/DA\_Price\_Forecasting\_Pipeline\_DE\_LU](http://github.com/philipprisk/DA_Price_Forecasting_Pipeline_DE_LU). Alle Zahlen stammen aus dem Paper. Kennzahlen: Evaluationszeitraum 1.12.2025 bis 28.2.2026 (89 Tage, 96 Viertelstunden/Tag).
</callout>

## 1. Worum geht es?

Das Paper baut eine <b>vollständig offene, automatisierte und operativ einsetzbare Pipeline für probabilistische Day-Ahead-Preisprognosen</b> am deutsch-luxemburgischen Markt (EPEX DE-LU). Sie soll als transparente Baseline für künftige Benchmarks dienen.

<b>Forschungslücken, die adressiert werden:</b>

1. <b>Operative Einsetzbarkeit:</b> Fast alle bisherigen DE-Modelle nutzen ENTSO-E-Day-Ahead-Erzeugungsprognosen (Wind/Solar). Diese erscheinen erst <b>nach</b> Auktionsschluss (12:00) und sind daher nicht einsetzbar. Außerdem sind Daten/Code oft nicht offen (weniger als die Hälfte der verglichenen Studien).
2. <b>Viertelstundenmarkt:</b> Seit dem 1.10.2025 gibt es 96 statt 24 Preise pro Tag. Laut den Autoren existiert dafür noch kein probabilistisches Modell.
3. <b>EXAA-Preise:</b> Die Auktion der Energy Exchange Austria (10:15) liegt vor dem EPEX-Schluss (12:00). Ihr Preis wurde bisher nicht in einem regularisierten Regressionsrahmen mit Fundamentaldaten für DE-LU untersucht.

## 2. Motivation und angegebene Forschungslücke (aus der Einleitung)

- <b>Praktische Motivation:</b> DE-LU ist eine der am häufigsten untersuchten Gebotszonen. Erneuerbare erreichten 2024 in Deutschland 54,1 % des Bruttostromverbrauchs (Ziel mindestens 80 % bis 2030), was die Preissensitivität gegenüber dem Wetter erhöht. Seit dem 01.10.2025 wird der Day-Ahead-Markt in 15-Minuten-Intervallen geräumt (96 Preise pro Tag). Prognosen unterstützen Gebotsabgabe, Laststeuerung und Investitionsplanung.
- <b>Warum probabilistisch:</b> Punktprognosen lassen die Unsicherheit unquantifiziert, was für Risikomanagement, Hedging und Gebotsabgabe wichtig ist. Die Autoren verweisen auf Belege, dass Strategien auf Basis probabilistischer Prognosen bis zu 20 % mehr Gewinn erzielen als Strategien auf Basis von Punktprognosen. Der probabilistische Zweig der Literatur ist weiterhin deutlich kleiner als der Punktzweig.
- <b>Vergleichbarkeitsproblem (Abstract):</b> Modelle werden mit studienspezifischen Datensätzen, Zeiträumen und Informationsmengen bewertet, und viele Studien stützen sich auf Prognosen der Erneuerbaren-Erzeugung, die erst nach Auktionsschluss veröffentlicht werden.
- <b>Angegebene Lücke 1, operativer Einsatz:</b> Unter den im Paper betrachteten Studien ist keine für den deutschen Day-Ahead-Markt mit offenen Daten operativ einsetzbar. Vollständige Reproduzierbarkeit von Daten und Code fehlt oft. Die ENTSO-E-Day-Ahead-Erneuerbaren-Prognosen werden erst nach Auktionsschluss veröffentlicht.
- <b>Angegebene Lücke 2, 15-Minuten-Markt:</b> Nach Wissen der Autoren wurde für den 15-Minuten-Markt DE-LU kein probabilistisches Modell entwickelt oder ausgewertet. Stundenergebnisse lassen sich womöglich nicht übertragen, die Kalibrierhistorie ist kurz, und die Verteilung der Viertelstundenpreise ist unerforscht.
- <b>Angegebene Lücke 3, EXAA:</b> Ziel et al. (2015) zeigen, dass EXAA-Preise für EPEX DE&AT helfen, aber nur mit einfachen unregularisierten AR-Modellen und ohne Fundamentaldaten. Mascarenhas et al. (2026) erweitern die Idee auf ein modernes Ensemble mit Fundamentaldaten, aber nur für den belgischen und den schwedischen Markt. Der Wert des EXAA-Preises innerhalb von DE-LU, in einer hochdimensionalen regularisierten Regression mit Fundamentaldaten, ist daher unerforscht.
- <b>Implizite Kritik an bestehender Forschung:</b> Frühere Studien nutzen Information, die vor Gate Closure nicht verfügbar ist, sind nicht reproduzierbar, wurden nicht für die 15-Minuten-Auflösung entworfen und verwenden für die EXAA-Frage schwache Modelle.
- <b>Meine Einschätzung:</b> Die Beschreibung von Ziel et al. und Mascarenhas et al. stimmt mit meiner Volltextlektüre beider Paper überein. Lücke 3 ist eng (regularisiertes Modell, Fundamentaldaten, DE-LU und 15 Minuten zusammen), und weil Ziel et al. bereits den naiven EXAA-Preis für DE&AT als besten fanden, überrascht der Hauptbefund nicht. Lücke 2 ist eine zeitlich begrenzte „to the best of our knowledge“-Behauptung aus einem nicht begutachteten Preprint und sollte gegen Nr. 9 der Leseliste (probabilistisch, DE-LU) geprüft werden. Lücke 1 beruht auf dem eigenen Literaturüberblick der Autoren und der Behauptung, dass ENTSO-E-Erneuerbaren-Prognosen erst nach Schluss erscheinen. Ich habe keine von beiden unabhängig geprüft.
- <b>Ergänzender Hinweis zum Zeitpunkt (aus der Methodik):</b> Die Autoren setzen den EXAA-Auktionsschluss auf 10:15 und planen mit EXAA-Preisen, die „publicly available at approximately 11:15“ sind. Sie begründen das mit der ENTSO-E-Transparenzverordnung (Art. 12.1.D), die verlangt, dass Day-Ahead-Preise spätestens eine Stunde nach Gate Closure veröffentlicht werden, von den Autoren durch direkte Nachfrage bestätigt. Die 11:15 sind daher (meine Lesart) eine fristbasierte Planungszeit für den offenen ENTSO-E-Kanal, keine gemessene Veröffentlichungszeit.

## 3. Methodik

- <b>Stufe 1, Punktprognose: LEAR</b> (LASSO-geschätztes Autoregressionsmodell), pro Viertelstunde ein eigenes Modell. Preise werden mit Median/MAD skaliert und per asinh transformiert. Das Regularisierungsgewicht wird täglich per 5-fach-Kreuzvalidierung bestimmt.
- <b>Stufe 2, Quantile: SQRA</b> (Smoothing Quantile Regression Averaging), nichtparametrisch, Quantile 0,10 / 0,25 / 0,50 / 0,75 / 0,90, Kalibrierfenster 60 Tage, pro Viertelstunde ein eigenes Modell.
- <b>Inputs:</b> Preise (EPEX-Lags d-1, d-2, d-7; EXAA nur für den Prognosetag), Lastprognose (ENTSO-E), Wetter (Wind in 10 m, Solarstrahlung), Kalender.
- <b>Wetter:</b> ICON-D2 (DWD) operativ, ERA5-Reanalyse für die Kalibrierung und als Idealfall. Die Gitterpunkte werden per K-Means in C ∈ \{1, 5, 25\} Cluster aggregiert, ohne Kapazitätsgewichtung.
- <b>Drei Modellvarianten:</b> Fundamental (ab ca. 10:30), EXAA-Enriched und EXAA-Only (beide ab ca. 11:15, also nur ca. 45 Minuten vor Gate Closure).
- <b>Experimentelle Dimensionen:</b> Kalibrierfenster (56/112/364 Tage), räumliche Granularität, EXAA ja/nein, ERA5 vs. ICON-D2.
- <b>Evaluation:</b> MAE, RMSE, Aggregated Pinball Score (APS), Überdeckung (PICP, Kupiec-Test), Giacomini-White-Test, Feature-Wichtigkeit (ANC), Rechenzeit.

## 4. Datenquellen

| Gruppe | Quelle | Auflösung |
| --- | --- | --- |
| Preise (EPEX DE-LU, EXAA DE) | ENTSO-E Transparency Platform | stündlich vor 1.10.2025, danach 15 min (EXAA immer 15 min) |
| Last | ENTSO-E (Systemlast-Prognose) | 15 min, ca. 10:30 |
| Wetter operativ | DWD ICON-D2 (Open Data), ca. 170.000 Gitterpunkte | Solar 15 min, Wind 1 h |
| Wetter Kalibrierung | ERA5 (Copernicus) | 1 h |
| Kalender | Wochentag, Feiertag, Marktregime-Indikator | täglich |

Bewusst weggelassen: Brennstoff- und CO₂-Preise (nur über Lizenzplattformen) sowie ENTSO-E-Erzeugungsprognosen (erscheinen nach Auktionsschluss).

## 5. Kernergebnisse

| Befund | Ergebnis |
| --- | --- |
| <b>EXAA-Preise sind der größte Hebel</b> | MAE sinkt von 11,65–14,30 (Fundamental) auf 7,36–8,63 €/MWh (Enriched). Jedes EXAA-Modell ist laut GW-Test signifikant besser als jedes Fundamental-Modell. |
| <b>EXAA-Only reicht</b> | MAE 7,21–7,78, RMSE 11,30–12,31 €/MWh. Statistisch nicht schlechter als die besten Enriched-Modelle. Im Enriched-Modell trägt EXAA 90,3 der Feature-Wichtigkeit (ANC), alle anderen Gruppen ≤ 8. |
| <b>Pipeline schlägt EXAA-Naive</b> | EXAA-Rohpreis als Prognose: MAE 9,15, RMSE 16,81. EXAA-Only ist 15–21 % besser im MAE und 27–33 % im RMSE. |
| <b>Räumliche Granularität</b> | C = 5 ist am besten und schlägt C = 1 signifikant (ERA5). C = 5 vs. C = 25 ist nicht signifikant. LASSO lernt die Geografie selbst (Solar Süden, Wind Nordwesten). |
| <b>Kalibrierfenster</b> | 364 Tage haben den niedrigsten MAE, ca. 10,5 % besser als 56 Tage (Fundamental, ERA5), obwohl die Daten überwiegend aus dem Stundenmarkt stammen. Das gilt nicht als Beleg für Strukturstabilität. |
| <b>ERA5 vs. ICON-D2</b> | ERA5 ist bei C = 1 und C = 5 besser (0,45 bzw. 0,99 €/MWh), signifikant nur bei C = 5. |
| <b>SQRA-Nachbearbeitung</b> | Verbessert den besten Einzel-MAE nur um ca. 4–5 %. |
| <b>Rechenzeit</b> | Läuft auf einem Laptop. EXAA-Only ca. 0,23 Min./Tag, teuerstes Setup (d364, C = 25) ca. 18–20 Min. |

<b>SQRA-Konfigurationen (Median-Forecast, Tabelle 3):</b>

| Modell | MAE | RMSE | APS |
| --- | --- | --- | --- |
| SQRA ERA5, Fundamental | 11,18 | 17,55 | 4,12 |
| SQRA ICON-D2, Fundamental (einzige ohne EXAA einsetzbare) | 13,00 | 20,32 | 4,88 |
| SQRA ERA5, EXAA-Enriched | 7,48 | 11,68 | 2,80 |
| SQRA ICON-D2, EXAA-Enriched | 8,51 | 13,30 | 3,25 |
| SQRA EXAA-Naive | 8,93 | 15,53 | 3,45 |
| <b>SQRA EXAA-Only</b> | <b>7,46</b> | <b>11,53</b> | <b>2,80</b> |

Überdeckung: Alle Konfigurationen decken <b>zu viel</b> ab (50 %-Intervall: 54–62 %, 80 %-Intervall: 85–87 %), die EXAA-Modelle am stärksten.

## 6. Was man lernen kann

- <b>Operative Einsetzbarkeit als Designprinzip:</b> Nur Daten verwenden, die vor Auktionsschluss wirklich verfügbar sind. Sonst ist die Prognose im Alltag nutzlos.
- <b>Einfach und interpretierbar kann reichen:</b> LASSO mit guter Vorverarbeitung (Robust-Skalierung, asinh) kommt weit, ohne Deep Learning.
- <b>Quantile immer doppelt prüfen:</b> Schärfe (Pinball/APS) und Zuverlässigkeit (Überdeckung, Kupiec) gehören zusammen. Schmaler allein ist nicht besser.
- <b>Der EXAA-Vorsprung ist ein Informationsvorsprung durch den früheren Zeitpunkt</b>, keine Modellleistung. Das Fundamentalmodell ohne EXAA bleibt bei MAE ca. 13 und ist der Teil, den man verbessern kann.

## 7. Kritische Punkte

1. <b>Nur 3 Wintermonate, 89 Tage:</b> nicht saisonrepräsentativ, Preisspanne nur −0,65 bis 358,85 €/MWh, Extremspitzen und tief negative Preise sind nicht getestet. Die Teststärke von GW und Kupiec ist begrenzt.
2. <b>Überdeckung der Intervalle</b> (siehe oben). Vermutete Ursache: SQRA-Fenster von nur 60 Beobachtungen pro Viertelstunden-Modell. Das ist nicht gesichert.
3. <b>Abhängigkeitsrisiko EXAA:</b> Die Prognose ist fast vollständig EXAA-getrieben. Bei einer Entkopplung von EXAA und EPEX könnte sie einbrechen. Die Autoren empfehlen das Fundamentalmodell als Fallback.
4. <b>Wetter-Vergleich methodisch schwach:</b> ICON-D2 nur für 56 Tage Fenster, unterschiedliche Feature-Sets (ERA5: 1 Solarvariable, ICON-D2: direkt und diffus), und es wird der 09:00-UTC-Lauf statt des operativ nutzbaren 06:00-Laufs verwendet. Die Deutung „ERA5 > ICON-D2“ ist spekulativ.
5. <b>Ausreißer:</b> Ein einzelner Extremfehler am 1.1.2026 treibt den RMSE der Konfiguration C = 25, D = 56 auf 31,08 und wird bei Vergleichen ausgeschlossen. Das deutet auf Instabilität des linearen Modells bei vielen Features hin.
6. <b>Kein Vergleich mit anderen Modellen im selben Setting</b> (DDNN, LSTM, QRA/IDR/CP, Gradient Boosting). Die Behauptung „State of the Art“ ist intern, nicht empirisch belegt.
7. <b>Lineares Modell:</b> Nichtlineare Zusammenhänge (z. B. Wetter → Erzeugung) werden nicht abgebildet.
8. <b>Fehlende Inputs:</b> Brennstoff- und CO₂-Preise, Hubhöhen-Wind, Temperatur, Nachbarzonen.

## 8. Offene Forschungslücken (laut Paper und eigener Einordnung)

- <b>Nichtlineare Punktmodelle</b> (Gradient Boosting, neuronale Netze) ins Panel aufnehmen.
- <b>Kombination von SQRA mit IDR und Conformal Prediction</b> (vgl. Lipiecki et al. 2024).
- <b>Bessere Kalibrierung der Intervalle:</b> längeres SQRA-Fenster oder gepoolte statt viertelstundenspezifische SQRA.
- <b>Zusätzliche Features:</b> Temperatur, Hubhöhen-Wind, Nachbarmärkte, Brennstoff-/CO₂-Preise (sofern frei abrufbar).
- <b>Längere Evaluation:</b> alle Jahreszeiten, Extremereignisse, zeitliche Stabilität des EXAA-Vorteils.
- <b>Übertragbarkeit</b> auf andere europäische Day-Ahead-Märkte.
- <b>Strukturelle Frage:</b> Wie verändert sich das Preisverhalten nach der Umstellung auf 15 Minuten?

## 9. Bezug zum Seminar

- Das Paper deckt nur den Cut-off <b>D-1 12:00</b> ab (mit EXAA ab ca. 11:15). Die früheren Cut-offs des Seminars ohne EXAA sind dort nicht untersucht.
- Für diese ist das <b>Fundamentalmodell</b> die relevante Baseline (RMSE ca. 17,5–20, APS 4,12–4,88). Dort liegt der Spielraum für ein eigenes Ensemble und für die Analyse, wie die Quantile über die Cut-offs enger werden.
- Wichtig: Schmalere Intervalle nur zusammen mit Überdeckung und Pinball-Score bewerten.
