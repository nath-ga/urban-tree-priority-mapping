# priority_visualizer.py

import os
import folium
import geopandas as gpd
from folium import plugins


# ----------------------------------------------------------------------
# Farbschema
# ----------------------------------------------------------------------
PRIORITY_COLORS = {
    'HOCH':    '#DC143C',   # Dunkelrot
    'MITTEL':  '#FF6B35',   # Orange-Rot
    'NIEDRIG': '#FFD60A',   # Gelb
    'GERING':  '#40916C',   # Dunkelgrün
}

PRIORITY_CONFIG = {
    'HOCH':    {'radius': 7, 'weight': 2, 'label': 'HOCH: Kritische Hotspots'},
    'MITTEL':  {'radius': 6, 'weight': 2, 'label': 'MITTEL: Warme Bereiche'},
    'NIEDRIG': {'radius': 5, 'weight': 2, 'label': 'NIEDRIG: Präventiv'},
    'GERING':  {'radius': 4, 'weight': 1, 'label': 'GERING: Normal'},
}


# ----------------------------------------------------------------------
# Clustering: Einzelpunkte → nummerierte Zonen
# ----------------------------------------------------------------------
def cluster_zu_zonen(priority_gdf, cluster_distance_m=40):
    """
    Gruppiert nahe beieinanderliegende Punkte zu Zonen.
    Methode: Buffer + Dissolve (nur geopandas/shapely – keine Extra-Abhängigkeit).

    Args:
        priority_gdf:       GeoDataFrame mit 'temperature' (beliebiges CRS)
        cluster_distance_m: max. Abstand für gleiche Zone (Meter)

    Returns:
        GeoDataFrame mit Spalten: zone_nr, lat, lon, n_zellen, temp_max, temp_mean
        nach temp_max absteigend nummeriert (Zone 1 = heißeste).
        None wenn keine Daten.
    """
    if priority_gdf is None or len(priority_gdf) == 0:
        return None

    # Metrisches CRS für korrekte Pufferabstände (UTM 32N = Süddeutschland)
    g = priority_gdf.to_crs('EPSG:25832').copy()
    centroids = g.geometry.centroid

    # Gepufferte Vereinigung → zusammenhängende Flächen = Zonen
    buffered = centroids.buffer(cluster_distance_m)
    merged = buffered.union_all()

    if merged.geom_type == 'Polygon':
        zone_polys = [merged]
    else:
        zone_polys = list(merged.geoms)

    zones = gpd.GeoDataFrame(geometry=zone_polys, crs='EPSG:25832')
    zones['_zidx'] = range(len(zones))

    # Punkte den Zonen zuordnen
    pts = gpd.GeoDataFrame(
        {'temperature': g['temperature'].values},
        geometry=list(centroids.values),
        crs='EPSG:25832'
    )
    joined = gpd.sjoin(pts, zones[['_zidx', 'geometry']], how='left', predicate='within')

    # Aggregation pro Zone
    agg = joined.groupby('_zidx').agg(
        n_zellen=('temperature', 'size'),
        temp_max=('temperature', 'max'),
        temp_mean=('temperature', 'mean'),
    ).reset_index()

    zones = zones.merge(agg, on='_zidx')

    # Nach Max-Temperatur absteigend nummerieren
    zones = zones.sort_values('temp_max', ascending=False).reset_index(drop=True)
    zones['zone_nr'] = range(1, len(zones) + 1)

    # Zentroide in WGS84 (lat/lon)
    cent_wgs = zones.geometry.centroid.to_crs('EPSG:4326') \
        if zones.crs == 'EPSG:4326' else \
        gpd.GeoSeries(zones.geometry.centroid, crs='EPSG:25832').to_crs('EPSG:4326')
    zones['lat'] = cent_wgs.y.values
    zones['lon'] = cent_wgs.x.values

    return zones[['zone_nr', 'lat', 'lon', 'n_zellen', 'temp_max', 'temp_mean']]


