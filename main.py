# main.py
# von meinem ML-Projekt zur Stadtbegrünung
import os
from config import PLACE
from modules.osm_loader import lade_osm_daten, lade_strassen, lade_ausschlussflachen
from modules.raster import erstelle_raster
from modules.filter import berechne_freie_zellen
from modules.visualizer import zeige_freie_zellen_karte
#from modules.eignung import bewertung_freier_zellen
from modules.eignung import bewertung_freier_zellen_mit_poi
from modules.export import speichere_zellen

def main():
    print("Starte Analyse für:", PLACE)
   
    # 1. Daten laden
    gebaeude, grenze, bounds = lade_osm_daten(PLACE)
    print(f"Arbeitsgebiet: {bounds}")
    ausschluss_union = lade_ausschlussflachen(PLACE)
    strassen = lade_strassen(PLACE)
    
    # 2. Raster erstellen
    raster = erstelle_raster(grenze, rastergroesse=10)
   
    # 3. Freie Zellen berechnen
    freie_zellen = berechne_freie_zellen(raster, gebaeude, ausschluss_union)
   
    # 4. Bewertung der freien Zellen
    #geeignete_zellen = berechne_freie_zellen(freie_zellen, gebaeude, strassen)

    # Erweiterte Bewertung mit POI-Prioritäten
    geeignete_zellen = bewertung_freier_zellen_mit_poi(
        freie_zellen=freie_zellen,
        gebaeude_gdf=gebaeude,
        strassen_gdf=strassen, 
        place=PLACE  # Lädt automatisch POIs für den Ort
    )

    # 5. Karte erzeugen (nur wenn nicht vorhanden)
    karte_pfad = "output/freie_zellen_karte.html"
    if not os.path.exists(karte_pfad):
        print("🗺️ Erstelle interaktive Karte...")
        from osmnx import geocode
        center = geocode(PLACE)
        zeige_freie_zellen_karte(freie_zellen, gebaeude, center, karte_pfad)
    else:
        print(f"✓ Karte bereits vorhanden: {karte_pfad}")
    
    # 6. Export der geeigneten Zellen (nur wenn nicht vorhanden)
    basisname = PLACE.lower().replace(" ", "_").replace(",", "").replace("-", "_")
    geojson_pfad = f"output/eignung_{basisname}.geojson"
    csv_pfad = f"output/eignung_{basisname}.csv"
    
    if not os.path.exists(geojson_pfad) or not os.path.exists(csv_pfad):
        print("📁 Exportiere Eignungsdaten...")
        speichere_zellen(
            gdf=geeignete_zellen, 
            ortsname=f"eignung_{PLACE}",
            ordner="output",
            formate=("geojson", "csv")
        )
    else:
        print(f"✓ Export bereits vorhanden: {geojson_pfad}, {csv_pfad}")
    
    print(f"✅ Analyse abgeschlossen für {PLACE}")
    print(f"📊 {len(geeignete_zellen)} geeignete Zellen gefunden")
    
    # 7. Temperaturkarte erzeugen (optional)
    # from modules.sentinental_temperatur import lade_temperatur_layer

if __name__ == "__main__":
    main()
