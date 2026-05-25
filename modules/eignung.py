# modules/eignung.py
import geopandas as gpd
import pandas as pd
import numpy as np
from shapely.geometry import Point
from config import MINDEST_GROESSE_M2, MINDEST_ABSTAND_GEBÄUDE_M, MINDEST_ABSTAND_STRASSE_M

# POI-Konfiguration für verfeinerte Bewertung
POI_PRIORITY_CONFIG = {
    # Hochfrequentierte Wartebereiche (höchste Priorität)
    'bus_stop': {
        'weight': 3.0,
        'min_distance_buildings': 5,  # Näher zu Gebäuden erlaubt
        'min_distance_roads': 3,      # Näher zu Straßen erlaubt
        'influence_radius': 25,       # Einflussbereich in Metern
        'description': 'Bushaltestelle - kritischer Hitzeschutz'
    },
    'bus_station': {
        'weight': 3.0,
        'min_distance_buildings': 8,
        'min_distance_roads': 5,
        'influence_radius': 40,
        'description': 'Busbahnhof - erweiterte Wartezeiten'
    },
    'railway_halt': {
        'weight': 2.8,
        'min_distance_buildings': 10,
        'min_distance_roads': 5,
        'influence_radius': 30,
        'description': 'Bahnhaltestelle'
    },
    
    # Vulnerable Bevölkerungsgruppen
    'school': {
        'weight': 2.5,
        'min_distance_buildings': 3,  # Sehr nah zu Schulgebäuden
        'min_distance_roads': 8,      # Sicherheitsabstand zu Straßen
        'influence_radius': 50,
        'description': 'Schule - Schutz für Kinder'
    },
    'kindergarten': {
        'weight': 2.7,
        'min_distance_buildings': 3,
        'min_distance_roads': 10,     # Höchster Sicherheitsabstand
        'influence_radius': 30,
        'description': 'Kindergarten - höchste Kinderschutz-Priorität'
    },
    'hospital': {
        'weight': 2.3,
        'min_distance_buildings': 8,
        'min_distance_roads': 5,
        'influence_radius': 40,
        'description': 'Krankenhaus - Patientenschutz'
    },
    'clinic': {
        'weight': 2.0,
        'min_distance_buildings': 8,
        'min_distance_roads': 5,
        'influence_radius': 25,
        'description': 'Arztpraxis'
    },
    'nursing_home': {
        'weight': 2.4,
        'min_distance_buildings': 5,
        'min_distance_roads': 8,
        'influence_radius': 35,
        'description': 'Seniorenheim - Hitzeschutz für Senioren'
    },
    
    # Längere Aufenthaltszeiten im Freien
    'playground': {
        'weight': 2.5,
        'min_distance_buildings': 5,
        'min_distance_roads': 12,     # Kindersicherheit
        'influence_radius': 35,
        'description': 'Spielplatz - Kinderschutz beim Spielen'
    },
    'recreation_ground': {
        'weight': 2.0,
        'min_distance_buildings': 10,
        'min_distance_roads': 5,
        'influence_radius': 50,
        'description': 'Sportplatz/Erholungsbereich'
    },
    'marketplace': {
        'weight': 2.2,
        'min_distance_buildings': 8,
        'min_distance_roads': 4,
        'influence_radius': 30,
        'description': 'Marktplatz - Besucherschutz'
    },
    'pharmacy': {
        'weight': 1.8,
        'min_distance_buildings': 8,
        'min_distance_roads': 5,
        'influence_radius': 20,
        'description': 'Apotheke - wartende Patienten'
    }
}

def lade_poi_daten(place, osm_loader_module=None):
    """
    Lädt POI-Daten aus OpenStreetMap für verfeinerte Bewertung
    
    Args:
        place (str): Ortsname oder Bounding Box
        osm_loader_module: Optional, für modulare Integration
    
    Returns:
        GeoDataFrame: POI-Daten mit Kategorien
    """
    import osmnx as ox
    
    try:
        # Definiere OSM-Abfragen für verschiedene POI-Typen
        amenity_queries = {
            'bus_stop': {'highway': 'bus_stop'},
            'bus_station': {'amenity': 'bus_station'},
            'railway_halt': {'railway': ['halt', 'station']},
            'school': {'amenity': 'school'},
            'kindergarten': {'amenity': 'kindergarten'},
            'hospital': {'amenity': 'hospital'},
            'clinic': {'amenity': 'clinic'},
            'nursing_home': {'amenity': 'nursing_home'},
            'playground': {'leisure': 'playground'},
            'recreation_ground': {'leisure': ['recreation_ground', 'sports_centre']},
            'marketplace': {'amenity': 'marketplace'},
            'pharmacy': {'amenity': 'pharmacy'}
        }
        
        all_pois = []
        
        for poi_type, query in amenity_queries.items():
            try:
                # Lade POIs für diesen Typ
                pois = ox.geometries_from_place(place, query)
                if len(pois) > 0:
                    # Konvertiere zu Punktgeometrien (Centroid für Polygone)
                    pois_points = pois.copy()
                    pois_points['geometry'] = pois_points.geometry.apply(
                        lambda geom: geom.centroid if geom.geom_type == 'Polygon' else geom
                    )
                    pois_points = pois_points[pois_points.geometry.geom_type == 'Point']
                    
                    if len(pois_points) > 0:
                        pois_points['poi_type'] = poi_type
                        pois_points['poi_config'] = pois_points['poi_type'].map(POI_PRIORITY_CONFIG)
                        all_pois.append(pois_points[['geometry', 'poi_type', 'poi_config']])
                        
                        print(f"✓ {len(pois_points)} {poi_type} gefunden")
                        
            except Exception as e:
                print(f"⚠️ Keine {poi_type} gefunden: {e}")
                continue
        
        if all_pois:
            poi_gdf = pd.concat(all_pois, ignore_index=True)
            print(f"📍 Gesamt: {len(poi_gdf)} POIs geladen")
            return poi_gdf
        else:
            print("⚠️ Keine POIs gefunden - verwende Standard-Bewertung")
            return gpd.GeoDataFrame()
            
    except Exception as e:
        print(f"❌ Fehler beim Laden der POI-Daten: {e}")
        return gpd.GeoDataFrame()

