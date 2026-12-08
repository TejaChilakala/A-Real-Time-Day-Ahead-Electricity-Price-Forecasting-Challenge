# Probabilistic Forecasting of Day-Ahead Electricity Prices in Germany: A Hybrid Deep Learning and Mixture Distribution Approach (Wang, Hua, Zhou, Zheng), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/42379174e0aa8159bb06c58c0a276a8c (last edited 2026-11-27T22:41:00.597Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="📌" color="gray_bg">
Quelle: Wang, Hua, Zhou, Zheng (2026), IEEE EEM 2026 (Konferenz), DOI 10.1109/EEM68581.2026.11589616. Gelesen: Volltext des IEEE-PDFs im Projekt, Tabellen I und II sowie Abbildungen 3 und 4 am PDF angesehen. Alle Aussagen sind von Teja noch nicht geprüft. Eigene Rechnungen sind mit "eigene Rechnung" markiert.
</callout>

## 1. Worum geht es

Probabilistische Day-Ahead-Prognose für DE-LU auf Basis von 15-Minuten-Preisen. Zweistufiger Ansatz: (1) ein Informer-Netz (Transformer mit ProbSparse-Attention) liefert einen Punktforecast p̂ₜ, (2) die Residuen εₜ = Pₜ − p̂ₜ werden mit einer bedingten zero-inflated skewed-t-Verteilung modelliert (Dirac-Masse bei Preis 0 plus Skew-t). Zero-Inflation-Wahrscheinlichkeit πₜ und Schiefe λₜ hängen über GLM-Linkfunktionen von Residuallast, EE-Erzeugung und Last ab.

## 2. Motivation und angegebene Forschungslücke (aus der Einleitung)

<b>Behauptung der Autoren:</b> Bestehende probabilistische Modelle, besonders Standard-Deep-Learning, treffen vereinfachende Annahmen, die in Märkten mit hohem EE-Anteil nicht halten. Konkret: (a) viele Modelle nutzen stetige Verteilungen und erfassen den Punktmasse-Effekt bei exakt 0 EUR/MWh nicht, (b) Hybridmodelle behandeln die zeitvariable, asymmetrische Schiefe (negative Preise vs. positive Spitzen) unzureichend. Außerdem wollen sie statt Maximum Likelihood direkt die CRPS minimieren.

<b>Eigene Einschätzung:</b> Die Beobachtung ist plausibel und gut motiviert (Abbildung 1 zeigt eine Spitze bei 0, Abbildung 2 die Abhängigkeit von der Residuallast). Aber: (1) Die Idee der Dirac-Masse stammt nach Aussage der Autoren selbst von Narajewski & Ziel (Intraday); neu ist die Übertragung auf Day-Ahead DE-LU und das GLM-Mapping. (2) Eine Behauptung, dass es keine Alternative gibt, wird nicht durch einen Vergleich belegt (siehe Punkt 7: keine Benchmarks). (3) Dass exakte Nullpreise im 15-Minuten-Markt häufig sind, ist eine empirische Frage, die das Paper nur per Histogramm zeigt, ohne Anteil anzugeben.

## 3. Methodik

- Zerlegung Pₜ = p̂ₜ + εₜ.
- Stufe 1: Informer, Eingabe multivariat (EE-Erzeugung, Gesamtlast, Residuallast RL = D − G\^RES, historische Preise), Ausgabe univariat. Encoder-Länge 288, Decoder-Starttoken 144, Vorhersagelänge 96 (ein Tag à 15 Minuten), Hidden-Dimension 512, 8 Attention-Heads, Early Stopping, Training mit MAE-Verlust.
- Stufe 2: εₜ \~ πₜ·δ₀ + (1−πₜ)·F\_ST. Lageparameter μ = 0 fest, Skalierung σ und Freiheitsgrade ν global lernbar. Links: logit(πₜ) = β₀ + β₁·G\^RES + β₂·D, λₜ = γ₀ + γ₁·RLₜ.
- Training der Stufe 2: CRPS wird über den Mittelwert des Pinball-Verlusts über 99 äquidistante Perzentile (τ = 0,01 ... 0,99) approximiert und direkt minimiert (statt ML wegen der Singularität der Dirac-Masse).
- Evaluation: Pinball-Verlust je Quantil, empirische Abdeckung, Kupiec-Test (unconditional coverage, χ²(1)).

