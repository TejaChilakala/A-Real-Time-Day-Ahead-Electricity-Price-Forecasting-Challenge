# Datenquellen: Inhalte, Python-Pakete, Taktung und Vorlauf

> Snapshot of the Notion page https://app.notion.com/p/42579174e0aa81f2a3e1e351abfabbf6 (last edited 2026-11-29T11:54:20.809Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags such as <b>, <code>, <table> kept). Images uploaded to Notion are not included; their originals are under reports/.

Stand 27.11.2026, ergänzt 29.11.2026 (Open-Meteo-Archiv, ECMWF-Google-Spiegel, ENTSO-E-Abruf). Überblick über alle Datenquellen, die für die Day-Ahead-Preisprognose DE-LU in Frage kommen: was sie liefern, mit welchem Python-Paket man sie abruft, wie oft sie aktualisiert werden und bei Prognosen, wie weit sie in die Zukunft reichen. Zeiten in MEZ (Winter), wenn nicht anders angegeben. Ergänzt das Projektdokument „Datenquellen\_Cutoffs“ im Claude-Projekt.

<callout icon="🔎" color="gray_bg">
Kennzeichnung: <b>\[geprüft\]</b> selbst beobachtet · <b>\[Quelle\]</b> aus Verordnung, Betreiber oder Paket-Doku · <b>\[abgeleitet\]</b> daraus gefolgert · <b>\[ungeprüft\]</b> Sekundärquelle, alt oder nicht im Detail geprüft
</callout>

<table-of-contents />

## Überblick

