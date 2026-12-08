# Forecasting day ahead electricity spot prices: The impact of the EXAA to other European electricity markets (Ziel, Steinert, Husmann, 2015), Zusammenfassung

> Snapshot of the Notion page https://app.notion.com/p/41b79174e0aa817c9924e79087f4d4d4 (last edited 2026-11-27T22:40:50.804Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags kept).

<callout icon="ℹ️" color="gray_bg">
Ziel, Steinert, Husmann (Europa-Universität Viadrina). Gelesene Quelle: die <b>arXiv-Version v2 (1501.00818v2, 01.12.2015)</b>, nicht die Journalversion (Energy Economics 51, 430-444, wie in der Leseliste angegeben). Zusammenfassung auf Basis des Volltexts, Tabellen direkt gelesen. <b>Von Teja noch nicht am Original geprüft.</b> Eigene Nachrechnungen sind als solche gekennzeichnet.
</callout>

## 1. Worum geht es?

Die österreichische Börse EXAA veröffentlicht ihre Day-Ahead-Preise (Deutschland und Österreich) um etwa 10:20 MEZ, bevor die meisten anderen europäischen Börsen ihre Orderbücher schließen (EPEX 12:00). Forschungsfrage: <b>Lässt sich der frühe EXAA-Preis als externer Regressor nutzen, um den Day-Ahead-Preis anderer, später abrechnender Märkte zu prognostizieren?</b> Die Autoren betrachten die 10 Preisreihen der Märkte, die über einen Interconnector direkt mit Deutschland/Österreich verbunden sind und nach dem EXAA-Ergebnis noch Gebote annehmen: EPEX DE&AT, CH, FR, APX NL, Nord Pool DK-West, DK-East, SE4, POLPX PL, OTE CZ, HUPX HU. Der Schwerpunkt liegt auf Ein-Tages-Prognosen. Italien Nord und Slowenien sind ausgeschlossen, weil sie vor dem EXAA-Ergebnis schließen. Belgien, Spanien und Norwegen wurden nur exemplarisch getestet, ohne signifikanten Effekt (nicht im Detail dokumentiert).

## 2. Motivation und angegebene Forschungslücke (aus der Einleitung)

- <b>Ausgangspunkt:</b> Strom ist eine standardisierte, grenzüberschreitend gehandelte Ware, und die europäische Integration schreitet voran. Frühere Studien finden Integration der großen Märkte (Bunn & Gianfreda 2010; Bollino et al. 2013, die den deutschen Preis als Signal für andere Märkte sehen), für einzelne Märkte ist das aber umstritten (z. B. Skandinavien, Zachmann 2008; Huisman & Kiliç 2013).
- <b>Beobachtung:</b> Die Day-Ahead-Ergebnisse der Börsen werden für dieselbe Handelsperiode zu unterschiedlichen Zeiten bekannt. Die EXAA veröffentlicht vor den meisten verbundenen Börsen und deckt dieselbe Region ab wie die EPEX (DE&AT), ein Sonderfall.
- <b>Angegebene Lücke:</b> Literatur zur Nutzung der frühen EXAA-Veröffentlichung sei „very scarce“. Sie tauche nur in Studien zu Terminmarkt-Risikoprämien auf (Ronn & Wimschulte 2009; Erni 2012), und Viehmann (2011) behandle sie als Momentaufnahme des OTC-Handels. Eine direkte Verwendung des EXAA-Preises zur Modellierung der Preise anderer Märkte „has not been done so far“, nach Wissen der Autoren. Das Paper schließt diese Lücke, indem es den Preis als externen Regressor in einfachen Zeitreihenmodellen nutzt.
- <b>Implizite Kritik an bestehender Forschung:</b> Die Einleitung enthält keine ausdrückliche Kritik an Prognosemodellen. Der Fokus liegt auf der Informationsstruktur, die das Marktdesign erzeugt. Die Autoren wählen bewusst einfache, aber robuste Modelle.
- <b>Meine Einschätzung:</b> Ich habe die Lückenbehauptung nicht gegen die zitierten Arbeiten geprüft. Die bewusst einfachen Modelle sind die Hauptlimitation der Studie (siehe kritische Punkte 2 und 3).

## 3. Methodik

Sechs Modelle, alle <b>Punktprognosen, stündlich</b>:

| Modell | Nutzt EXAA | Idee |
| --- | --- | --- |
| naive | nein | Preis derselben Stunde 168 h früher |
| AR(p) | nein | univariates AR, Yule-Walker, p per AIC (p max 1400) |
| naive-EXAA | ja | Preis des Zielmarkts entspricht dem EXAA-Preis |
| 2d-AR(p) | ja | bivariates AR (EXAA und Ziel), bekannte EXAA-Stunden ersetzen Prognosen |
| 2d-AR(p) tilde | ja | bivariates AR auf verschobener EXAA-Reihe, EXAA-Information auch in der Schätzung genutzt |
| ∆-AR(p) | ja | AR auf der Differenz Ziel minus EXAA (ein spezielles Fehlerkorrekturmodell) |

- <b>Auswertung:</b> rollendes Fenster von 2 Jahren (730 Tage) in-sample, Ein-Tages-Prognose, täglich durch die verbleibenden 5 Jahre verschoben (grob Aug 2009 bis Aug 2014). Metriken MAE und RMSE mit Bootstrap-Standardabweichungen (B = 1000).
- <b>Signifikanz:</b> (a) 2-Sigma-Bereiche des besten Modells (einseitig 2,27 % unter Normalverteilung), (b) Diebold-Mariano-Test je Stunde (absoluter Verlust, p = 1), jedes EXAA-Modell nur gegen AR(p).
- <b>Zeitliche Struktur:</b> Punktschätzungen des MAE nach Monat, Wochentag und Jahr, ausdrücklich ohne Unsicherheitsmaße.

## 4. Datenquellen und Informationsstand

- <b>Daten:</b> stündliche Day-Ahead-Preise von den Webseiten der Börsen, 15.08.2007 bis 12.08.2014. HUPX erst ab 01.01.2012, Nord Pool SE4 erst ab 01.11.2011. Polnische Preise mit dem Tagesendkurs EUR/PLN aus PLN umgerechnet. Nur POLPX-Auktion I verwendet.
- <b>Fehlende Daten:</b> durch den Wert der Vorwoche ersetzt (z. B. EXAA 13.11.2012 nach einem Blackout).
- <b>Informationsstand:</b> genau einer. Der EXAA-Preis für den Folgetag gilt als um <b>10:25 MEZ</b> verfügbar (Tabelle 1: EXAA-Gebotsabgabe 10:12, Ergebnis 10:20). Die EXAA liefert auch Preise für alle Tage bis zum nächsten Werktag (z. B. Samstag bis Montag am Freitag).
- <b>Keine Fundamentaldaten:</b> keine Last, kein Wind, keine Solarenergie, keine Brennstoffpreise oder Wetterdaten, bewusst.

## 5. Kernergebnisse

MAE in EUR/MWh (Tabelle 3). „Best EXAA“ ist das beste der vier EXAA-basierten Modelle je Markt, im Nachhinein ausgewählt. Die Veränderung gegenüber AR(p) ist meine eigene Rechnung.

| Markt | AR(p) | Bestes EXAA-Modell | MAE | Veränderung ggü. AR(p) |
| --- | --- | --- | --- | --- |
| EPEX DE&AT | 5,980 | naive-EXAA | 3,835 | −35,9 % |
| EPEX CH | 5,232 | 2d-AR(p) tilde | 4,166 | −20,4 % |
| EPEX FR | 8,915 | ∆-AR(p) | 6,178 | −30,7 % |
| APX NL | 4,801 | 2d-AR(p) tilde | 3,935 | −18,0 % |
| NP DK-West | 6,281 | 2d-AR(p) tilde | 5,358 | −14,7 % |
| NP DK-East | 8,120 | 2d-AR(p) tilde | 7,158 | −11,8 % |
| NP SE4 | 5,226 | 2d-AR(p) tilde | 5,147 | −1,5 % (nicht signifikant) |
| POLPX PL | 2,459 | 2d-AR(p) | 2,223 | −9,6 % |
| OTE CZ | 5,338 | naive-EXAA | 2,707 | −49,3 % |
| HUPX HU | 8,030 | ∆-AR(p) | 6,579 | −18,1 % |