## 4. Datenquellen und Informationsstand

- Daten von der SMARD-Plattform, 1.1.2023 bis 31.12.2024, DE-LU, nach Angabe der Autoren mit 15-Minuten-Auflösung für die Day-Ahead-Preise. 13.952 Testpunkte (eigene Rechnung: 145,33 Tage, also kein ganzzahliges Vielfaches von 96, Split nicht beschrieben).
- <b>Nicht angegeben:</b> Ob Last und EE-Erzeugung als Prognosen (zum Cut-off verfügbar) oder als realisierte Werte eingehen. Wenn realisierte Werte verwendet werden, liegt Datenleck vor, und die Ergebnisse wären nicht operativ nutzbar. Ebenfalls nicht angegeben: Train-/Validierungs-/Testaufteilung, Rolling vs. fest, Hyperparameter der Stufe 2 (Optimierer, Epochen).
- Keine Betrachtung von Informationsständen oder Cut-offs.

## 5. Kernergebnisse (Tabellen I und II am PDF abgelesen)

Parameter (Tabelle I): β₀ = 1,19·10⁻³, β₁ = 1,7605, β₂ = −0,6635, γ₀ = 1,1·10⁻³, γ₁ = 0,1475, σ = 16,12, ν = 9,34. Interpretation der Autoren: mehr EE erhöht, mehr Last senkt die Nullpreis-Wahrscheinlichkeit; ν deutlich unter 30 heißt schwere Ränder. Skalierung der Eingaben ("normalisierte Features") bedeutet, dass die Koeffizienten nur im normalisierten Raum lesbar sind.

| τ | Pinball | Abdeckung | Kupiec LR (Paper) | Entscheidung (Paper) | Kupiec LR (eigene Rechnung, n = 13.952) |
| --- | --- | --- | --- | --- | --- |
| 0,01 | 1,9359 | 0,0072 | 3,54 | Pass | 12,2 |
| 0,05 | 6,0365 | 0,0628 | 12,92 | Reject | 44,7 |
| 0,1 | 8,8524 | 0,1021 | 3,11 | Pass | 0,7 |
| 0,5 | 20,169 | 0,5271 | 11,8 | Reject | 41,0 |
| 0,9 | 16,5130 | 0,8974 | 1,05 | Pass | 1,0 |
| 0,95 | 12,8755 | 0,9482 | 3,93 | Pass | 0,9 |
| 0,99 | 5,9524 | 0,9786 | 39,55 | Reject | 138,0 |

Gesamt-CRPS laut Paper: 34,3107. Die Autoren führen die Ablehnungen bei 0,05, 0,5 und 0,99 auf "Over-Rejection" des Kupiec-Tests bei großen Stichproben zurück.

## 6. Was man lernen kann

- Methodisch interessant: Dirac-Masse bei 0 als Mischkomponente, direkte CRPS-Minimierung über Pinball auf 99 Perzentilen, interpretierbares GLM-Mapping der Verteilungsparameter auf Fundamentaldaten.
- Abbildung 3 zeigt, dass der Informer-Punktforecast Spitzen und negative Preise glättet; das stützt die Idee, Unsicherheit in einer zweiten Stufe zu modellieren.
- Die Stufe-2-Parameterzahl ist winzig (7 Koeffizienten plus σ, ν), also leicht reproduzierbar, falls die Daten bekannt sind.

## 7. Kritische Punkte und Limitationen