| Quelle | Was | Python-Paket | Key nötig | Taktung | Prognosehorizont | Historie | Priorität |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ENTSO-E Transparency | Preise, Last, Erzeugung, Ausfälle, EXAA | <code>entsoe-py</code> | ja (vorhanden) | je Datensatz, siehe unten | Last: Folgetag; Woche: 7 Tage | ja, mehrere Jahre | Kern |
| DWD Open Data (ICON) | Wetter-Rasterprognosen | keins offiziell; HTTP + <code>cfgrib</code>/<code>xarray</code> | nein | ICON-D2 alle 3 h, ICON-EU 8× täglich | +48 h / +120 h | nein (ca. 1 Tag auf dem Server) | Kern |
| DWD MOSMIX / DMO | Stations-Punktprognosen | <code>wetterdienst</code> | nein | L alle 6 h, S stündlich | 240 h | eingeschränkt | D-2/D-3 |
| Open-Meteo | archivierte Wetterläufe (ICON, IFS u. a.) | <code>openmeteo-requests</code> | nein | wie Ursprungsmodell | bis 16 Tage | ja, Single Runs: <code>ecmwf_ifs</code> ab 03/2024, die meisten anderen ab 03.04.2026 \[geprüft\] | Training |
| ECMWF Open Data | IFS und AIFS, global | <code>ecmwf-opendata</code> | nein | 4× täglich | 15 Tage | ECMWF-Server nur ca. 2–3 Tage; Google-Spiegel ja, mind. ab 28.09.2025 \[geprüft\] | D-2/D-3 |
| KIT-LSDF | ERA5, ICON-D2-Archiv, MOSMIX | KIT-Zugang | KIT-Account | – | – | ja, Umfang offen | Training |
| EXAA / APG | Preise 10:15-Auktion DE/AT | über ENTSO-E; APG ohne Paket | – | werktags | – | über ENTSO-E | hoch (12:00) |
| EPEX SPOT | CH- und GB-Auktion | keins (Webseite) | – | täglich | – | – | Ausblick |
| JAO | Core-Flow-Based-Kapazitäten | <code>jao-py</code> | nein | täglich | Folgetag | ab 09.06.2022 | Ausblick |
| [regelleistung.net](http://regelleistung.net) | FCR-/aFRR-Kapazitätspreise | keins bekannt (CSV-Download) | nein | täglich | Folgetag | ja | optional |
| EEX | CO2-Primärauktion (EUA) | keins (Report-Download) | nein | an Auktionstagen | – | ja | Niveau |
| SMARD (BNetzA) | DE-Marktdaten, Kontrolle | keins nötig (JSON) | nein | wie ENTSO-E | wie ENTSO-E | ja | Kontrolle |
| Energy-Charts (Fraunhofer ISE) | Preise, Erzeugung, Erzeugungsprognose | keins nötig (REST) | nein | laufend | prüfen | ja | prüfen |
| Kalender | Feiertage DE und AT | <code>holidays</code> | nein | – | beliebig | – | Kern |

## Vorlauf der Wetterprognosen bis zum Liefertag D

Der Liefertag D läuft im Winter von 23:00 UTC an D-1 bis 23:00 UTC an D. Der Vorlauf gibt an, wie viele Stunden nach Laufstart der Liefertag beginnt und endet. Je kürzer, desto genauer im Mittel. \[abgeleitet\]

| Cut-off | Neuester sicherer Lauf | Vorlauf auf D (Beginn bis Ende) | Deckt D ganz ab? |
| --- | --- | --- | --- |
| D-3 12:00 | ICON-EU D-3 06 UTC | ca. 65 bis 89 h | ja |
| D-3 12:00 | ECMWF IFS D-3 00 UTC | ca. 71 bis 95 h | ja |
| D-2 12:00 | ICON-EU D-2 06 UTC | ca. 41 bis 65 h | ja |
| D-2 12:00 | ICON-D2 D-2 09 UTC | ab ca. 38 h | nein, nur bis ca. 09 UTC an D |
| D-1 07:00 / 08:00 | ICON-D2 D-1 03 UTC | ca. 20 bis 44 h | ja |
| D-1 09:00 bis 11:00 | ICON-D2 D-1 06 UTC | ca. 17 bis 41 h | ja |
| D-1 12:00 | ICON-D2 D-1 09 UTC | ca. 14 bis 38 h | ja (Fertigstellung knapp vor 12:00) |

Im Sommer (MESZ) verschieben sich die Fertigstellungszeiten um eine Stunde nach hinten: Der 06-UTC-Lauf liegt erst ab 10:00 vor, der 09-UTC-Lauf für 12:00 gar nicht.

---

## 1. ENTSO-E Transparency Platform

Zentrale europäische Plattform der Übertragungsnetzbetreiber. Rechtsgrundlage ist die Transparenzverordnung (EU) 543/2013, die auch die Veröffentlichungsfristen festlegt.

<b>Zugang:</b> REST-API mit kostenlosem Key (vorhanden, in <code>.env</code>). Paket <code>entsoe-py</code> mit <code>EntsoePandasClient</code> (liefert pandas-Series/DataFrames) und <code>EntsoeRawClient</code> (XML). Start und Ende müssen als zeitzonenbehaftete <code>pd.Timestamp</code> übergeben werden. Lokal ist Version 0.6.2 installiert, aktuell gibt es neuere 0.6.x-Versionen. Ein Update ist ein Kandidat für den <code>NoMatchingDataError</code> aus dem ersten Testlauf. \[Quelle: Paket-Doku\]

| Daten | Methode (<code>EntsoePandasClient</code>) | Taktung / Frist | Horizont | Bedeutung |
| --- | --- | --- | --- | --- |
| Day-Ahead-Preise DE-LU (15 min seit 01.10.2025) | <code>query_day_ahead_prices</code> | täglich, spätestens 1 h nach Auktionsschluss (ca. 13:00) | – (Ist-Werte) | Zielgröße und Preis-Lags |
| Day-Ahead-Lastprognose DE-LU und Nachbarzonen | <code>query_load_forecast</code> | täglich, Frist 2 h vor Gate Closure = 10:00 \[Quelle\]; Eiser: typisch ca. 10:30 | Folgetag, je Viertelstunde | Kerninput ab Cut-off 10:00/11:00 |
| Wochen-Lastprognose (Min/Max je Tag) | <code>query_load_forecast</code> mit anderem Prozesstyp \[Parameter prüfen\] | freitags bis 10:00 | 7 Tage (nächste Woche) | einzige Lastinfo für D-2/D-3 |
| Ist-Last | <code>query_load</code>, <code>query_load_and_forecast</code> | spätestens 1 h nach der Viertelstunde | – | Training, Evaluation |
| Wind-/PV-Prognose der ÜNB | <code>query_wind_and_solar_forecast</code> | täglich bis 18:00 \[Quelle: SMARD\] | Folgetag | für alle Cut-offs zu spät, ausgeschlossen |
| Aggregierte Erzeugungsprognose | <code>query_generation_forecast</code> | bis 18:00 | Folgetag | zu spät |
| Ist-Erzeugung je Technologie | <code>query_generation</code> | spätestens 1 h danach | – | Analyse |
| Kraftwerksausfälle | <code>query_unavailability_of_generation_units</code> | Echtzeit, spätestens 1 h nach Entscheidung oder Änderung | geplante Ausfälle Tage bis Monate voraus | Ausblick (z. B. FR-Kernkraft) |
| Speicherfüllstände Wasserkraft | <code>query_aggregate_water_reservoirs_and_hydro_storage</code> | wöchentlich | – | gering |
| Grenzflüsse | <code>query_crossborder_flows</code> | stündlich | – | Analyse |
| EXAA-Preise DE | laut Eiser über ENTSO-E, ca. 11:15 | werktags | Folgetag (freitags Sa–Mo) | Kerninput Cut-off 12:00 |

EXAA-Abruf geklärt (29.11., im Eiser-Code geprüft): gleicher Endpunkt wie der Day-Ahead-Preis (Dokumenttyp A44, Gebiet DE-LU), aber mit <code>classificationSequence_AttributeInstanceComponent.position=2</code>; SDAC ist Sequenz 1. \[geprüft im Code\]

<b>Eigener Abruf für die Trainingsdaten (29.11.):</b> Skript <code>scripts/data/fetch_entsoe_prices.py</code> im Repo (Branch <code>claude/great-ritchie-kr5u9w</code>) ruft die REST-API direkt ohne entsoe-py ab. Damit entfallen beide Probleme von entsoe-py 0.6.2: der Filter auf 60-min-Preise (Ursache des <code>NoMatchingDataError</code>) und die Vermischung von SDAC und EXAA. SDAC und EXAA werden getrennt abgefragt, die Roh-XML je Liefermonat gesichert, die native Auflösung bleibt erhalten (60 min bis 30.09.2025, 15 min ab 01.10.2025). Offline getestet, Lauf mit echtem Key steht noch aus.

## 2. DWD Open Data: ICON-Modelle (Rasterprognosen)

Physikalische Wettermodelle des Deutschen Wetterdienstes, frei auf [opendata.dwd.de](http://opendata.dwd.de). ICON-D2 bekommt seine Randwerte von ICON-EU, ICON-EU vom globalen ICON.

<b>Zugang:</b> Kein offizielles Python-Paket für die Rasterdaten. Abruf per HTTP (z. B. <code>requests</code>) als <code>.grib2.bz2</code>, eine Datei je Variable und Prognoseschritt, auf regulärem Gitter oder dem nativen Ikosaedergitter. Einlesen mit <code>cfgrib</code>/<code>xarray</code> oder <code>eccodes</code>. Eisers Repo hat einen eigenen Downloader. Die Dateien bleiben nur etwa einen Tag auf dem Server. Für das Training braucht es deshalb ein Archiv (LSDF, eigenes Archiv oder Open-Meteo).

| Modell | Gebiet / Gitter | Läufe | Horizont | Fertig nach Laufstart | Bedeutung |
| --- | --- | --- | --- | --- | --- |
| ICON-D2 | Deutschland plus Nachbarn, 2,2 km | alle 3 h (00, 03, …, 21 UTC) | +48 h, alle Läufe \[geprüft\] | ca. 1 h 20 min \[geprüft 27.11. für 03, 06, 09 UTC\] | Hauptquelle D-1 |
| ICON-EU | Europa, ca. 7 km | 00/06/12/18 UTC und 03/09/15/21 UTC | +120 h bzw. +30 h | 06-UTC-Lauf nach ca. 3 h 25 min \[geprüft\] | D-2/D-3, Nachbarländer |
| ICON (global) | weltweit, ca. 13 km | 00/06/12/18 UTC | +180 h (00/12 UTC), +120 h (06/18 UTC) | ungeprüft | Reserve |

Geprüfte Fertigstellung am 27.11.2026 (letzter Schritt, reguläres Gitter): ICON-D2 03 UTC um 04:21 UTC (05:21 MEZ), 06 UTC um 07:20 UTC (08:20 MEZ), 09 UTC um 10:21 UTC (11:21 MEZ); ICON-EU 06 UTC (+120 h) um 09:25 UTC (10:25 MEZ). Nur ein Tag und je eine Variable (z. B. <code>t_2m</code>, <code>aswdir_s</code>, <code>u_10m</code>), Schwankungen möglich.

Relevante Variablen für Preise: Wind (u/v-Komponenten), Globalstrahlung direkt und diffus (PV), Temperatur (Last, Heizen), Bewölkung.

## 3. DWD MOSMIX und DMO (Stations-Punktprognosen)

MOSMIX ist kein eigenes Wettermodell, sondern eine statistische Nachbearbeitung („Model Output Statistics“) von ICON und ECMWF IFS. Für jede Station wird korrigiert, wo die Modelle dort in der Vergangenheit systematisch danebenlagen. DMO sind die unkorrigierten Modellwerte an denselben Stationen.

<b>Zugang:</b> Paket <code>wetterdienst</code> (DWD-Provider: Beobachtungen, MOSMIX, DMO). Ausgabe als Polars-DataFrame, mit <code>.to_pandas()</code> umwandelbar.

| Produkt | Inhalt | Taktung | Horizont | Bemerkung |
| --- | --- | --- | --- | --- |
| MOSMIX-L | ca. 115 Parameter, über 5000 Stationen | alle 6 h (Ausgaben 03, 09, 15, 21 Uhr) | 240 h | Alternative für D-2/D-3 |
| MOSMIX-S | 40 Parameter | stündlich | 240 h | würde den Nulltest 07 vs. 08 Uhr zerstören, nicht nutzen |
| DMO ICON / ICON-EU | 23 bzw. 19 Parameter an Stationen | je Modelllauf | stündlich bis 78 h, ICON 3-stündlich bis 168 h | Rohwerte ohne Korrektur |

Haken: Werte gelten für Punkte, nicht Flächen (für ganz Deutschland über viele Stationen mitteln). Die Korrektur ist auf Größen wie Wind in 10 m Höhe ausgelegt, nicht auf Nabenhöhe. Der Projektstand nennt für MOSMIX +480 h, der DWD 240 h: mit dem Betreuer klären.

## 4. Open-Meteo (archivierte Prognoseläufe)

Open-Source-Wetter-API, die die Open-Data-Modelle der Wetterdienste (DWD, ECMWF u. a.) aufbereitet. Für uns vor allem wegen der Archive mit echten Prognoseläufen interessant, also ohne Blick in die Zukunft.

<b>Zugang:</b> Paket <code>openmeteo-requests</code> (empfohlen mit <code>requests-cache</code> und <code>retry-requests</code>). Kein Key. Nicht-kommerzielle Nutzung frei unter CC BY 4.0, Grenzen: unter 10.000 Aufrufe pro Tag, 5.000 pro Stunde, 600 pro Minute \[Quelle\]. Mehrere Koordinaten pro Aufruf möglich. Liefert Punktwerte, keine Rasterflächen.

| API | Inhalt | Historie | Nutzen |
| --- | --- | --- | --- |
| Forecast API | aktuelle Prognose, bis 16 Tage | – | Betrieb |
| Historical Forecast API | alle Läufe zu einer Zeitreihe zusammengesetzt | ab 2022 | ungeeignet für genaue Cut-off-Zuordnung |
| Previous Runs API | Werte mit festem Vorlauf von 1 bis 7 Tagen | ab Januar 2024 | D-2/D-3 grob |
| Single Runs API | einzelne Läufe nach exaktem Startzeitpunkt | <code>ecmwf_ifs</code> (HRES, ca. 9 km) mind. ab 20.03.2024; <code>ecmwf_ifs025</code> (0,25°), <code>icon_d2</code>, <code>icon_eu</code> erst ab 02./03.04.2026 \[geprüft 28.11.\] | ICON-D2 Wind 120 m für D-1 (Fenster ab 19.06. abgedeckt, auch Lauf 03 UTC); für IFS ab 10/2025 nur <code>ecmwf_ifs</code> möglich |

Testabruf 28.11. \[geprüft\]: <code>ecmwf_ifs</code>, Lauf 15.10.2025 00 UTC, liefert 120 h mit <code>wind_speed_100m</code>, <code>wind_speed_10m</code>, <code>wind_gusts_10m</code>, <code>shortwave_radiation</code>, <code>direct_radiation</code>, <code>diffuse_radiation</code>, <code>snow_depth</code>, <code>temperature_2m</code>. Die Angabe „IFS ab 14.03.2024“ gilt also für HRES 9 km, nicht für 0,25°. Die Sperre für 0,25° vor April 2026 ist der Grund, warum Open-Meteo nur noch Reserve für IFS ist (Entscheidung 29.11.: Google-Spiegel, Abschnitt 5).

Wichtig: Training und Betrieb müssen aus derselben Quelle kommen. Werden Trainingsdaten von Open-Meteo genommen, muss auch die Live-Prognose Open-Meteo-Punktwerte nutzen, nicht DWD-Raster.

## 5. ECMWF Open Data (IFS und AIFS)

Das Europäische Zentrum für mittelfristige Wettervorhersage stellt einen Teil seiner Prognosen frei zur Verfügung (CC BY 4.0).

<b>Zugang:</b> Paket <code>ecmwf-opendata</code> (<code>Client.retrieve</code>, Parameter u. a. <code>model</code> = <code>ifs</code>, <code>aifs-single</code> oder <code>aifs-ens</code>, <code>time</code>, <code>step</code>, <code>param</code>). Quellen wählbar (ECMWF, AWS, Azure, Google). GRIB2, 0,25°; IFS seit 20.10.2026 zusätzlich 0,1° (ca. 2 h später). Auf dem ECMWF-Server liegen nur die letzten 12 Läufe (ca. 2–3 Tage). Der Google-Spiegel (<code>storage.googleapis.com/ecmwf-open-data/</code>, im Paket <code>source="google"</code>) hält dagegen ältere Läufe vor und ist seit 29.11. die Quelle für IFS bei D-2/D-3.

<b>Kurztest Google-Spiegel 29.11.</b> \[geprüft, nur Index-Dateien, keine GRIB-Inhalte\]: Läufe 20250928/00z und 20260619/00z, 0p25, Schritte 48/72/96 h, alle HTTP 200.

| Parameter | 28.09.2025 | 19.06.2026 | Bemerkung |
| --- | --- | --- | --- |
| <code>100u</code>, <code>100v</code> | ja | ja | Wind 100 m |
| <code>ssrd</code> | ja | ja | nur Globalstrahlung, keine Aufteilung direkt/diffus |
| <code>2t</code> | ja | ja |  |
| <code>sd</code> | nein | ja | Schneehöhe; Beginn im Angebot offen |
| <code>10fg</code> | 48/72 h | 48/72 h | bei 96 h nur <code>10fg3</code> (Maximum der letzten 3 h) |
| Ensemble <code>enfo</code> (72 h): <code>100u</code>, <code>100v</code>, <code>ssrd</code> | 50 Mitglieder + Kontrolllauf | 50 Mitglieder, Kontrolllauf nicht in der Datei | Archiv für IFS-ENS damit vorhanden |

| Modell | Art | Läufe | Horizont | Verfügbar | Bedeutung |
| --- | --- | --- | --- | --- | --- |
| IFS | physikalisch, ca. 9 km intern | 00/06/12/18 UTC | 15 Tage (360 h) | am Ende des Verbreitungsplans; 00 UTC ca. 07:34 UTC = 08:35 MEZ \[abgeleitet\] | D-2/D-3 |
| AIFS Single | KI-Modell | 00/06/12/18 UTC | 15 Tage, 6-stündlich | sobald erzeugt, gleicher Zeitplan | Vergleich |

## 6. KIT-LSDF

Laut Kick-off liegen dort ERA5 (Reanalyse, nur als Obergrenze im Backtest), ICON-D2 (+48 h) und MOSMIX. Offen: welche Läufe archiviert sind und ab wann (wichtigste Betreuerfrage, ohne sie wackelt Hypothese A). Zugang über KIT-Account und VM.

ERA5 gibt es auch direkt bei Copernicus über das Paket <code>cdsapi</code> (kostenloser Account). ERA5 ist eine nachträgliche Rekonstruktion des tatsächlichen Wetters, keine Prognose. Ein Modell mit ERA5 kennt also das echte Wetter und ist nur als Obergrenze sinnvoll.

## 7. EXAA (Energy Exchange Austria) und APG

Unabhängige Day-Ahead-Auktion um 10:15, Preise je Viertelstunde getrennt für DE und AT (außerdem NL, BE, FR). Laut Eiser die mit Abstand wertvollste Zusatzinformation vor 12:00.

| Kanal | Zeit | Zugang |
| --- | --- | --- |
| ENTSO-E | ca. 11:15 (Frist 1 h nach Auktion) | <code>entsoe-py</code>, siehe Abschnitt 1 |
| APG Markttransparenz | 11:00 \[Quelle\]; ob DE oder nur AT, ungeprüft | Webseite, kein Paket |
| Wiener Börse | Echtzeit | kostenpflichtig |

Taktung: nur an Werktagen, keine Auktion an österreichischen Feiertagen. Freitags werden Samstag, Sonntag und Montag gemeinsam versteigert.

## 8. EPEX SPOT: CH- und GB-Auktion

Nicht Teil der europäischen Marktkopplung, daher frühere Ergebnisse: GB Schluss 9:20 GMT, Ergebnis 9:30 GMT (10:30 MEZ); CH Schluss 11:00, Ergebnis 11:10. Kein Python-Paket. Die EPEX-Webseite erlaubt nur interne Nutzung, Daten-Abos sind kostenpflichtig. Ob CH-Preise rechtzeitig auf ENTSO-E erscheinen, ungeprüft. Für DE vermutlich größtenteils redundant mit EXAA: höchstens Ausblick.

## 9. JAO (Joint Allocation Office)

Veröffentlicht die Flow-Based-Kapazitäten der Core-Region, also wie viel Strom zwischen den Gebotszonen fließen kann.

<b>Zugang:</b> Paket <code>jao-py</code> (<code>JaoPublicationToolPandasClient</code> für Core Day-Ahead). Daten ab Geschäftstag 09.06.2022. Rate-Limit 100 Anfragen pro Minute \[Quelle\].

Taktung: täglich für den Folgetag, Bereitstellung an die Marktkopplung bis ca. 10:30 \[ungeprüft, EPEX-Dokument 2019\]. Nutzen unklar, Aufwand hoch: Ausblick.

## 10. [regelleistung.net](http://regelleistung.net) (Regelleistungsauktionen)

Gemeinsame Ausschreibungsplattform der deutschen Netzbetreiber. Kapazitätspreise für FCR und aFRR, im Kick-off unter „Balancing markets results“ genannt.

| Auktion | Schluss | Ergebnis | Taktung |
| --- | --- | --- | --- |
| FCR | 08:00 an D-1 | ca. 08:30 \[ungeprüft\] | täglich, 4-h-Produkte |
| aFRR-Kapazität | 09:00 an D-1 | spätestens 09:30 \[Quelle: BNetzA\] | täglich, 4-h-Produkte |

Zugang: Download im Datencenter der Webseite (CSV/Excel), kein bekanntes Paket. Zusammenhang mit dem Day-Ahead-Preis schwach und ungeprüft: optional, eher nein.

## 11. EEX: CO2-Preise (EUA) und Brennstoffe

EUA-Primärauktionen an Auktionstagen, Gebotsfenster 09:00–11:00 MEZ (EU-Auktionen mehrmals pro Woche, deutsche Auktion freitags). Auktionsreport kostenlos als Download, kein Paket. Treibt das Preisniveau, ändert sich zwischen den D-1-Cut-offs aber kaum, daher für Hypothese A unwichtig.

Gaspreis (TTF, THE): Im Winter oft preissetzend, aber keine freie zeitnahe Quelle gefunden (Eiser hat Brennstoffpreise deshalb weggelassen). Den Betreuer nach KIT-Zugang (z. B. Refinitiv) fragen.

## 12. SMARD (Bundesnetzagentur)

Deutsche Marktdaten (Preise, Erzeugung, Verbrauch, Prognosen), frei als JSON abrufbar, ohne Key. Inhalte weitgehend aus ENTSO-E, gleiche Zeitpunkte (Wind/PV-Prognosen ebenfalls erst bis 18:00). Nutzen: Gegenkontrolle der ENTSO-E-Daten. \[Schnittstelle nicht im Detail geprüft\]

## 13. Energy-Charts (Fraunhofer ISE)

REST-API ohne Key (<code>api.energy-charts.info</code>): Day-Ahead-Preise vieler Zonen, öffentliche Erzeugung, Grenzflüsse, installierte Leistung. Es gibt auch einen Endpunkt <code>public_power_forecast</code> für Erzeugungsprognosen.

<b>Zu prüfen:</b> Woher diese Prognose stammt und wann sie veröffentlicht wird. Läge eine Wind-/PV-Prognose vor 12:00 vor, wäre das die einzige direkte Erneuerbaren-Prognose vor Gate Closure. Für die Spotpreise lizenziert Energy-Charts selbst Daten der Börse.

<b>Im Einsatz als Rückfall für SDAC-Preise</b> (seit 01.12.2026, erweitert 19.12.2026): fehlt ein Liefertag bei ENTSO-E, ergänzt <code>scripts/data/fetch_entsoe_prices.py</code> ihn aus <code>/price?bzn=DE-LU</code> (bis einschließlich Lauftag, nur vollständige Tage, Spalte <code>source=energy-charts</code>). Fälle: 21.11. und 19.12.2026. Details: <code>umsetzung_d1.md</code> Abschnitt 7.9.

## 14. Kalender

Paket <code>holidays</code> für deutsche und österreichische Feiertage (DE für das Preisverhalten, AT für EXAA-Ausfälle), dazu Wochentag, Monat, Sommer-/Winterzeit. Immer verfügbar, für jeden Cut-off.

---

## Offene Punkte

- [ ] Verfügbarkeits-Logger 1–2 Wochen: tatsächliche Erscheinungszeiten von ENTSO-E-Last, EXAA, DWD-Läufen und JAO messen
- [x] <code>NoMatchingDataError</code>: umgangen durch eigenen REST-Abruf ohne entsoe-py (29.11.)
- [x] EXAA-Abruf in Eisers Code nachvollziehen (A44, Sequenz 2)
- [x] Open-Meteo Single Runs: ICON-D2-Läufe ab 03.04.2026 vorhanden (auch 03 UTC am 19.06.2026)
- [ ] Schneehöhe IFS für Variante (b) ab 01.10.2025: Open-Meteo <code>ecmwf_ifs</code> oder weglassen; Beginn von <code>sd</code> im Google-Spiegel prüfen
- [ ] Böen IFS bei D-3: Beginn von <code>10fg3</code> prüfen, einheitliche 3-h-Maxima?
- [ ] Betreuer: LSDF-Archive (Läufe, Zeitraum), MOSMIX 240 vs. 480 h, Zugang Gas-/CO2-Preise
- [ ] Energy-Charts <code>public_power_forecast</code>: Herkunft und Veröffentlichungszeit

## Quellen

- [VO (EU) 543/2013](https://www.legislation.gov.uk/eur/2013/543/body/data.html)
- [entsoe-py](https://github.com/EnergieID/entsoe-py)
- [DWD Open Data, ICON-D2](https://opendata.dwd.de/weather/nwp/icon-d2/grib/)
- [wetterdienst, DWD-Produkte](https://wetterdienst.readthedocs.io/en/latest/data/provider/dwd/index.html)
- [Open-Meteo Single Runs API](https://open-meteo.com/en/docs/single-runs-api) · [Nutzungsbedingungen](https://open-meteo.com/en/terms) · [openmeteo-requests](https://pypi.org/project/openmeteo-requests)
- [ecmwf-opendata](https://github.com/ecmwf/ecmwf-opendata) · [ECMWF Open Data](https://www.ecmwf.int/node/28188) · [Verbreitungsplan](https://confluence.ecmwf.int/display/DAC/Dissemination+schedule)
- [jao-py](https://github.com/fboerman/jao-py)
- [APG, EXAA-Veröffentlichung](https://markttransparenz.apg.at/en/markt/Markttransparenz/cross-border-exchange/EXAA%20Spotmarkt)
- [EPEX Day-Ahead-Zeiten](https://epexspot.com/fr/node/177)
- [BNetzA BK6-23-333 (aFRR)](https://bundesnetzagentur.de/DE/Beschlusskammern/1_GZ/BK6-GZ/2023/BK6-23-333/BK6-23-333_erlaeuterungsdokument_DE.pdf)
- [EEX EUA-Auktionen](https://www.eex.com/en/market-data/environmentals/eu-ets-auctions)
- [SMARD, Prognosen](https://smard.de/page/en/wiki-article/5884/206318)
- [Energy-Charts API](https://api.energy-charts.info/llms.txt)