- <b>Deutschland/Österreich:</b> Das naive-EXAA-Modell (MAE 3,835, RMSE 7,299) ist beim MAE das beste oder statistisch gleichauf mit dem besten. Beim RMSE ist ∆-AR(p) knapp besser (7,090). Der EXAA-Preis ist praktisch ein fast vollständiger Schnappschuss des EPEX-Preises.
- <b>Tschechien:</b> gleiches Muster (naive-EXAA am besten).
- <b>Schweden SE4:</b> keine signifikante Verbesserung. Für POLPX und NL ist naive-EXAA deutlich schlechter als AR(p), der Gewinn zeigt sich also nur bei einem Modell, das beides kombiniert.
- <b>Stundenmuster:</b> Die Fehler sind zwischen etwa 20:00 und 06:00 am kleinsten, mittags größer. Der RMSE wird von Mittagsausreißern dominiert (bis zu 10-mal höher als in anderen Stunden).
- <b>Diebold-Mariano:</b> konsistent mit dem MAE-Ranking. Außer für Schweden gibt es in der Mehrzahl der Stunden mindestens ein EXAA-Modell, das signifikant besser ist als AR(p). Die Signifikanz in der ersten Stunde ist klein, weil AR(p) dort schon gut ist.
- <b>Zeitliche Struktur:</b> Die Fehler sind im Sommer niedriger als im Winter. Der EXAA-Effekt ist über die Wochentage relativ stabil. Über die Jahre wächst der Effekt für DE&AT und CZ und schrumpft für NL und DK-West (die Autoren spekulieren nur über Gründe).

## 6. Was man lernen kann

- <b>Der früheste veröffentlichte Preis derselben Region trägt den größten Teil der Information</b> für die spätere Auktion. Komplexe Zeitreihenstruktur bringt für DE&AT darüber hinaus wenig.
- <b>Welches Modell die Information nutzt, ist wichtig</b> in weniger stark gekoppelten Märkten (POLPX, NL, SE4), wo bloßes Kopieren scheitert.
- <b>MAE ist bei Preisen mit schweren Rändern verlässlicher als RMSE.</b> Absoluter Verlust ist im DM-Test sicherer als quadratischer.
- Methode für uns wiederverwendbar: stündliche DM-Tests, Aufteilung nach Monat/Wochentag/Jahr, um zu sehen, woher ein Effekt kommt.

## 7. Kritische Punkte

1. <b>Veraltetes Umfeld:</b> Die Daten enden 2014. Das liegt vor den 15-Minuten-Produkten, SDAC und der Zone DE-LU (DE&AT war damals eine Zone). Wie der Informationswert der EXAA heute aussieht, lässt sich aus diesem Paper allein nicht ableiten.
2. <b>Keine Fundamentaldaten:</b> Nur AR-Modelle ohne Last, Erneuerbare oder Wetter. Der Gewinn durch den EXAA-Preis wird daher gegen eine schwache Basis gemessen und ist wahrscheinlich überschätzt. Die Autoren räumen das ein. Ob der Gewinn gegen starke Fundamentalmodelle Bestand hat, zeigen erst spätere Arbeiten (Mascarenhas für BE/SE3, Eiser für DE-LU).
3. <b>Nur Punktprognosen</b>, keine Quantile oder Unsicherheitsbreite. Nichts dazu, wie die Unsicherheit schrumpft, sobald der EXAA-Preis bekannt ist.
4. <b>Nur ein Cut-off:</b> Das Paper vergleicht mit und ohne EXAA-Preis zu einem Zeitpunkt (10:25). Es untersucht keine mehreren Informationsstände davor oder danach.
5. <b>„Verbesserung für jeden Markt“ überzogen:</b> Das Fazit sagt, die EXAA-Information habe die Leistung in jedem untersuchten Markt erhöht. Für SE4 liegt der MAE-Unterschied (5,226 gegenüber 5,147) innerhalb der Bootstrap-Standardabweichung (etwa 0,10), und auch der DM-Test findet keine signifikante Überlegenheit. Abstract und Ergebnistext erkennen diese Ausnahme an, das Fazit nicht.
6. <b>Nachträgliche Auswahl des besten Modells:</b> Die Tabelle zeigt das beste von vier EXAA-Modellen gegen ein einzelnes AR(p). Das begünstigt die EXAA-Seite. Der DM-Test vergleicht jedes EXAA-Modell nur mit AR(p), nicht untereinander.
7. <b>Multiples Testen:</b> 10 Märkte × 24 Stunden × 4 Modelle an DM-Tests ohne Korrektur. Das 2-Sigma-Kriterium vergleicht ungepaarte Standardabweichungen, obwohl die Verlustreihen stark korreliert sind (konservativ, aber kein gepaarter Test).
8. <b>Die Deutung „Markt preist EXAA-Information effizient ein“ ist Spekulation:</b> Dass naive-EXAA in DE&AT schwer zu schlagen ist, passt auch zur Erklärung, dass beide Auktionen dieselben Fundamentaldaten räumen, der EXAA-Preis also einfach eine frühere Ziehung desselben Gleichgewichts ist. Das Paper trennt die beiden Erklärungen nicht.
9. <b>Zeitangaben weichen von anderen Quellen ab:</b> Das Paper nimmt das EXAA-Ergebnis um 10:20 bis 10:25 an, entnommen von der Börse selbst. Eiser et al. (Volltext gelesen) setzen den Auktionsschluss auf 10:15 und die öffentliche Verfügbarkeit der EXAA-Preise auf ENTSO-E auf „ca. 11:15“. Sie stützen sich auf die ENTSO-E-Transparenzverordnung, die eine Veröffentlichung bis eine Stunde nach Gate Closure erlaubt (von den Autoren durch direkte Nachfrage bestätigt). Meine Lesart: Die beiden Zahlen beschreiben verschiedene Kanäle (Börse gegenüber offenen ENTSO-E-Daten). Welcher Kanal und welche Zeit für die Cut-offs der Energy Arena realistisch ist, muss noch geprüft werden.
10. <b>Umgang mit Nicht-Handelstagen nicht modelliert:</b> Die EXAA handelt nur an Werktagen. Wie Wochenenden und österreichische Feiertage in die Reihe eingehen, ist über das Auffüllen von Lücken mit der Vorwoche hinaus nicht dokumentiert. Die Autoren führen es als künftige Arbeit auf.
11. <b>Tippfehler im Text:</b> Die Einleitung sagt, die EXAA veröffentliche Preise um „10:20 pm“ und die EPEX schließe um „12:00 pm“ (gemeint ist am, Tabelle 1 nennt 10:20 und 12:00 MEZ). Geringfügig, aber Zeiten gegen die Journalversion prüfen.

