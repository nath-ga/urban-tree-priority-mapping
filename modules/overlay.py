# overlay.py

import geopandas as gpd
import pandas as pd
import numpy as np
from pathlib import Path
import logging
from typing import Tuple, Optional

def load_geojson_safe(filepath: str) -> Optional[gpd.GeoDataFrame]:
    """
    Lädt GeoJSON sicher und gibt None zurück wenn Datei nicht existiert
    """
    if not Path(filepath).exists():
        logging.warning(f"Datei nicht gefunden: {filepath}")
        return None

    try:
        gdf = gpd.read_file(filepath)
        logging.info(f"✓ GeoJSON geladen: {filepath} ({len(gdf)} Features)")
        return gdf
    except Exception as e:
        logging.error(f"Fehler beim Laden von {filepath}: {e}")
        return None

def harmonize_crs(eignung_gdf: gpd.GeoDataFrame, temp_gdf: gpd.GeoDataFrame) -> Tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """
    Stellt sicher, dass beide GeoDataFrames das gleiche CRS haben
    """
    target_crs = eignung_gdf.crs

    if temp_gdf.crs != target_crs:
        logging.info(f"Projiziere Temperatur-Daten von {temp_gdf.crs} nach {target_crs}")
        temp_gdf = temp_gdf.to_crs(target_crs)

    return eignung_gdf, temp_gdf

def berechne_schwellen(temperatures: pd.Series,
                       use_percentiles: bool,
                       perc_hoch: float,
                       perc_mittel: float,
                       perc_niedrig: float,
                       abs_hoch: float,
                       abs_mittel: float,
                       abs_niedrig: float) -> Tuple[float, float, float]:
    """
    Berechnet Temperaturschwellen – entweder aus Perzentilen der tatsächlichen
    Datenverteilung oder als absolute Werte.

    Perzentil-Modus empfohlen: Schwellen passen sich automatisch an echte
    Temperaturdaten an, unabhängig von Ort, Jahr oder Jahreszeit.

    Args:
        temperatures:    Temperaturreihe der geeigneten Zellen (nach Spatial Join)
        use_percentiles: True → Schwellen aus Perzentilen berechnen
        perc_hoch/mittel/niedrig: Perzentil-Werte (0–100)
        abs_hoch/mittel/niedrig:  Absolute Fallback-Werte (°C)

    Returns:
        Tuple (schwelle_hoch, schwelle_mittel, schwelle_niedrig) in °C
    """
    if use_percentiles:
        t_hoch    = float(np.percentile(temperatures, perc_hoch))
        t_mittel  = float(np.percentile(temperatures, perc_mittel))
        t_niedrig = float(np.percentile(temperatures, perc_niedrig))

        logging.info(
            f"Perzentil-Schwellen aus Datenprofil:\n"
            f"    HOCH    P{perc_hoch:g}  → ≥{t_hoch:.2f}°C\n"
            f"    MITTEL  P{perc_mittel:g}  → ≥{t_mittel:.2f}°C\n"
            f"    NIEDRIG P{perc_niedrig:g}  → ≥{t_niedrig:.2f}°C\n"
            f"    (Datenbereich: {temperatures.min():.1f}°C – {temperatures.max():.1f}°C)"
        )
        return t_hoch, t_mittel, t_niedrig
    else:
        logging.info(
            f"Absolute Schwellen:\n"
            f"    HOCH    ≥{abs_hoch}°C\n"
            f"    MITTEL  ≥{abs_mittel}°C\n"
            f"    NIEDRIG ≥{abs_niedrig}°C"
        )
        return abs_hoch, abs_mittel, abs_niedrig

def classify_priority(temperature: float,
                      temp_hoch: float,
                      temp_mittel: float,
                      temp_niedrig: float) -> str:
    """
    Klassifiziert Priorität basierend auf Temperatur
    """
    if temperature >= temp_hoch:
        return "HOCH"
    elif temperature >= temp_mittel:
        return "MITTEL"
    elif temperature >= temp_niedrig:
        return "NIEDRIG"
    else:
        return "GERING"

