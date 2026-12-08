# Regionen: Land-Cluster und Offshore

> Snapshot of the Notion page https://app.notion.com/p/42879174e0aa8182ba61f4e8fcc7f001 (last edited 2026-11-30T22:43:42.157Z), exported 2026-12-08 so that sessions without Notion access can read it. Notion-flavoured Markdown (HTML tags such as <b>, <code>, <table> kept). Images uploaded to Notion are not included; their originals are under reports/.

Stand 30.11.2026. Räumliche Einteilung für die Wetter-Merkmale (Wind, Strahlung, Ensemble-Streuung). Gilt für ICON-D2 (D-1) und IFS (D-2/D-3) gleich. Umsetzung im Repo: <code>scripts/data/regions.py</code>.

## Überblick

| Gruppe | Regionen | Quelle | Wofür |
| --- | --- | --- | --- |
| Land | 5 Regionen (Eisers K-Means-Cluster <code>c5</code>); zusätzlich <code>c1</code> (Deutschland gesamt) und <code>c25</code> gespeichert | Repo <code>data/clustering/icon_d2_clustering_c{1,5,25}.parquet</code> | Wind, Strahlung; <code>c1</code> für Schnee, Temperatur, Böen und Ensemble-Streuung |
| Offshore | 4 Regionen: N1, N2, N3, O | eigene Festlegung 30.11.2026, aus Windpark-Standorten | Wind |
| Land, bevölkerungsgewichtet | dieselben Cluster <code>c1</code>, <code>c5</code>, <code>c25</code>, gewichtet nach Einwohnern | Zensus 2022, 1-km-Gitter (Destatis) | Temperatur |

Wind-Merkmale damit 9 statt 6 (5 Land + 4 Offshore).

## Offshore-Regionen (Entscheidung 30.11.)

| Region | Leistung (Stichtag 30.11.2026) | Parks | Lage |
| --- | --- | --- | --- |
| N1 Borkum/Norderney (küstennah) | ca. 4,5 GW | 13: alpha ventus, Riffgat, Borkum Riffgrund 1–3, Trianel Borkum I/II, Gode Wind 1–3, Nordsee One, Merkur, Nordseecluster A | 53,7–54,1° N, 6,2–7,1° O |
| N2 Helgoland/Amrum/Sylt | ca. 2,2 GW | 8: Amrumbank West, Butendiek, DanTysk, Meerwind Süd/Ost, Nordsee Ost, Nordergründe, Sandbank, Kaskasi | 54,4–55,2° N, 6,9–7,8° O (Nordergründe 53,8° N, 8,2° O) |
| N3 Nordsee fern | ca. 3,1 GW | 7: BARD Offshore I, Global Tech I, Veja Mate, Deutsche Bucht, Hohe See, Albatros, He Dreiht | 54,3–54,5° N, 5,8–6,4° O |
| O Ostsee | ca. 2,1 GW | 8: Baltic 1/2, Wikinger, Wikinger Süd, Arkona-Becken Südost, Arcadis Ost 1, Baltic Eagle, Windanker | 54,6–55,0° N, 12,6–14,1° O |

Begründung:

- Die drei Nordsee-Gruppen liegen 70–150 km auseinander. Fronten aus Westen erreichen N3 oft Stunden vor N1 und N2.
- Die geplanten großen Flächen N-9 bis N-13 (je 1–2 GW) liegen alle in N3.
- Die Ostsee ist mit ca. 2 GW klein. Eine zweite Region für Darß/Kriegers Flak (0,3 GW) bringt kaum etwas.
- Plausibilität: Die Summen passen zum offiziellen Stand (BWO/Deutsche WindGuard 06/2026: Nordsee 9,0 GW, Ostsee 1,8 GW).

## Mittelung

Offshore: leistungsgewichtetes Mittel an den Parkstandorten. Je Park die nächste Gitterzelle, Gewicht = Nennleistung in MW. Mehrere Parks in einer Zelle werden addiert (je Region 5–6 Zellen).

Land-Regionen auf dem IFS-Gitter: Gewicht einer 0,25°-Zelle = Anteil der 0,02°-Cluster-Punkte von Eisers <code>c1</code>/<code>c5</code>/<code>c25</code> in dieser Zelle. Randzellen zählen anteilig, Meereszellen gar nicht.

Temperatur (bevölkerungsgewichtet, Entscheidung 30.11.): Gewicht einer 0,25°-Zelle = Einwohner, die in dieser Zelle und im jeweiligen Cluster wohnen. Jede 1-km-Zelle des Zensus wird dem nächsten Cluster-Punkt zugeordnet. Prüfung: 82,7 Mio. Einwohner, alle zugeordnet. Bevölkerungsgewichtet ist es meist wärmer als im Flächenmittel (Beispiel 01.02.2026: −1,9 statt −3,4 °C), weil Städte tiefer liegen. Gilt für die Temperatur im Hauptlauf und im Ensemble.

Quelle Einwohner: Statistisches Bundesamt (Destatis), [Zensus 2022, Bevölkerungszahl in Gitterzellen](https://www.destatis.de/static/DE/zensus/gitterdaten/Zensus2022_Bevoelkerungszahl.zip), Stichtag 15.05.2022, Datenlizenz Deutschland – Namensnennung 2.0. Im Repo: <code>data/training/regions/zensus2022_population_1km.parquet</code>.

## Gewichte und Stichtag

- Parks „in Betrieb“ oder „in Teilbetrieb“ laut Wikipedia-Liste der deutschen Offshore-Windparks, abgerufen 30.11.2026, mit voller Nennleistung.
- Gewichte fest über alle Tage, in Training und live. Begründung: Das Modell prognostiziert live mit dem heutigen Parkbestand.
- Einschränkung: Der Leistungszuwachs im Trainingsfenster (u. a. Gode Wind 3, Borkum Riffgrund 3, He Dreiht, Nordseecluster A, Windanker) wird dadurch nicht abgebildet. Bei gleichem Wind erzeugen die Parks heute mehr Strom als im Oktober 2025. Gegenmaßnahmen: rollierende Neukalibrierung (geplant); mögliche Erweiterung mit eigenem Test: installierte Offshore-Leistung als Tagesmerkmal.

## Quellen

- [Wikipedia: Liste der deutschen Offshore-Windparks](https://de.wikipedia.org/wiki/Liste_der_deutschen_Offshore-Windparks) (Koordinaten, Leistung, Status)
- [BWO/Deutsche WindGuard: Status of Offshore Wind Energy Development in Germany, First Half 2026](https://www.windguard.com/publications-wind-energy-statistics.html?file=files%2Fcto_layout%2Fimg%2Funternehmen%2Fveroeffentlichungen%2F2026%2FStatus+of+Offshore+Wind+Energy+Development_First+Half+2026.pdf)
- [BSH: Flächenentwicklungsplan 2025](https://www.bsh.de/EN/TOPICS/Offshore/Sectoral_planning/Site_development_plan_2025/_Anlagen/Downloads_FEP2025/Site-development-plan-2025-EN.pdf?__blob=publicationFile&v=3) (geplante Flächen N-9 bis N-13)