- <b>Keine Benchmarks.</b> Weder LEAR, QRA noch ein Naive-/Expert-Modell oder ein anderes verteilungsbasiertes Netz; ohne Vergleich sind die Pinball-Werte nicht einzuordnen. Es gibt auch keinen Test (Diebold-Mariano / Giacomini-White).
- <b>Möglicher Datenleck</b> durch unklare Natur von Last und EE (Prognose vs. realisiert), siehe Punkt 4.
- <b>Widerspruch zum Marktdesign:</b> Die Autoren sprechen von 15-Minuten-Day-Ahead-Preisen für 2023 und 2024. Nach unseren Quellen (Eiser et al.) gilt das 15-Minuten-Produkt im Day-Ahead erst seit 1.10.2025. Entweder wurden die Preise aus einer anderen Quelle (z. B. Intraday- oder aufgelöste Stundenpreise) genommen oder die Angabe ist falsch. Ungeprüft, am Original/SMARD zu klären.
- <b>Kupiec-Zahlen nicht reproduzierbar</b> (eigene Rechnung mit der Standardformel aus dem Paper und n = 13.952): nur τ = 0,9 stimmt. Bei τ = 0,01 würde der Test ablehnen (12,2 statt 3,54), bei 0,1 und 0,95 sind die Paperwerte deutlich zu groß, bei 0,99 zu klein. Mögliche Erklärung (Vermutung): anderes n oder Autokorrelation korrigiert; im Text nicht angegeben.
- <b>CRPS nicht konsistent mit den Pinball-Werten:</b> Der Mittelwert der sieben aufgeführten Pinball-Werte ist ≈ 10,3 (eigene Rechnung). Das berichtete CRPS von 34,31 passt nur, wenn andere Perzentile deutlich schlechter sind oder eine andere Definition (z. B. Faktor 2, Summe statt Mittel) gilt. Der Median-Pinball 20,169 entspräche bei einfacher Mittelung einem Median-MAE von ca. 40 EUR/MWh (eigene Rechnung, Pinball bei τ = 0,5 ist MAE/2), was für DE-LU sehr hoch wäre, aber bei 15-Minuten-Preisen nicht ausgeschlossen. Klärungsbedarf.
- Die Over-Rejection-Erklärung ist zu pauschal: bei x ≈ 0,5271 Abdeckung statt 0,5 deutet das auf systematischen Bias des Medians, nicht auf Testartefakt.
- Der Text schreibt Marcjasz et al. (\[35\]) das Training mit CRPS zu; dort wird der negative Log-Likelihood verwendet (am eigenen Nr. 6-Volltext geprüft). Das Zitat stützt die Methode also nicht so, wie behauptet.
- Abdeckung bei τ = 0,99 ist 0,9786, d. h. die obere Grenze wird in 2,14 % der Fälle überschritten statt 1 %; rechter Rand zu dünn.
- Tabelle I: Die Angaben β₀ = 1,19·10⁻³ und γ₀ = 1,1·10⁻³ sind sehr nahe bei 0; entweder fast unbedeutende Achsenabschnitte oder Skalierungseffekt, nicht diskutiert.
- Konferenzpaper, kurz, kein Code, keine Reproduzierbarkeitsangaben.

## 8. Offene Lücken

- Kein Vergleich zu LEAR/QRA/DDNN (Nr. 6) und zu Foundation Models (Nr. 9).
- Kein Rolling-Retraining, keine Analyse über Jahreszeiten, keine Berücksichtigung mehrerer Informationsstände.
- Ob die Nullmasse auch im echten Day-Ahead-15-Minuten-Produkt in dieser Häufigkeit auftritt, bleibt offen.

## 9. Bezug zum Seminar

- Bisher das einzige gelesene Paper, das explizit ein probabilistisches Modell mit 15-Minuten-Preisen für DE-LU vorstellt; berührt also die Behauptung (b) der Eiser-Pipeline ("kein probabilistisches Modell für den 15-Minuten-Markt"). Wegen der genannten Datenwidersprüche und fehlender Benchmarks ist es aber keine belastbare Gegenevidenz; mit Nr. 9 abgleichen.
- Untersucht keine Cut-offs oder Informationsstände, schließt die Cut-off-Lücke also nicht.
- Idee für die Challenge: Der Dirac-Mischungsansatz ist nur für negative/Null-Preise relevant; für die Punktforecast-Pflicht der Energy-Arena (Metrik noch in den FAQ zu prüfen) liefert er höchstens den Mittelwert/Median der Mischverteilung.
