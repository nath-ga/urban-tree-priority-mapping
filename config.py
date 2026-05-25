# config.py

import hashlib

# Zentrale Parameter für das Baumprojekt

# Ort für die Analyse (OpenStreetMap-kompatibel)
PLACE = "73770 Denkendorf, Deutschland"

# Rastergröße in Metern
RASTER_GROESSE = 20

# Speicherpfad für Ausgabedateien
OUTPUT_PFAD = "output/freie_zellen_karte.html"

# Welche OSM-Tags sollen ausgeschlossen werden?
AUSSCHLUSS_TAGS = {
    "landuse": ["cemetery", "farmland", "meadow", "commercial", "industrial", "forest"],
    "leisure": ["pitch", "playground", "track"],
    "amenity": ["parking", "school", "hospital"],
    "natural": ["water", "tree"],
    "highway": True,
    "railway": True,
    "power": ["line", "substation"],
    "barrier": ["fence", "wall"],
    "surface": ["concrete", "asphalt", "paved", "paving_stones"],
    "man_made": ["pipeline", "storage_tank"]
}

# Bewertungsparameter für geeignete Flächen
MINDEST_GROESSE_M2 = 6.0
MINDEST_ABSTAND_GEBÄUDE_M = 3.0
MINDEST_ABSTAND_STRASSE_M = 2.0

# ------------------------------------------------------------------
# Temperaturschwellen für Prioritätsklassifikation
# ------------------------------------------------------------------
#
# MODUS: USE_PERZENTILE = True  (empfohlen)
#   Schwellen werden aus der tatsächlichen Temperaturverteilung der
#   geeigneten Flächen berechnet. Selbstkalibrierend – funktioniert
#   für jede Stadt und jeden Datensatz ohne manuelle Anpassung.
#
#   HOCH    = heißeste 10 % der geeigneten Flächen  (P90)
#   MITTEL  = heißeste 10–30 % der geeigneten Flächen (P70–P90)
#   NIEDRIG = heißeste 30–50 % der geeigneten Flächen (P50–P70)
#   GERING  = untere 50 % (P0–P50)
#
# MODUS: USE_PERZENTILE = False
#   Klassifizierung nach absoluten Temperaturwerten.
#   Nur sinnvoll wenn Ergebnisse zwischen verschiedenen Läufen /
#   Orten direkt verglichen werden sollen.
#
USE_PERZENTILE = True

# Perzentil-Schwellen (aktiv wenn USE_PERZENTILE = True)
TEMPERATUR_PERZENTIL_HOCH    = 97   # obere 10 %  → hohe Priorität
TEMPERATUR_PERZENTIL_MITTEL  = 90   # obere 10-30 % → mittlere Priorität
TEMPERATUR_PERZENTIL_NIEDRIG = 80   # obere 30-50 % → niedrige Priorität

# Absolute Schwellen (aktiv wenn USE_PERZENTILE = False)
# Referenzwerte für ERA5-Land August, Süddeutschland
TEMPERATUR_SCHWELLENWERT_HOCH    = 32.0   # °C
TEMPERATUR_SCHWELLENWERT_MITTEL  = 30.5   # °C
TEMPERATUR_SCHWELLENWERT_NIEDRIG = 29.5   # °C

# Analysezeitraum für Temperaturdaten
TEMPERATUR_JAHR  = 2024
TEMPERATUR_MONAT = 8   # August = heißester Monat

# ------------------------------------------------------------------
# Ausgabepfade
# ------------------------------------------------------------------
OVERLAY_OUTPUT_GEOJSON = "output/baumplatz_prioritaeten.geojson"
OVERLAY_OUTPUT_HTML    = "output/baumplatz_prioritaeten_karte.html"
OVERLAY_OUTPUT_CSV     = "output/baumplatz_prioritaeten.csv"

# ------------------------------------------------------------------
# Eingabepfade (automatisch aus PLACE generiert)
# ------------------------------------------------------------------

def get_eignung_pfad():
    """Generiert Pfad zur Eignungs-GeoJSON basierend auf PLACE"""
    basisname = PLACE.lower().replace(" ", "_").replace(",", "").replace("-", "_")
    return f"output/eignung_{basisname}.geojson"

def get_temperatur_pfad():
    """
    Generiert Pfad zur Temperatur-GeoJSON.
    Hash dynamisch aus PLACE – passt sich automatisch an wenn PLACE geändert wird.
    """
    hash_id = hashlib.md5(PLACE.encode("utf-8")).hexdigest()[:8]
    return f"output/temperature_{TEMPERATUR_JAHR}_{TEMPERATUR_MONAT:02d}_{hash_id}.geojson"
