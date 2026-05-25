
# Urban Tree Priority Mapping – ERA5-Land + OpenStreetMap

![Final Priority Map](docs/images/01_final_prioritaetenkarte.jpg)

## Urban tree planting prioritization using ERA5-Land and OpenStreetMap

This project creates a first-pass tree planting priority map for places in Germany using freely available data.

Potential planting locations are derived from OpenStreetMap and combined with historical ERA5-Land temperature data via Open-Meteo.

The result is a map highlighting potentially suitable and heat-relevant locations for tree planting, including GeoJSON, maps and CSV export with geographic coordinates for field inspection.

## Motivation

This project emerged from the idea of making basic urban greening analysis more accessible for citizens and smaller municipalities.

The goal is a low-threshold workflow: enter a place name, run the analysis and receive an initial orientation of where tree planting could potentially contribute to heat mitigation.

## Methodology

OpenStreetMap data  
↓  
Exclusion areas + raster analysis  
↓  
Suitable planting cells  
↓  
ERA5-Land temperature data (Open-Meteo)  
↓  
Spatial Urban Heat Island correction  
↓  
Overlay + prioritization  
↓  
GeoJSON / CSV / maps

## What this project is

This project is a **low-threshold screening tool**.

It provides an initial orientation and does not require GIS expertise.

The workflow combines:

- OpenStreetMap land and infrastructure data
- historical ERA5-Land temperature data via Open-Meteo
- suitability filtering
- spatial heat overlay
- self-calibrating percentile prioritization
- export of coordinates for field visits and practical use

## What this project is not

This project is **not a substitute for professional urban climate analysis or planning**.

Results depend on freely available source data and therefore inherit the limitations of OpenStreetMap completeness and accuracy.

Large cities should usually be analysed district by district.

## Relation to scientific urban-climate models

This project is **not a scientifically validated urban climate model**.

If detailed modelling of heat, wind, shading or thermal comfort is required, users should consider **UMEP (Urban Multi-scale Environmental Predictor)**, an open-source QGIS plugin developed by research groups at the Universities of Gothenburg, Helsinki and Reading.

UMEP is significantly more comprehensive but requires GIS knowledge and additional setup.

## Project evolution

The project evolved substantially during development.

Originally it explored machine-learning approaches and synthetic temperature estimation.

During development the methodology was critically reassessed:

- removal of unnecessary ML components
- replacement of synthetic temperature estimation
- switch to historical ERA5-Land temperature data
- introduction of self-calibrating percentile thresholds
- focus on transparent and reproducible decision logic

The current temperature workflow uses Open-Meteo ERA5-Land data and local OSM-based Urban Heat Island correction.

## Project structure

### main.py
Creates the suitability analysis based on OpenStreetMap data  
(raster, exclusion areas and potential planting locations).

The analysis area is defined in `config.py`:

```python
PLACE = "73770 Denkendorf, Deutschland"
```

For larger cities district-level analysis is recommended:

```python
PLACE = "Stuttgart-West, Stuttgart, Deutschland"
```

### modules/sentinel_temperature.py
Historically grown module name.

Despite the name, the module no longer uses Sentinel data but historical ERA5-Land temperatures via Open-Meteo with spatial UHI correction.

### main_overlay.py
Overlays suitability and temperature data and generates prioritized tree planting recommendations, maps and CSV export with coordinates.

## Running the project

```bash
python main.py
python modules/sentinel_temperature.py
python main_overlay.py
```

Missing OSM and temperature data are automatically downloaded and cached.

## Related projects

Urban greening predecessor project:  
https://github.com/nath-ga/stadtbegruenung-denkendorf

Rainwater harvesting potential project:  
https://github.com/nath-ga/regenwasser-sammelpotenzial

---

# Baumpflanzungs-Priorisierung mit ERA5-Land und OpenStreetMap

## Stadtgrün – ein niedrigschwelliges Werkzeug für erste Hitzeschutz-Analysen

Dieses Projekt erstellt aus frei verfügbaren Daten eine erste Karte möglicher Baumpflanzungs-Standorte.

