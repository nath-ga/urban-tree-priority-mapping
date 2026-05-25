# sentinel_temperature.py
"""
Temperatur-Modul (Open-Meteo ERA5-Land)
Ersetzt synthetische Berechnung durch echte historische Temperaturdaten.

Datenquelle: Open-Meteo Archive API
  - ERA5-Land Reanalyse, ~1km Auflösung
  - Kostenlos, kein API-Key, kein Account
  - Historische Daten verfügbar

Methode:
  1. Open-Meteo liefert echte Temperaturmesswerte als Baseline
  2. OSM-Landnutzung korrigiert räumliche Variation (UHI-Effekt)
  3. Schnelle geopandas-sjoin statt langsamer .contains()-Schleife

API-Kompatibilität: Gleiche Klassen/Funktionssignaturen wie vorher.
"""

import os
import sys
import hashlib
import calendar
import warnings
import requests
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from scipy.interpolate import griddata
from scipy.spatial import cKDTree
import matplotlib.pyplot as plt

warnings.filterwarnings('ignore')
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"

print("🌡️ Open-Meteo LST Loader (ERA5-Land) bereit...")


def _osmnx_features(north: float, south: float, east: float, west: float, tags: dict):
    """
    Kompatibler Wrapper für osmnx.features_from_bbox.
    Unterstützt osmnx < 1.0, 1.x und 2.x automatisch.
    """
    import osmnx as ox

    # osmnx >= 2.0: bbox als Keyword-Argument (west, south, east, north)
    try:
        return ox.features_from_bbox(bbox=(west, south, east, north), tags=tags)
    except (AttributeError, TypeError):
        pass

    # osmnx 1.x: positionale Argumente (north, south, east, west)
    try:
        return ox.features_from_bbox(north, south, east, west, tags=tags)
    except (AttributeError, TypeError):
        pass

    # osmnx < 1.0: geometries_from_bbox
    try:
        return ox.geometries_from_bbox(north, south, east, west, tags=tags)
    except AttributeError:
        raise RuntimeError(
            "osmnx nicht kompatibel. Bitte aktualisieren: pip install osmnx --upgrade"
        )


def place_hash(place):
    """Hash für Dateibenennung - identisch mit alter Implementierung"""
    return hashlib.md5(place.encode("utf-8")).hexdigest()[:8]