def export_zonen_liste(zones_gdf, csv_pfad):
    """Schreibt die Zonenliste als CSV – druckbar in Schwarzweiß, handytauglich."""
    if zones_gdf is None or len(zones_gdf) == 0:
        return

    out = zones_gdf.copy()
    out['temp_max'] = out['temp_max'].round(1)
    out['temp_mean'] = out['temp_mean'].round(1)
    out['lat'] = out['lat'].round(6)
    out['lon'] = out['lon'].round(6)
    out = out.rename(columns={
        'zone_nr':   'Zone',
        'lat':       'Breitengrad',
        'lon':       'Längengrad',
        'n_zellen':  'Anzahl_Zellen',
        'temp_max':  'Max_Temp_C',
        'temp_mean': 'Mittel_Temp_C',
    })
    os.makedirs(os.path.dirname(csv_pfad), exist_ok=True)
    out.to_csv(csv_pfad, index=False, encoding='utf-8')
    print(f"📋 Hotspot-Zonenliste gespeichert: {csv_pfad} ({len(out)} Zonen)")


# ----------------------------------------------------------------------
# Hauptkarte
# ----------------------------------------------------------------------
def create_priority_map(overlay_gdf, gebaeude_gdf=None, center=None,
                        dateipfad="output/baumplatz_prioritaeten_karte.html",
                        zonen_csv_pfad=None,
                        cluster_distance_m=40,
                        temperatur_pfad=None,
                        heatmap_max_punkte=30000):
    """
    Erstellt interaktive Folium-Karte mit ein-/ausschaltbaren Prioritäts-Layern
    und nummerierten Hotspot-Zonen für die Feldbegehung.

    Layer (über LayerControl oben rechts schaltbar):
        - Gebäude                    (an)
        - Temperatur-Heatmap         (aus) – zeigt ECHTE Hitze (volles Grid),
                                            inkl. nicht-pflanzbarer Flächen wie Parkplätze
        - Hotspot-Zonen nummeriert   (an)
        - HOCH / MITTEL / NIEDRIG / GERING Punkte (nur HOCH an)

    Args:
        temperatur_pfad:    Pfad zum vollen Temperatur-Grid (GeoJSON). Wenn gesetzt,
                            speist es die Heatmap – zeigt damit alle Hitzequellen,
                            nicht nur pflanzbare Flächen. Ohne: Fallback auf Overlay.
        heatmap_max_punkte: Max. Punkte für die Heatmap (Subsampling für Browser-Tempo)
        zonen_csv_pfad:     Pfad für CSV-Zonenliste (Standard: aus dateipfad abgeleitet)
        cluster_distance_m: Cluster-Abstand für Zonenbildung in Metern
    """

    # Kartenmittelpunkt
    if center is None:
        bounds = overlay_gdf.total_bounds
        center = [(bounds[1] + bounds[3]) / 2, (bounds[0] + bounds[2]) / 2]
    elif hasattr(center, 'latitude'):
        center = [center.latitude, center.longitude]
    elif len(center) == 2 and isinstance(center[0], (int, float)):
        center = list(center)

    m = folium.Map(location=center, zoom_start=14, tiles='OpenStreetMap')
    folium.TileLayer('CartoDB positron', name='Hell').add_to(m)
    folium.TileLayer('CartoDB dark_matter', name='Dunkel').add_to(m)

    # WGS84 für Anzeige
    overlay_wgs84 = overlay_gdf.to_crs('EPSG:4326') \
        if overlay_gdf.crs.to_string() != 'EPSG:4326' else overlay_gdf

    # --- Gebäude (an) ---
    if gebaeude_gdf is not None:
        geb = gebaeude_gdf.to_crs('EPSG:4326') \
            if gebaeude_gdf.crs.to_string() != 'EPSG:4326' else gebaeude_gdf
        geb_fg = folium.FeatureGroup(name="🏢 Gebäude", show=True)
        folium.GeoJson(
            geb.geometry,
            style_function=lambda x: {
                'color': '#666666', 'weight': 0.5,
                'fillOpacity': 0.3, 'fillColor': '#cccccc'
            },
            tooltip=folium.Tooltip("Gebäude")
        ).add_to(geb_fg)
        geb_fg.add_to(m)

    # --- Temperatur-Heatmap: ECHTE Hitze aus vollem Grid (aus) ---
    # Quelle: volles Temperatur-Grid (alle Flächen, inkl. nicht-pflanzbarer
    # Hitzequellen wie Parkplätze). Fällt auf Overlay zurück wenn kein Pfad.
    heat_source = None
    if temperatur_pfad and os.path.exists(temperatur_pfad):
        try:
            tg = gpd.read_file(temperatur_pfad)
            if tg.crs is None or tg.crs.to_string() != 'EPSG:4326':
                tg = tg.to_crs('EPSG:4326')
            heat_source = tg
            print(f"   🌡️ Heatmap aus vollem Grid: {len(tg):,} Punkte")
        except Exception as e:
            print(f"   ⚠️ Temperatur-Grid nicht ladbar ({e}), nutze Overlay")
    if heat_source is None:
        heat_source = overlay_wgs84

    if 'temperature' in heat_source.columns and len(heat_source) > 0:
        # Subsampling für Browser-Performance (20m-Punkte überlappen ohnehin stark)
        if len(heat_source) > heatmap_max_punkte:
            step = len(heat_source) // heatmap_max_punkte + 1
            heat_source = heat_source.iloc[::step]

        temps = heat_source['temperature'].values
        t_min, t_max = float(temps.min()), float(temps.max())
        spanne = (t_max - t_min) or 1.0  # Division durch 0 vermeiden

        # Gewicht auf 0–1 normieren → volle Farbskala wird genutzt
        heat_data = [
            [geom.centroid.y, geom.centroid.x, (t - t_min) / spanne]
            for geom, t in zip(heat_source.geometry, temps)
        ]

        if heat_data:
            heat_fg = folium.FeatureGroup(
                name=f"🌡️ Hitze-Heatmap ({t_min:.0f}–{t_max:.0f}°C)", show=False)
            plugins.HeatMap(
                heat_data, min_opacity=0.25, max_zoom=15, radius=25, blur=18,
                gradient={0.2: '#0066CC', 0.4: '#00CCCC', 0.6: '#CCCC00',
                          0.8: '#FF9900', 1.0: '#FF3300'}
            ).add_to(heat_fg)
            heat_fg.add_to(m)

    # --- Prioritäts-Punkte: ein Layer pro Stufe ---
    default_an = {'HOCH': True, 'MITTEL': False, 'NIEDRIG': False, 'GERING': False}

    for priority in ['HOCH', 'MITTEL', 'NIEDRIG', 'GERING']:
        pdata = overlay_wgs84[overlay_wgs84['prioritaet'] == priority]
        if len(pdata) == 0:
            continue

        cfg = PRIORITY_CONFIG[priority]
        color = PRIORITY_COLORS[priority]
        fg = folium.FeatureGroup(
            name=f"<span style='color:{color}'>●</span> {cfg['label']} ({len(pdata)})",
            show=default_an[priority]
        )

        for _, row in pdata.iterrows():
            c = row.geometry.centroid
            folium.CircleMarker(
                location=[c.y, c.x],
                radius=cfg['radius'],
                popup=folium.Popup(
                    f"<b style='color:{color}'>{priority}</b><br>"
                    f"Temperatur: {row['temperature']:.1f}°C",
                    max_width=200
                ),
                tooltip=f"{priority}: {row['temperature']:.1f}°C",
                color='white', weight=cfg['weight'],
                fillColor=color, fillOpacity=0.8, opacity=1.0
            ).add_to(fg)

        fg.add_to(m)

    # --- Nummerierte Hotspot-Zonen (an) ---
    zonen_csv_pfad = zonen_csv_pfad or dateipfad.replace('.html', '_hotspot_zonen.csv')
    hoch_punkte = overlay_gdf[overlay_gdf['prioritaet'] == 'HOCH']

    zones = cluster_zu_zonen(hoch_punkte, cluster_distance_m=cluster_distance_m)
    if zones is not None and len(zones) > 0:
        export_zonen_liste(zones, zonen_csv_pfad)

        zonen_fg = folium.FeatureGroup(
            name=f"🎯 Hotspot-Zonen nummeriert ({len(zones)})", show=True
        )
        for _, z in zones.iterrows():
            folium.Marker(
                location=[z['lat'], z['lon']],
                icon=folium.DivIcon(
                    icon_size=(30, 30), icon_anchor=(15, 15),
                    html=(
                        f"<div style='background:#DC143C;color:white;"
                        f"border:2px solid white;border-radius:50%;"
                        f"width:26px;height:26px;line-height:26px;"
                        f"text-align:center;font-weight:bold;font-size:13px;"
                        f"font-family:Arial;box-shadow:0 1px 3px rgba(0,0,0,0.5);'>"
                        f"{int(z['zone_nr'])}</div>"
                    )
                ),
                popup=folium.Popup(
                    f"<b>Zone {int(z['zone_nr'])}</b><br>"
                    f"Max: {z['temp_max']:.1f}°C<br>"
                    f"Mittel: {z['temp_mean']:.1f}°C<br>"
                    f"Zellen: {int(z['n_zellen'])}<br>"
                    f"Koord: {z['lat']:.5f}, {z['lon']:.5f}",
                    max_width=220
                ),
                tooltip=f"Zone {int(z['zone_nr'])} – {z['temp_max']:.1f}°C"
            ).add_to(zonen_fg)
        zonen_fg.add_to(m)

    # --- Legende ---
    legend_html = f'''
    <div style="position: fixed; top: 50px; left: 10px; width: 230px;
                background-color: rgba(255,255,255,0.95); border: 2px solid #333;
                border-radius: 5px; z-index: 9999; font-size: 13px; padding: 12px;
                box-shadow: 0 4px 8px rgba(0,0,0,0.3);">
    <h4 style="margin:0 0 10px 0; color:#2d5016;">🌳 Baumpflanzungs-Prioritäten</h4>
    <div style="line-height:1.4;">
        <p style="margin:4px 0;"><span style="color:{PRIORITY_COLORS['HOCH']};font-size:16px;">●</span> <strong>HOCH:</strong> Kritische Hotspots</p>
        <p style="margin:4px 0;"><span style="color:{PRIORITY_COLORS['MITTEL']};font-size:16px;">●</span> <strong>MITTEL:</strong> Warme Bereiche</p>
        <p style="margin:4px 0;"><span style="color:{PRIORITY_COLORS['NIEDRIG']};font-size:16px;">●</span> <strong>NIEDRIG:</strong> Präventiv</p>
        <p style="margin:4px 0;"><span style="color:{PRIORITY_COLORS['GERING']};font-size:16px;">●</span> <strong>GERING:</strong> Normal</p>
    </div>
    <hr style="margin:8px 0;">
    <small style="color:#666;">🎯 Rote Nummern = Hotspot-Zonen.<br>Layer rechts oben ein-/ausschalten.</small>
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))

    # --- Statistik-Box ---
    counts = overlay_gdf['prioritaet'].value_counts() if 'prioritaet' in overlay_gdf.columns else {}
    n_zonen = len(zones) if zones is not None else 0
    stats_html = f'''
    <div style="position: fixed; bottom: 20px; right: 20px; width: 210px;
                background-color: rgba(255,255,255,0.95); border: 2px solid #333;
                border-radius: 5px; z-index: 9999; font-size: 12px; padding: 10px;
                box-shadow: 0 4px 8px rgba(0,0,0,0.3);">
    <h4 style="margin:0 0 8px 0; color:#2d5016;">📊 Statistiken</h4>
    <div style="line-height:1.3;">
        <p style="margin:3px 0;"><strong>Gesamt:</strong> {len(overlay_gdf)} Flächen</p>
        <p style="margin:3px 0;"><strong>🎯 Hotspot-Zonen:</strong> {n_zonen}</p>
        <p style="margin:3px 0;"><strong>🔴 Hohe Priorität:</strong> {counts.get('HOCH', 0)}</p>
        <p style="margin:3px 0;"><strong>🟠 Mittlere Priorität:</strong> {counts.get('MITTEL', 0)}</p>
        <p style="margin:3px 0;"><strong>🟡 Niedrige Priorität:</strong> {counts.get('NIEDRIG', 0)}</p>
        {f'<p style="margin:3px 0;"><strong>Temp-Bereich:</strong> {overlay_gdf["temperature"].min():.1f}–{overlay_gdf["temperature"].max():.1f}°C</p>' if 'temperature' in overlay_gdf.columns else ''}
    </div>
    </div>
    '''
    m.get_root().html.add_child(folium.Element(stats_html))

    # LayerControl + Vollbild
    folium.LayerControl(collapsed=False, position='topright').add_to(m)
    plugins.Fullscreen(position='topleft').add_to(m)

    os.makedirs(os.path.dirname(dateipfad), exist_ok=True)
    m.save(dateipfad)

    print(f"🗺️ Interaktive Priority-Karte gespeichert: {dateipfad}")
    print(f"   → {len(overlay_gdf)} Flächen, {n_zonen} Hotspot-Zonen")
    print(f"   → Prioritäten: {dict(counts)}")
    return m


def load_gebaeude_for_visualization(place):
    """Lädt Gebäude-Daten für die Visualisierung (Hilfsfunktion)"""
    try:
        from modules.osm_loader import lade_osm_daten
        gebaeude, grenze, bounds = lade_osm_daten(place)
        return gebaeude
    except Exception as e:
        print(f"⚠️ Konnte Gebäude nicht laden: {e}")
        return None