Geeignete Flächen werden aus OpenStreetMap-Daten abgeleitet und mit historischen ERA5-Land-Temperaturen über Open-Meteo kombiniert.

Das Ergebnis sind priorisierte Baumstandorte inklusive Karten, GeoJSON und CSV-Export mit geographischen Koordinaten für Begehungen.

## Motivation

Das Projekt entstand aus der Idee, Stadtgrün-Analysen für Bürgerinnen, Bürger und kleinere Gemeinden zugänglicher zu machen.

Die Eingabe erfolgt über einen Ortsnamen – GIS-Kenntnisse sind nicht erforderlich.

## Methodik

OpenStreetMap-Daten  
↓  
Ausschlussflächen + Rasteranalyse  
↓  
Geeignete Pflanzflächen  
↓  
ERA5-Land Temperaturdaten (Open-Meteo)  
↓  
räumliche Urban-Heat-Island-Korrektur  
↓  
Overlay + Priorisierung  
↓  
GeoJSON / CSV / Karten

## Was dieses Projekt ist

Dieses Projekt ist ein **niedrigschwelliges Screening-Werkzeug**.

Es liefert eine erste Orientierung und kombiniert:

- OpenStreetMap-Daten
- historische ERA5-Land-Temperaturen
- Eignungsfilter
- Hitze-Overlay
- selbstkalibrierende Perzentil-Priorisierung
- CSV-Export für praktische Begehungen

## Was dieses Projekt nicht ist

Dieses Projekt ersetzt **keine fachliche Stadtklima- oder Planungsanalyse**.

Die Ergebnisse beruhen auf frei verfügbaren Daten und übernehmen daher auch die Grenzen und Unvollständigkeiten von OpenStreetMap.

Größere Städte sollten in Stadtbezirken analysiert werden.

## Bezug zu wissenschaftlichen Modellen

Dieses Projekt ist **kein wissenschaftlich validiertes Stadtklimamodell**.

Wer detaillierte Analysen von Hitze, Wind, Schatten oder thermischem Komfort benötigt, sollte sich **UMEP (Urban Multi-scale Environmental Predictor)** ansehen – ein Open-Source-QGIS-Plugin der Universitäten Göteborg, Helsinki und Reading.

UMEP ist deutlich leistungsfähiger, erfordert aber GIS-Kenntnisse und Einarbeitung.

## Projektentwicklung

Das Projekt hat sich während der Entwicklung deutlich verändert.

Ursprünglich standen experimentelle ML-Ansätze und synthetische Temperaturberechnungen im Vordergrund.

Die Methodik wurde später kritisch überarbeitet:

- Entfernung unnötiger ML-Komponenten
- Verzicht auf synthetische Temperaturmodelle
- Wechsel zu historischen ERA5-Land-Daten
- Einführung selbstkalibrierender Perzentil-Schwellen
- Fokus auf nachvollziehbare und reproduzierbare Entscheidungslogik

## Projektstruktur

### main.py
Erstellt die Eignungsanalyse auf Basis von OpenStreetMap-Daten.

Das Analysegebiet wird in `config.py` definiert.

### modules/sentinel_temperature.py
Historisch gewachsener Modulname.

Das Modul verwendet inzwischen keine Sentinel-Daten mehr, sondern historische ERA5-Land-Temperaturen über Open-Meteo.

### main_overlay.py
Überlagert Eignungs- und Temperaturdaten und erstellt priorisierte Baumplatz-Empfehlungen.

## Projekt ausführen

```bash
python main.py
python modules/sentinel_temperature.py
python main_overlay.py
```

Fehlende OSM- und Temperaturdaten werden automatisch erzeugt bzw. nachgeladen und lokal zwischengespeichert.

## Verwandte Projekte

Früheres Stadtgrün-Projekt:  
https://github.com/nath-ga/stadtbegruenung-denkendorf

Regenwasser-Sammelpotenzial:  
https://github.com/nath-ga/regenwasser-sammelpotenzial