## 8. Offene Lücken (Ausblick der Autoren und eigene Einschätzung)

- <b>Nichtlineare Modelle und Fundamental-Regressoren</b> (Last, Einspeisung Erneuerbarer) zusammen mit dem EXAA-Preis.
- <b>Kaskadenmodell:</b> Verkettung der Information mehrerer früher Märkte. Das ist die Idee, die später Mascarenhas et al. aufgreifen.
- <b>Strukturbrüche</b>, um die sich über die Jahre verschiebende Beziehung zu erfassen.
- <b>Nicht-Handelstage</b> der EXAA.
- Gar nicht abgedeckt: <b>probabilistische Prognosen, 15-Minuten-Auflösung, mehrere Cut-offs, die Zone DE-LU, Marktdesign nach 2014.</b>

## 9. Bezug zum Seminar

- <b>Grundlage für den EXAA-Effekt:</b> Ziel et al. dokumentieren den Effekt des frühen Preises für EPEX DE&AT, den nächsten Vorläufer von DE-LU, und zeigen, dass die EXAA allein fast so gut ist wie jedes Modell mit ihr. Das passt zum EXAA-Only-Befund bei Eiser et al.
- <b>Cut-off-Lücke von diesem Paper nicht geschlossen:</b> Ein Cut-off, Punktprognosen, Stundendaten, 2007 bis 2014. Zusammen mit Mascarenhas (drei Informationsstände für BE/SE3, Punktprognosen) untersucht bisher kein vollständig gelesenes Paper DE-LU über mehrere Cut-offs mit Quantilbreiten. Uniejewski & Ziel (ein Cut-off) beruht noch auf einer ungeprüften Extraktion und muss im Volltext gelesen werden. Das bleibt eine Arbeitsannahme, keine bestätigte Lücke, weil die Suche nicht erschöpfend war.
- <b>Hinweis zur Vorarbeit:</b> Mascarenhas et al. behaupten, ihre Frage sei „not yet explored“. Ziel et al. (2015), von ihnen nur für LASSO zitiert, nutzten bereits die Preise eines früher schließenden Marktes (EXAA) zur Prognose späterer Märkte. Die Neuheit bei Mascarenhas liegt im aktuellen Umfeld, in Fundamentaldaten, DNN/LEAR, Interpretierbarkeit und Laufzeit, nicht in der Idee selbst.
- <b>Für unser Design:</b> einen naive-EXAA-Benchmark aufnehmen (wie bei Ziel et al.), MAE neben RMSE berichten, Tests auf Tagesebene durchführen und nach Monat und Wochentag prüfen, woher der Informationsgewinn kommt. EXAA-Veröffentlichungszeiten prüfen, bevor EXAA-Daten in einem Cut-off verwendet werden.