def get_priority_color(priority: str) -> str:
    """
    Gibt Farbe für Prioritätsstufe zurück
    """
    colors = {
        "HOCH": "#FF0000",
        "MITTEL": "#FF8C00",
        "NIEDRIG": "#FFD700",
        "GERING": "#90EE90"
    }
    return colors.get(priority, "#808080")

def overlay_eignung_temperatur(eignung_pfad: str,
                               temperatur_pfad: str,
                               temp_hoch: float,
                               temp_mittel: float,
                               temp_niedrig: float,
                               use_percentiles: bool = False,
                               perc_hoch: float = 90,
                               perc_mittel: float = 70,
                               perc_niedrig: float = 50) -> Optional[gpd.GeoDataFrame]:
    """
    Führt räumliche Überlagerung von Eignungs- und Temperaturdaten durch.

    Schwellen-Modi:
        use_percentiles=False (Standard):
            Klassifiziert nach absoluten Temperaturwerten (temp_hoch/mittel/niedrig).
            Vorteil: Nachvollziehbar, direkter Klimabezug.
            Nachteil: Muss manuell auf neue Daten kalibriert werden.

        use_percentiles=True (empfohlen bei echten Daten):
            Schwellen werden aus der tatsächlichen Temperaturverteilung
            der geeigneten Zellen berechnet.
            Vorteil: Selbstkalibrierend – funktioniert für jede Stadt,
            jedes Jahr, jeden Datensatz ohne Anpassung.
            Nachteil: Vergleich zwischen verschiedenen Läufen erfordert
            Beachtung der jeweiligen Schwellen.

    Args:
        eignung_pfad / temperatur_pfad: Eingabedateien
        temp_hoch/mittel/niedrig:       Absolute Schwellen (Fallback/Modus 1)
        use_percentiles:                Aktiviert Perzentil-Modus
        perc_hoch/mittel/niedrig:       Perzentilwerte für Modus 2 (0–100)

    Returns:
        GeoDataFrame mit Prioritäten oder None bei Fehler
    """

    # 1. Daten laden
    eignung_gdf = load_geojson_safe(eignung_pfad)
    temp_gdf    = load_geojson_safe(temperatur_pfad)

    if eignung_gdf is None or temp_gdf is None:
        logging.error("Konnte erforderliche Eingabedateien nicht laden")
        return None

    # 2. CRS harmonisieren
    eignung_gdf, temp_gdf = harmonize_crs(eignung_gdf, temp_gdf)

    # 3. Nur geeignete Zellen behalten
    if 'geeignet' in eignung_gdf.columns:
        geeignete_zellen = eignung_gdf[eignung_gdf['geeignet'] == True].copy()
    else:
        logging.warning("Spalte 'geeignet' nicht gefunden, verwende alle Zellen")
        geeignete_zellen = eignung_gdf.copy()

    logging.info(f"Geeignete Zellen: {len(geeignete_zellen)}")

    # 4. Räumliche Überlagerung
    try:
        overlay = gpd.sjoin(geeignete_zellen, temp_gdf, how='inner', predicate='intersects')
        logging.info(f"Räumliche Überlagerung erfolgreich: {len(overlay)} Matches")
    except Exception as e:
        logging.error(f"Fehler bei räumlicher Überlagerung: {e}")
        return None

    # 5. Duplikate: pro Zelle höchste Temperatur behalten
    if len(overlay) > len(geeignete_zellen):
        overlay = overlay.loc[overlay.groupby(overlay.index)['temperature'].idxmax()]
        logging.info(f"Nach Duplikat-Entfernung: {len(overlay)} Zellen")

    # 6. Schwellen berechnen (absolut oder aus Datenverteilung)
    t_hoch, t_mittel, t_niedrig = berechne_schwellen(
        temperatures    = overlay['temperature'],
        use_percentiles = use_percentiles,
        perc_hoch       = perc_hoch,
        perc_mittel     = perc_mittel,
        perc_niedrig    = perc_niedrig,
        abs_hoch        = temp_hoch,
        abs_mittel      = temp_mittel,
        abs_niedrig     = temp_niedrig
    )

    # 7. Prioritäten zuweisen
    overlay['prioritaet'] = overlay['temperature'].apply(
        lambda t: classify_priority(t, t_hoch, t_mittel, t_niedrig)
    )
    overlay['farbe'] = overlay['prioritaet'].apply(get_priority_color)

    # Berechnete Schwellen als Metadaten speichern (für Karte/Export)
    overlay['schwelle_hoch']    = t_hoch
    overlay['schwelle_mittel']  = t_mittel
    overlay['schwelle_niedrig'] = t_niedrig

    # 8. Statistiken
    stats = {
        'gesamt':   len(overlay),
        'hoch':     len(overlay[overlay['prioritaet'] == 'HOCH']),
        'mittel':   len(overlay[overlay['prioritaet'] == 'MITTEL']),
        'niedrig':  len(overlay[overlay['prioritaet'] == 'NIEDRIG']),
        'gering':   len(overlay[overlay['prioritaet'] == 'GERING']),
        'temp_min': overlay['temperature'].min(),
        'temp_max': overlay['temperature'].max(),
        'temp_mean': overlay['temperature'].mean(),
        'schwelle_hoch':    t_hoch,
        'schwelle_mittel':  t_mittel,
        'schwelle_niedrig': t_niedrig,
    }

    modus = "Perzentil" if use_percentiles else "Absolut"
    logging.info(f"""
    Overlay-Statistiken [{modus}-Modus]:
    - Gesamt geeignete Hotspots: {stats['gesamt']}
    - Hohe Priorität   (≥{t_hoch:.1f}°C): {stats['hoch']}
    - Mittlere Priorität (≥{t_mittel:.1f}°C): {stats['mittel']}
    - Niedrige Priorität (≥{t_niedrig:.1f}°C): {stats['niedrig']}
    - Geringe Priorität  (<{t_niedrig:.1f}°C): {stats['gering']}
    - Temperaturbereich: {stats['temp_min']:.1f}°C - {stats['temp_max']:.1f}°C
    - Durchschnittstemperatur: {stats['temp_mean']:.1f}°C
    """)

    overlay.attrs = stats
    return overlay