def berechne_poi_einfluss(zellen_gdf, poi_gdf):
    """
    Berechnet POI-Einfluss auf Rasterzellen für verfeinerte Prioritätsbewertung
    
    Args:
        zellen_gdf (GeoDataFrame): Rasterzellen
        poi_gdf (GeoDataFrame): POI-Daten mit Konfiguration
    
    Returns:
        GeoDataFrame: Zellen mit POI-Bewertung
    """
    if len(poi_gdf) == 0:
        # Keine POIs vorhanden - Standard-Gewichtung
        zellen_gdf['poi_weight'] = 1.0
        zellen_gdf['poi_type'] = 'standard'
        zellen_gdf['poi_description'] = 'Standard-Bewertung'
        return zellen_gdf
    
    zellen_with_poi = zellen_gdf.copy()
    zellen_with_poi['poi_weight'] = 1.0  # Standard-Gewichtung
    zellen_with_poi['poi_type'] = 'standard'
    zellen_with_poi['poi_description'] = 'Standard-Bewertung'
    zellen_with_poi['nearest_poi_distance'] = float('inf')
    
    # Für jede Zelle den nächstgelegenen POI finden
    for idx, zelle in zellen_with_poi.iterrows():
        zellen_centroid = zelle.geometry.centroid
        min_distance = float('inf')
        best_poi = None
        
        for poi_idx, poi in poi_gdf.iterrows():
            distance = zellen_centroid.distance(poi.geometry)
            poi_config = poi['poi_config']
            
            # Prüfe, ob Zelle im Einflussbereich liegt
            if distance <= poi_config['influence_radius'] and distance < min_distance:
                min_distance = distance
                best_poi = poi
        
        # Setze POI-Eigenschaften für die nächstgelegene relevante POI
        if best_poi is not None:
            zellen_with_poi.at[idx, 'poi_weight'] = best_poi['poi_config']['weight']
            zellen_with_poi.at[idx, 'poi_type'] = best_poi['poi_type']
            zellen_with_poi.at[idx, 'poi_description'] = best_poi['poi_config']['description']
            zellen_with_poi.at[idx, 'nearest_poi_distance'] = min_distance
    
    return zellen_with_poi

