#!/usr/bin/env python3
"""
main_overlay.py - Hauptskript für Baumpflanzungs-Prioritäten

Führt die Überlagerung von Eignungs- und Temperaturdaten durch
und erstellt priorisierte Empfehlungen für Baumpflanzungen.
"""

import logging
import sys
from pathlib import Path

# Lokale Module
from config import (
    PLACE,
    USE_PERZENTILE,
    TEMPERATUR_SCHWELLENWERT_HOCH,
    TEMPERATUR_SCHWELLENWERT_MITTEL,
    TEMPERATUR_SCHWELLENWERT_NIEDRIG,
    TEMPERATUR_PERZENTIL_HOCH,
    TEMPERATUR_PERZENTIL_MITTEL,
    TEMPERATUR_PERZENTIL_NIEDRIG,
    OVERLAY_OUTPUT_GEOJSON,
    OVERLAY_OUTPUT_HTML,
    OVERLAY_OUTPUT_CSV,
    get_eignung_pfad,
    get_temperatur_pfad,
)

from modules.overlay import run_overlay_analysis
from modules.visualizer import zeige_freie_zellen_karte  # Dein existierender Visualizer


def setup_logging():
    """Konfiguriert Logging"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler('overlay.log', encoding='utf-8'),
        ],
    )


def check_input_files(eignung_pfad: str, temperatur_pfad: str) -> bool:
    """Prüft, ob erforderliche Eingabedateien existieren"""
    missing_files = []

    if not Path(eignung_pfad).exists():
        missing_files.append(f"Eignungsdaten: {eignung_pfad}")

    if not Path(temperatur_pfad).exists():
        missing_files.append(f"Temperaturdaten: {temperatur_pfad}")

    if missing_files:
        logging.error("❌ Fehlende Eingabedateien:")
        for file in missing_files:
            logging.error(f"   - {file}")
        logging.info("\n💡 Führe zuerst folgende Skripte aus:")
        logging.info("   1. python main.py                              # Eignungsdaten")
        logging.info("   2. python modules/sentinel_temperature.py      # Temperaturdaten")
        return False

    return True


def create_priority_visualization(overlay_gdf, output_html: str, temperatur_pfad: str = None):
    """Erstellt interaktive Folium-Karte mit Prioritäten"""
    try:
        from modules.priority_visualizer import create_priority_map, load_gebaeude_for_visualization
        from osmnx import geocode

        gebaeude = load_gebaeude_for_visualization(PLACE)
        center = geocode(PLACE)

        create_priority_map(
            overlay_gdf=overlay_gdf,
            gebaeude_gdf=gebaeude,
            center=center,
            dateipfad=output_html,
            temperatur_pfad=temperatur_pfad,
        )

        logging.info(f"✓ Interaktive Priority-Karte erstellt: {output_html}")

    except Exception as e:
        logging.error(f"Fehler bei Karten-Erstellung: {e}")

        # Fallback: HTML-Report
        stats = overlay_gdf.attrs if hasattr(overlay_gdf, 'attrs') else {}

        html_content = f'''
        <!DOCTYPE html>
        <html>
        <head>
            <title>Baumpflanzungs-Prioritäten - {PLACE}</title>
            <meta charset="utf-8">
            <style>
                body {{ font-family: Arial, sans-serif; margin: 40px; }}
                .priority-high   {{ color: #FF0000; font-weight: bold; }}
                .priority-medium {{ color: #FF8C00; font-weight: bold; }}
                .priority-low    {{ color: #FFD700; font-weight: bold; }}
                .priority-minimal {{ color: #90EE90; }}
                .stats {{ background: #f5f5f5; padding: 20px; border-radius: 5px; }}
            </style>
        </head>
        <body>
            <h1>🌳🔥 Baumpflanzungs-Prioritäten für {PLACE}</h1>
            <p><strong>⚠️ Interaktive Karte konnte nicht erstellt werden.</strong></p>
            <p>Fehler: {e}</p>

            <div class="stats">
                <h2>📊 Overlay-Statistiken:</h2>
                <ul>
                    <li><strong>Gesamt geeignete Hotspots:</strong> {stats.get("gesamt", "N/A")}</li>
                    <li><span class="priority-high">🔥 Hohe Priorität:</span> {stats.get("hoch", "N/A")}</li>
                    <li><span class="priority-medium">🟡 Mittlere Priorität:</span> {stats.get("mittel", "N/A")}</li>
                    <li><span class="priority-low">🟢 Niedrige Priorität:</span> {stats.get("niedrig", "N/A")}</li>
                    <li><span class="priority-minimal">⚪ Geringe Priorität:</span> {stats.get("gering", "N/A")}</li>
                </ul>
            </div>

            <p>📁 Nutze die <a href="{OVERLAY_OUTPUT_GEOJSON}">GeoJSON-Datei</a> in QGIS für Visualisierung.</p>
        </body>
        </html>
        '''

        with open(output_html, 'w', encoding='utf-8') as f:
            f.write(html_content)

        logging.info(f"✓ Fallback HTML-Report erstellt: {output_html}")


def main():
    """Hauptfunktion"""

    setup_logging()

    logging.info("🌳🔥 Baumpflanzungs-Prioritäten-Analyse")
    logging.info(f"Ort: {PLACE}")

    if USE_PERZENTILE:
        logging.info(
            f"Klassifikationsmodus: Perzentil (selbstkalibrierend)  "
            f"P{TEMPERATUR_PERZENTIL_NIEDRIG:g} / "
            f"P{TEMPERATUR_PERZENTIL_MITTEL:g} / "
            f"P{TEMPERATUR_PERZENTIL_HOCH:g}"
        )
    else:
        logging.info(
            f"Klassifikationsmodus: Absolut  "
            f"{TEMPERATUR_SCHWELLENWERT_NIEDRIG}°C / "
            f"{TEMPERATUR_SCHWELLENWERT_MITTEL}°C / "
            f"{TEMPERATUR_SCHWELLENWERT_HOCH}°C"
        )

    # Eingabepfade
    eignung_pfad = get_eignung_pfad()
    temperatur_pfad = get_temperatur_pfad()

    logging.info("Suche Eingabedateien:")
    logging.info(f"  - Eignung:    {eignung_pfad}")
    logging.info(f"  - Temperatur: {temperatur_pfad}")

    if not check_input_files(eignung_pfad, temperatur_pfad):
        sys.exit(1)

    Path(OVERLAY_OUTPUT_GEOJSON).parent.mkdir(parents=True, exist_ok=True)

    # Overlay-Analyse durchführen
    overlay_result = run_overlay_analysis(
        eignung_pfad    = eignung_pfad,
        temperatur_pfad = temperatur_pfad,
        output_geojson  = OVERLAY_OUTPUT_GEOJSON,
        output_csv      = OVERLAY_OUTPUT_CSV,
        # Absolute Schwellen (Fallback wenn USE_PERZENTILE = False)
        temp_hoch       = TEMPERATUR_SCHWELLENWERT_HOCH,
        temp_mittel     = TEMPERATUR_SCHWELLENWERT_MITTEL,
        temp_niedrig    = TEMPERATUR_SCHWELLENWERT_NIEDRIG,
        # Perzentil-Konfiguration
        use_percentiles = USE_PERZENTILE,
        perc_hoch       = TEMPERATUR_PERZENTIL_HOCH,
        perc_mittel     = TEMPERATUR_PERZENTIL_MITTEL,
        perc_niedrig    = TEMPERATUR_PERZENTIL_NIEDRIG,
    )

    if overlay_result is None:
        logging.error("❌ Overlay-Analyse fehlgeschlagen")
        sys.exit(1)

    # Visualisierung
    create_priority_visualization(overlay_result, OVERLAY_OUTPUT_HTML, temperatur_pfad)

    # Zusammenfassung
    stats = overlay_result.attrs if hasattr(overlay_result, 'attrs') else {}

    logging.info("=" * 50)
    logging.info("✅ ERFOLGREICH ABGESCHLOSSEN")
    logging.info("=" * 50)
    logging.info(f"📊 {stats.get('gesamt', 0)} priorisierte Baumplatz-Empfehlungen")
    logging.info(f"🔥 {stats.get('hoch', 0)} Hotspots mit hoher Priorität")

    # Bei Perzentil-Modus: die berechneten Schwellen mit ausgeben
    if USE_PERZENTILE and 'schwelle_hoch' in stats:
        logging.info(
            f"   Berechnete Schwellen: "
            f"HOCH ≥{stats['schwelle_hoch']:.1f}°C  "
            f"MITTEL ≥{stats['schwelle_mittel']:.1f}°C  "
            f"NIEDRIG ≥{stats['schwelle_niedrig']:.1f}°C"
        )

    logging.info("")
    logging.info("📁 Ausgabedateien:")
    logging.info(f"   - GeoJSON: {OVERLAY_OUTPUT_GEOJSON}")
    logging.info(f"   - CSV:     {OVERLAY_OUTPUT_CSV}")
    logging.info(f"   - Karte:   {OVERLAY_OUTPUT_HTML}")
    logging.info("")
    logging.info("🎯 Die Datei mit hoher Priorität zeigt die wichtigsten Standorte")
    logging.info("   für Baumpflanzungen zur Hitzeminderung.")


if __name__ == "__main__":
    main()