def export_overlay_results(overlay_gdf: gpd.GeoDataFrame,
                           geojson_pfad: str,
                           csv_pfad: str) -> bool:
    """
    Exportiert Overlay-Ergebnisse als GeoJSON und CSV
    """
    try:
        overlay_gdf.to_file(geojson_pfad, driver='GeoJSON')
        logging.info(f"✓ GeoJSON exportiert: {geojson_pfad}")

        csv_data = overlay_gdf.drop(columns=['geometry']).copy()
        csv_data.to_csv(csv_pfad, index=False, encoding='utf-8')
        logging.info(f"✓ CSV exportiert: {csv_pfad}")

        return True

    except Exception as e:
        logging.error(f"Fehler beim Export: {e}")
        return False

def run_overlay_analysis(eignung_pfad: str,
                         temperatur_pfad: str,
                         output_geojson: str,
                         output_csv: str,
                         temp_hoch: float,
                         temp_mittel: float,
                         temp_niedrig: float,
                         use_percentiles: bool = False,
                         perc_hoch: float = 90,
                         perc_mittel: float = 70,
                         perc_niedrig: float = 50) -> Optional[gpd.GeoDataFrame]:
    """
    Hauptfunktion für Overlay-Analyse.

    Neue Parameter (optional, abwärtskompatibel):
        use_percentiles: True → selbstkalibrierender Perzentil-Modus
        perc_hoch/mittel/niedrig: Perzentilwerte (Standard: 90/70/50)

    Returns:
        GeoDataFrame mit Ergebnissen oder None bei Fehler
    """

    logging.info("🌳 Starte Overlay-Analyse...")

    result = overlay_eignung_temperatur(
        eignung_pfad    = eignung_pfad,
        temperatur_pfad = temperatur_pfad,
        temp_hoch       = temp_hoch,
        temp_mittel     = temp_mittel,
        temp_niedrig    = temp_niedrig,
        use_percentiles = use_percentiles,
        perc_hoch       = perc_hoch,
        perc_mittel     = perc_mittel,
        perc_niedrig    = perc_niedrig,
    )

    if result is None:
        return None

    success = export_overlay_results(result, output_geojson, output_csv)

    if success:
        logging.info("✅ Overlay-Analyse erfolgreich abgeschlossen!")
        return result
    else:
        logging.error("❌ Fehler beim Export der Overlay-Ergebnisse")
        return None