def bewertung_freier_zellen_mit_poi(freie_zellen, gebaeude_gdf, strassen_gdf, poi_gdf=None, place=None):
    """
    Erweiterte Bewertung freier Zellen mit POI-basierter Prioritätensetzung
    
    Args:
        freie_zellen (GeoDataFrame): potenzielle freie Flächen
        gebaeude_gdf (GeoDataFrame): Gebäude zur Abstandsmessung
        strassen_gdf (GeoDataFrame): Straßen zur Abstandsmessung
        poi_gdf (GeoDataFrame): Optional, POI-Daten (wird automatisch geladen falls None)
        place (str): Ortsname für POI-Laden (falls poi_gdf None)
    
    Returns:
        GeoDataFrame: geeignete Flächen mit POI-basierter Bewertung
    """
    print("🌳 Starte erweiterte Eignungsbewertung mit POI-Prioritäten...")
    
    # Lade POI-Daten falls nicht vorhanden
    if poi_gdf is None and place is not None:
        print("📍 Lade POI-Daten...")
        poi_gdf = lade_poi_daten(place)
    elif poi_gdf is None:
        poi_gdf = gpd.GeoDataFrame()
    
    # Basis-Bewertung: Fläche berechnen
    flaechen = freie_zellen.copy()
    flaechen["flaeche"] = flaechen.geometry.area
    flaechen = flaechen[flaechen["flaeche"] >= MINDEST_GROESSE_M2]
    
    print(f"✓ {len(flaechen)} Zellen nach Flächenfilter")
    
    # POI-Einfluss berechnen
    flaechen = berechne_poi_einfluss(flaechen, poi_gdf)
    print(f"✓ POI-Bewertung für {len(flaechen)} Zellen berechnet")
    
    # Erweiterte Abstandsbewertung basierend auf POI-Typ
    if len(gebaeude_gdf) > 0:
        gebaeude_union = gebaeude_gdf.geometry.unary_union
        flaechen["abstand_gebaeude"] = flaechen.geometry.apply(lambda x: x.distance(gebaeude_union))
        
        # Dynamische Abstandsprüfung je POI-Typ
        geeignete_indices = []
        for idx, row in flaechen.iterrows():
            if row['poi_type'] == 'standard':
                min_dist = MINDEST_ABSTAND_GEBÄUDE_M
            else:
                poi_config = POI_PRIORITY_CONFIG.get(row['poi_type'], {'min_distance_buildings': MINDEST_ABSTAND_GEBÄUDE_M})
                min_dist = poi_config['min_distance_buildings']
            
            if row['abstand_gebaeude'] >= min_dist:
                geeignete_indices.append(idx)
        
        flaechen = flaechen.loc[geeignete_indices]
        print(f"✓ {len(flaechen)} Zellen nach POI-angepasster Gebäude-Abstandsprüfung")
    
    if len(strassen_gdf) > 0:
        strassen_union = strassen_gdf.geometry.unary_union
        flaechen["abstand_strasse"] = flaechen.geometry.apply(lambda x: x.distance(strassen_union))
        
        # Dynamische Abstandsprüfung je POI-Typ
        geeignete_indices = []
        for idx, row in flaechen.iterrows():
            if row['poi_type'] == 'standard':
                min_dist = MINDEST_ABSTAND_STRASSE_M
            else:
                poi_config = POI_PRIORITY_CONFIG.get(row['poi_type'], {'min_distance_roads': MINDEST_ABSTAND_STRASSE_M})
                min_dist = poi_config['min_distance_roads']
            
            if row['abstand_strasse'] >= min_dist:
                geeignete_indices.append(idx)
        
        flaechen = flaechen.loc[geeignete_indices]
        print(f"✓ {len(flaechen)} Zellen nach POI-angepasster Straßen-Abstandsprüfung")
    
    # Prioritätsscore berechnen (kombiniert POI-Gewichtung mit Abständen)
    flaechen['prioritaets_score'] = (
        flaechen['poi_weight'] * 
        (1 + 1/np.maximum(flaechen.get('nearest_poi_distance', 100), 1))  # Näher = höhere Priorität
    )
    
    # Aufräumen - entferne temporäre Spalten
    columns_to_drop = ["flaeche", "abstand_gebaeude", "abstand_strasse", "nearest_poi_distance"]
    flaechen = flaechen.drop(columns=columns_to_drop, errors="ignore")
    
    # POI-Statistiken ausgeben
    poi_stats = flaechen['poi_type'].value_counts()
    print("\n📊 POI-Verteilung der geeigneten Flächen:")
    for poi_type, count in poi_stats.items():
        if poi_type in POI_PRIORITY_CONFIG:
            desc = POI_PRIORITY_CONFIG[poi_type]['description']
            weight = POI_PRIORITY_CONFIG[poi_type]['weight']
            print(f"   🎯 {poi_type}: {count} Flächen (Gewichtung: {weight}x) - {desc}")
        else:
            print(f"   📍 {poi_type}: {count} Flächen")
    
    print(f"\n🌳 Gesamt: {len(flaechen)} geeignete Flächen mit POI-Bewertung")
    return flaechen

# Backward compatibility - originale Funktion bleibt erhalten
def bewertung_freier_zellen(freie_zellen, gebaeude_gdf, strassen_gdf):
    """
    Originale Bewertung freier Zellen (für Rückwärtskompatibilität)
    Verwendet Standard-Abstandskriterien ohne POI-Bewertung
    """
    flaechen = freie_zellen.copy()
    flaechen["flaeche"] = flaechen.geometry.area
    flaechen = flaechen[flaechen["flaeche"] >= MINDEST_GROESSE_M2]
    
    if len(gebaeude_gdf) > 0:
        gebaeude_union = gebaeude_gdf.geometry.unary_union
        flaechen["abstand_gebaeude"] = flaechen.geometry.apply(lambda x: x.distance(gebaeude_union))
        flaechen = flaechen[flaechen["abstand_gebaeude"] >= MINDEST_ABSTAND_GEBÄUDE_M]
    
    if len(strassen_gdf) > 0:
        strassen_union = strassen_gdf.geometry.unary_union
        flaechen["abstand_strasse"] = flaechen.geometry.apply(lambda x: x.distance(strassen_union))
        flaechen = flaechen[flaechen["abstand_strasse"] >= MINDEST_ABSTAND_STRASSE_M]
    
    return flaechen.drop(columns=["flaeche", "abstand_gebaeude", "abstand_strasse"], errors="ignore")