class SentinelLSTLoader:
    """
    API-kompatibler Ersatz - intern jetzt Open-Meteo statt synthetisch.
    Gleiche public-Methoden wie vorher.
    """

    def __init__(self, output_dir="output"):
        self.output_dir = output_dir
        self.cache_dir = "data/sentinel"
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Öffentliche Methode (API-kompatibel mit alter Implementierung)
    # ------------------------------------------------------------------

    def berechne_lst_aus_landsat(self, bounds, place, year=2024, month=8):
        """
        Lädt echte ERA5-Land Temperaturen + OSM-UHI-Korrektur.
        API-kompatibel: gleiche Signatur wie synthetische Vorgängerversion.

        Returns:
            GeoDataFrame mit 'temperature' in EPSG:4326
        """
        print(f"🌡️ Lade echte Temperaturen für {place} ({year}-{month:02d})...")

        hash_id = place_hash(place)
        cache_file = f"{self.cache_dir}/cache_real_lst_{hash_id}_{year}_{month}.geojson"

        if os.path.exists(cache_file):
            print("📁 Lade echte LST aus Cache...")
            return gpd.read_file(cache_file)

        # 1. Echte Daten von Open-Meteo
        grid_points, real_temps = self._fetch_open_meteo_grid(bounds, year, month)

        if len(grid_points) < 3:
            print("⚠️ Open-Meteo nicht erreichbar – Fallback auf kalibrierte Synthese")
            return self._kalibrierter_fallback(bounds, place, year, month)

        baseline_mean = float(np.mean(real_temps))
        print(f"✅ ERA5-Land Baseline: {min(real_temps):.1f}–{max(real_temps):.1f}°C, "
              f"Mittel: {baseline_mean:.1f}°C")

        # 2. Interpoliere auf dichtes 20m-Grid
        gdf_grid, grid_shape = self._interpoliere_auf_grid(
            bounds, grid_points, real_temps, baseline_mean)

        # 3. Räumliche UHI: Umgebungs-Versiegelung wirkt auf jede Fläche
        gdf_grid = self._uhi_raeumlich(gdf_grid, bounds, grid_shape)

        # 4. Minimales Rauschen
        noise = np.random.normal(0, 0.2, len(gdf_grid))
        gdf_grid['temperature'] = gdf_grid['temperature'] + noise

        # Cache speichern
        gdf_grid.to_file(cache_file, driver='GeoJSON')
        print(f"💾 Echte LST gecacht: {cache_file}")

        print(f"🌡️ Temperaturbereich: {gdf_grid['temperature'].min():.1f}°C "
              f"– {gdf_grid['temperature'].max():.1f}°C")

        return gdf_grid

    # ------------------------------------------------------------------
    # Open-Meteo API
    # ------------------------------------------------------------------

    def _fetch_open_meteo_grid(self, bounds, year, month):
        """
        Fragt Open-Meteo für ein Stichproben-Grid ab (~1km Abstand).
        Gibt valide (lon, lat, temp)-Tupel zurück.
        """
        west, south, east, north = (
            bounds['west'], bounds['south'], bounds['east'], bounds['north']
        )

        step = 0.009  # ~1 km bei deutschen Breiten
        lats = np.arange(south, north + step, step)
        lons = np.arange(west, east + step, step)
        lat_list = [lat for lat in lats for lon in lons]
        lon_list = [lon for lat in lats for lon in lons]

        last_day = calendar.monthrange(year, month)[1]
        start_date = f"{year}-{month:02d}-01"
        end_date = f"{year}-{month:02d}-{last_day}"

        print(f"📡 Open-Meteo API: {len(lat_list)} Grid-Punkte, {start_date}–{end_date}")

        grid_points = []
        real_temps = []

        BATCH = 20  # Punkte pro Request
        for i in range(0, len(lat_list), BATCH):
            b_lats = lat_list[i:i + BATCH]
            b_lons = lon_list[i:i + BATCH]

            try:
                temp_batch = self._api_request(b_lats, b_lons, start_date, end_date)
                for j, temp in enumerate(temp_batch):
                    if temp is not None:
                        grid_points.append((b_lons[j], b_lats[j]))
                        real_temps.append(temp)

                print(f"   ✅ Batch {i // BATCH + 1}/{(len(lat_list) - 1) // BATCH + 1}: "
                      f"{sum(t is not None for t in temp_batch)} valide Punkte")

            except Exception as e:
                print(f"   ⚠️ Batch {i // BATCH + 1} fehlgeschlagen: {e}")

        return grid_points, real_temps

    def _api_request(self, lats, lons, start_date, end_date):
        """
        Einzelner API-Request an Open-Meteo.
        Unterstützt mehrere Koordinaten (kommagetrennt).
        Gibt Liste von P90-Maximaltemperaturen zurück.
        """
        params = {
            "latitude": ",".join(f"{la:.4f}" for la in lats),
            "longitude": ",".join(f"{lo:.4f}" for lo in lons),
            "start_date": start_date,
            "end_date": end_date,
            "daily": "temperature_2m_max",
            "timezone": "Europe/Berlin"
        }

        resp = requests.get(OPEN_METEO_ARCHIVE, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        # API gibt Dict zurück bei 1 Punkt, Liste bei mehreren
        if isinstance(data, dict):
            data = [data]

        results = []
        for station in data:
            if "daily" in station and "temperature_2m_max" in station["daily"]:
                temps = [t for t in station["daily"]["temperature_2m_max"] if t is not None]
                if temps:
                    # 90. Perzentil: "heißer Tag", nicht Ausreißer-Maximum
                    results.append(float(np.percentile(temps, 90)))
                else:
                    results.append(None)
            else:
                results.append(None)

        return results

    # ------------------------------------------------------------------
    # Räumliche Verarbeitung
    # ------------------------------------------------------------------

    def _interpoliere_auf_grid(self, bounds, grid_points, real_temps, fallback_mean):
        """
        Interpoliert ERA5-Stichproben auf dichtes 20m-Ausgabe-Grid.
        Methode: lineare Interpolation (scipy griddata).
        """
        west, south, east, north = (
            bounds['west'], bounds['south'], bounds['east'], bounds['north']
        )

        resolution = 0.0002  # ~20m bei deutschen Breiten
        x_coords = np.arange(west, east, resolution)
        y_coords = np.arange(south, north, resolution)
        xx, yy = np.meshgrid(x_coords, y_coords)

        n_output = xx.size
        print(f"📐 Erstelle {len(x_coords)} × {len(y_coords)} Grid ({n_output:,} Punkte)")

        src_pts = np.array(grid_points)     # shape (n, 2): [lon, lat]
        src_temps = np.array(real_temps)

        interp = griddata(
            src_pts,
            src_temps,
            (xx, yy),
            method='linear',
            fill_value=fallback_mean
        )

        gdf = gpd.GeoDataFrame(
            {'temperature': interp.flatten()},
            geometry=gpd.points_from_xy(xx.flatten(), yy.flatten()),
            crs='EPSG:4326'
        )

        # grid_shape = (Zeilen, Spalten) für späteres Reshape beim Glätten
        grid_shape = (len(y_coords), len(x_coords))
        return gdf, grid_shape

    def _uhi_raeumlich(self, gdf_grid, bounds, grid_shape, radius_m=60):
        """
        Räumliche UHI über Umgebungs-Versiegelungsgrad.

        Standardmethode der Stadtklimatologie: Die Temperatur einer Fläche
        wird durch Versiegelung/Vegetation der UMGEBUNG bestimmt, nicht durch
        die Fläche selbst. Eine freie Wiese zwischen Gebäuden ist heiß,
        dieselbe Wiese am Grünzug ist kühl.

        Methode:
          1. Rasterisiere OSM-Landnutzung auf das Grid (versiegelt / grün / Wasser)
          2. Glätte die Masken (gaussian filter) → lokaler Flächenanteil im Umkreis
          3. Temperatur = Baseline + A·Versiegelung − B·Grün − C·Wasser

        Args:
            grid_shape: (n_rows, n_cols) für Reshape
            radius_m:   Einflussradius in Metern (~60m = typische UHI-Skala)
        """
        try:
            from scipy.ndimage import gaussian_filter
        except ImportError:
            print("⚠️ scipy nicht verfügbar – UHI übersprungen")
            return gdf_grid

        import math

        west, south, east, north = (
            bounds['west'], bounds['south'], bounds['east'], bounds['north']
        )
        n_rows, n_cols = grid_shape
        n_pts = len(gdf_grid)

        # Zellgrößen in Metern – Grid ist nicht quadratisch in Metern!
        lat_mid = (south + north) / 2.0
        cell_h_m = (north - south) / n_rows * 111320.0
        cell_w_m = (east - west) / n_cols * 111320.0 * math.cos(math.radians(lat_mid))
        sigma = (radius_m / cell_h_m, radius_m / cell_w_m)

        print(f"   📐 Zellraster {cell_h_m:.0f}×{cell_w_m:.0f}m, "
              f"Glättung σ={sigma[0]:.1f},{sigma[1]:.1f} (Radius {radius_m}m)")

        def feature_maske(tags, geom_type):
            """Binäre Maske (1 wo Feature, sonst 0) als Flat-Array."""
            try:
                feats = _osmnx_features(north, south, east, west, tags=tags)
            except Exception as e:
                print(f"      ⚠️ OSM-Abruf fehlgeschlagen: {e}")
                return np.zeros(n_pts, dtype=float)

            if geom_type == 'polygon':
                feats = feats[feats.geometry.geom_type.isin(
                    ['Polygon', 'MultiPolygon'])][['geometry']].copy()
            else:  # line
                feats = feats[feats.geometry.geom_type.isin(
                    ['LineString', 'MultiLineString'])][['geometry']].copy()
                feats = feats.to_crs('EPSG:25832')
                feats['geometry'] = feats.buffer(6)  # 6m Fahrbahn-Halbbreite
                feats = feats.to_crs('EPSG:4326')

            if len(feats) == 0:
                return np.zeros(n_pts, dtype=float)

            feats = feats.to_crs('EPSG:4326')
            # Eigene Marker-Spalte statt versionsabhängigem 'index_right'
            feats = feats[['geometry']].copy()
            feats['_treffer'] = 1

            joined = gpd.sjoin(gdf_grid[['geometry']], feats,
                               how='left', predicate='within')
            # Ein Punkt kann mehrere Features treffen → auf einen Bool reduzieren
            hit = joined['_treffer'].notna().groupby(level=0).max()
            m = np.zeros(n_pts, dtype=float)
            m[hit.values] = 1.0
            return m

        # Versiegelung = Gebäude + Straßen
        print("   🏢 Rasterisiere Versiegelung...")
        versiegelt = np.clip(
            feature_maske({'building': True}, 'polygon') +
            feature_maske({'highway': ['primary', 'secondary', 'tertiary',
                                       'residential', 'service', 'living_street',
                                       'unclassified']}, 'line'),
            0, 1
        )

        print("   🌳 Rasterisiere Vegetation...")
        gruen = np.clip(
            feature_maske({'landuse': ['grass', 'meadow', 'forest', 'recreation_ground'],
                           'leisure': ['park', 'garden'],
                           'natural': ['wood', 'grassland', 'scrub']}, 'polygon'),
            0, 1
        )

        print("   💧 Rasterisiere Wasser...")
        wasser = np.clip(
            feature_maske({'natural': ['water'],
                           'waterway': ['river', 'stream', 'canal']}, 'polygon'),
            0, 1
        )

        # Glätten → lokaler Flächenanteil im Umkreis
        v_dichte = gaussian_filter(versiegelt.reshape(n_rows, n_cols), sigma=sigma).flatten()
        g_dichte = gaussian_filter(gruen.reshape(n_rows, n_cols),      sigma=sigma).flatten()
        w_dichte = gaussian_filter(wasser.reshape(n_rows, n_cols),     sigma=sigma).flatten()

        # Amplituden (Stadtklima-Literatur: voll versiegelt vs. vegetiert ~ 7-10°C UHI)
        A_VERSIEGELT = 7.0   # max. Erwärmung bei 100% Versiegelung im Umkreis
        A_GRUEN      = 3.0   # max. Kühlung bei 100% Vegetation
        A_WASSER     = 5.0   # max. Kühlung bei 100% Wasser

        delta = (A_VERSIEGELT * v_dichte
                 - A_GRUEN * g_dichte
                 - A_WASSER * w_dichte)

        gdf_grid['temperature'] = gdf_grid['temperature'] + delta

        print(f"   🌡️ UHI-Delta: {delta.min():+.1f} bis {delta.max():+.1f}°C "
              f"(Versiegelung max {v_dichte.max():.0%})")

        return gdf_grid

    def _kalibrierter_fallback(self, bounds, place, year, month):
        """
        Fallback wenn Open-Meteo nicht erreichbar.
        Saisonal kalibrierte Basis statt starr 29°C.
        """
        print("⚠️ Synthetischer Fallback (kalibriert)")

        # Saisonale Mittelwerte für Süddeutschland
        monthly_baseline = {
            5: 23.0, 6: 26.5, 7: 28.5, 8: 27.5, 9: 23.0
        }
        base_temp = monthly_baseline.get(month, 24.0)
        print(f"   Basis: {base_temp}°C (Monat {month}, Süddeutschland)")

        west, south, east, north = (
            bounds['west'], bounds['south'], bounds['east'], bounds['north']
        )

        resolution = 0.0002
        x_coords = np.arange(west, east, resolution)
        y_coords = np.arange(south, north, resolution)
        xx, yy = np.meshgrid(x_coords, y_coords)
        n = xx.size

        temps = np.random.normal(base_temp, 1.0, n)

        gdf = gpd.GeoDataFrame(
            {'temperature': temps},
            geometry=gpd.points_from_xy(xx.flatten(), yy.flatten()),
            crs='EPSG:4326'
        )

        grid_shape = (len(y_coords), len(x_coords))
        return self._uhi_raeumlich(gdf, bounds, grid_shape)

    # ------------------------------------------------------------------
    # Projektion / Rasterung (API-kompatibel)
    # ------------------------------------------------------------------

    def projektiere_und_rastere(self, gdf, target_crs="EPSG:3857", grid_size=20):
        """
        Projiziert GeoDataFrame und erstellt einheitliches Raster.
        API-kompatibel mit alter Implementierung.
        """
        print(f"🗺️ Projiziere auf {target_crs} und erstelle {grid_size}m Raster...")

        gdf_proj = gdf.to_crs(target_crs)
        x_min, y_min, x_max, y_max = gdf_proj.total_bounds

        x_coords = np.arange(x_min, x_max, grid_size)
        y_coords = np.arange(y_min, y_max, grid_size)
        xx, yy = np.meshgrid(x_coords, y_coords)
        raster_pts = list(zip(xx.flatten(), yy.flatten()))

        print(f"📊 Raster: {len(x_coords)} × {len(y_coords)} = {len(raster_pts):,} Zellen")

        # KDTree: schnellster Weg für Nearest-Neighbor auf großen Datasets
        src_coords = np.array([(p.x, p.y) for p in gdf_proj.geometry])
        tree = cKDTree(src_coords)
        _, indices = tree.query(raster_pts)

        raster_temps = gdf_proj.iloc[indices]['temperature'].values

        raster_gdf = gpd.GeoDataFrame(
            {'temperature': raster_temps},
            geometry=[Point(x, y) for x, y in raster_pts],
            crs=target_crs
        )

        print(f"✅ Raster erstellt: {len(raster_gdf):,} Temperaturzellen")
        return raster_gdf

    # ------------------------------------------------------------------
    # Export (API-kompatibel)
    # ------------------------------------------------------------------

    def speichere_temperaturkarte(self, gdf, place, year, month, output_format='geojson'):
        """
        Speichert Temperaturkarte – API-kompatibel mit alter Implementierung.
        Ausgabedateiname identisch → config.py muss nicht geändert werden.
        """
        hash_id = place_hash(place)
        timestamp = f"{year}_{month:02d}"

        if output_format == 'geojson':
            path = f"{self.output_dir}/temperature_{timestamp}_{hash_id}.geojson"
            gdf.to_file(path, driver='GeoJSON')

        elif output_format == 'shapefile':
            path = f"{self.output_dir}/temperature_{timestamp}_{hash_id}.shp"
            gdf.to_file(path)

        elif output_format == 'csv':
            path = f"{self.output_dir}/temperature_{timestamp}_{hash_id}.csv"
            pd.DataFrame({
                'longitude': [p.x for p in gdf.geometry],
                'latitude': [p.y for p in gdf.geometry],
                'temperature': gdf['temperature']
            }).to_csv(path, index=False)

        elif output_format == 'png':
            path = f"{self.output_dir}/temperature_map_{timestamp}_{hash_id}.png"
            self._erstelle_plot(gdf, path, place, year, month)

        print(f"💾 Gespeichert: {path}")
        return path

    def _erstelle_plot(self, gdf, path, place, year, month):
        fig, ax = plt.subplots(figsize=(12, 10))
        gdf.plot(column='temperature', cmap='RdYlBu_r', legend=True, markersize=1, ax=ax)
        ax.set_title(
            f'ERA5-Land Temperatur (Open-Meteo) – {place}\n{year}-{month:02d}',
            fontsize=14, fontweight='bold'
        )
        ax.set_xlabel('Longitude')
        ax.set_ylabel('Latitude')

        stats = (
            f"Quelle: Open-Meteo ERA5-Land\n"
            f"Min: {gdf['temperature'].min():.1f}°C\n"
            f"Max: {gdf['temperature'].max():.1f}°C\n"
            f"Mittel: {gdf['temperature'].mean():.1f}°C\n"
            f"Punkte: {len(gdf):,}"
        )
        ax.text(0.02, 0.98, stats, transform=ax.transAxes, verticalalignment='top',
                bbox=dict(boxstyle='round', facecolor='white', alpha=0.85))
        plt.tight_layout()
        plt.savefig(path, dpi=300, bbox_inches='tight')
        plt.close()
        print(f"🎨 Plot gespeichert: {path}")


# ----------------------------------------------------------------------
# Hauptfunktion (API-kompatibel)
# ----------------------------------------------------------------------

def lade_temperatur_layer(bounds, place, year=2024, month=8,
                          target_crs="EPSG:3857", grid_size=20):
    """
    Hauptfunktion – API-kompatibel mit alter Implementierung.

    Args:
        bounds:     Dict mit 'north', 'south', 'east', 'west'
        place:      Ortsname (für Cache-Hash)
        year:       Jahr (historisch)
        month:      Monat
        target_crs: Ausgabe-CRS
        grid_size:  Rasterauflösung in Metern

    Returns:
        GeoDataFrame mit 'temperature' in target_crs
    """
    print(f"\n🌡️ === Lade Temperaturlayer für {place} ===")
    print(f"📅 {year}-{month:02d}  |  Quelle: Open-Meteo ERA5-Land (echt)")
    print(f"📐 Ziel-CRS: {target_crs}, Raster: {grid_size}m")

    loader = SentinelLSTLoader()

    print("\n📡 Schritt 1: Echte LST-Daten laden...")
    gdf_lst = loader.berechne_lst_aus_landsat(bounds, place, year, month)

    if gdf_lst is None:
        print("❌ Fehler beim Laden der LST-Daten")
        return None

    print("\n🗺️ Schritt 2: Projizieren und rastern...")
    gdf_raster = loader.projektiere_und_rastere(gdf_lst, target_crs, grid_size)

    print("\n💾 Schritt 3: Speichern...")
    loader.speichere_temperaturkarte(gdf_raster, place, year, month, 'geojson')
    loader.speichere_temperaturkarte(gdf_raster, place, year, month, 'png')
    loader.speichere_temperaturkarte(gdf_raster, place, year, month, 'csv')

    print(f"\n✅ Temperaturlayer fertig!")
    print(f"   {len(gdf_raster):,} Punkte im {grid_size}m Raster")
    print(f"   Temperaturbereich: {gdf_raster['temperature'].min():.1f}°C "
          f"– {gdf_raster['temperature'].max():.1f}°C")
    print(f"   Durchschnitt: {gdf_raster['temperature'].mean():.1f}°C")

    return gdf_raster


# ----------------------------------------------------------------------
# Direktaufruf / Test
# ----------------------------------------------------------------------

if __name__ == "__main__":
    print("\n🧪 Teste Open-Meteo LST Loader für Denkendorf...")

    bounds = {
        'north': 48.7134,
        'south': 48.6672,
        'east':  9.3715,
        'west':  9.2875
    }
    place = "73770 Denkendorf, Deutschland"

    temp_gdf = lade_temperatur_layer(
        bounds=bounds,
        place=place,
        year=2024,
        month=8,
        target_crs="EPSG:3857",
        grid_size=20
    )

    if temp_gdf is not None:
        print(f"\n🎉 Erfolgreich!")
        print(f"   Datenpunkte:      {len(temp_gdf):,}")
        print(f"   Min Temperatur:   {temp_gdf['temperature'].min():.2f}°C")
        print(f"   Max Temperatur:   {temp_gdf['temperature'].max():.2f}°C")
        print(f"   Durchschnitt:     {temp_gdf['temperature'].mean():.2f}°C")
        print(f"   Hotspots (>30°C): {(temp_gdf['temperature'] > 30).sum():,} Punkte")
        print(f"   Kühle (<25°C):    {(temp_gdf['temperature'] < 25).sum():,} Punkte")
    else:
        print("❌ Fehler")