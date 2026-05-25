# modules/osm_loader.py

import os
import sys
import osmnx as ox
import geopandas as gpd
import hashlib
import unicodedata
import json
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import AUSSCHLUSS_TAGS

def ort_hash(place):
    """
    Gibt einen eindeutigen Hash für den Ort zur Dateibenennung zurück.
    Entfernt Umlaute und kodiert den Ortsnamen.
    """
    place_ascii = unicodedata.normalize('NFKD', place).encode('ascii', 'ignore').decode('ascii')
    return hashlib.md5(place_ascii.encode("utf-8")).hexdigest()[:8]

def lade_oder_erstelle_bounds(place):
    """
    Lädt oder erstellt die Bounding Box für den Ort in WGS84 (für APIs)
    """
    hash_id = ort_hash(place)
    pfad_bounds = f"data/bounds_{hash_id}.json"
    
    if os.path.exists(pfad_bounds):
        print("Lade Bounding Box aus Cache ...")
        with open(pfad_bounds, 'r') as f:
            return json.load(f)
    else:
        print("Erstelle Bounding Box ...")
        # Grenze in WGS84 laden (nicht transformieren!)
        grenze_wgs84 = ox.geocode_to_gdf(place)  # Bleibt in EPSG:4326
        bounds = grenze_wgs84.total_bounds
        
        bounds_dict = {
            'west': float(bounds[0]),   # min longitude
            'south': float(bounds[1]),  # min latitude  
            'east': float(bounds[2]),   # max longitude
            'north': float(bounds[3]),  # max latitude
            'center_lat': float((bounds[1] + bounds[3]) / 2),
            'center_lon': float((bounds[0] + bounds[2]) / 2)
        }
        
        # Cache speichern
        with open(pfad_bounds, 'w') as f:
            json.dump(bounds_dict, f, indent=2)
        
        return bounds_dict

def lade_osm_daten(place):
    os.makedirs("data", exist_ok=True)
    hash_id = ort_hash(place)
    pfad_gebaeude = f"data/gebaeude_{hash_id}.geojson"
    pfad_grenze = f"data/grenze_{hash_id}.geojson"
    
    # Bounds gleich mit laden/erstellen
    bounds = lade_oder_erstelle_bounds(place)
    
    if os.path.exists(pfad_gebaeude) and os.path.exists(pfad_grenze):
        print("Lade Gebäude und Stadtgrenze aus Cache ...")
        gebaeude = gpd.read_file(pfad_gebaeude)
        grenze = gpd.read_file(pfad_grenze)
    else:
        print("Lade Gebäude und Stadtgrenze von OSM ...")
        gebaeude = ox.geometries_from_place(place, tags={"building": True}).to_crs(epsg=3857)
        grenze = ox.geocode_to_gdf(place).to_crs(epsg=3857)
        gebaeude.to_file(pfad_gebaeude, driver="GeoJSON")
        grenze.to_file(pfad_grenze, driver="GeoJSON")
    
    return gebaeude, grenze, bounds

def lade_ausschlussflachen(place):
    os.makedirs("data", exist_ok=True)
    hash_id = ort_hash(place)
    pfad_ausschluss = f"data/ausschluss_{hash_id}.geojson"

    if os.path.exists(pfad_ausschluss):
        print("Lade Ausschlussflächen aus Cache ...")
        ausschluss = gpd.read_file(pfad_ausschluss)
    else:
        print("Lade Ausschlussflächen von OSM ...")
        ausschluss = ox.geometries_from_place(place, tags=AUSSCHLUSS_TAGS).to_crs(epsg=3857)
        ausschluss.to_file(pfad_ausschluss, driver="GeoJSON")

    return ausschluss.geometry.union_all()


def lade_strassen(place):
    """
    Lädt Straßendaten für das gegebene Gebiet oder aus dem lokalen Cache.
    """
    os.makedirs("data", exist_ok=True)
    hash_id = ort_hash(place)
    pfad_strassen = f"data/strassen_{hash_id}.geojson"

    if os.path.exists(pfad_strassen):
        print("Lade Straßen aus Cache ...")
        strassen = gpd.read_file(pfad_strassen)
    else:
        print("Lade Straßen von OSM ...")
        strassen = ox.geometries_from_place(place, tags={"highway": True}).to_crs(epsg=3857)
        strassen.to_file(pfad_strassen, driver="GeoJSON")

    return strassen


def lade_landuse_flaechen(place, cache_file="data/landuse.geojson"):
    """
    Lädt landuse-Flächen (z.B. residential, industrial, forest, grass) aus OpenStreetMap.
    Nutzt lokalen Cache, wenn vorhanden.
    """
    if os.path.exists(cache_file):
        return gpd.read_file(cache_file)

    tags = {"landuse": True}
    gdf = ox.geometries_from_place(place, tags=tags).to_crs(epsg=3857)
    gdf.to_file(cache_file, driver="GeoJSON")
    return gdf
