"""Pobieranie danych (GDOŚ, Bank Danych o Lasach, OpenStreetMap, podkład GUGiK 1:10 000) do GeoPackage."""
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from osgeo import gdal, ogr

from warstwy import GDOS_LAYERS

gdal.UseExceptions()

UA = "qgis-map-builder/1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
OVERPASS = "https://overpass-api.de/api/interpreter"
GDOS_WFS = "https://sdi.gdos.gov.pl/wfs"
BDL_WFS = "https://mapserver.bdl.lasy.gov.pl/arcgis/services/WFS_BDL_mapa_turystyczna/MapServer/WFSServer"

# Wielkość jednego zapytania do Overpass w stopniach (ok. 40×40 km); większe obszary dzielone są na części
CHUNK_LAT, CHUNK_LON = 0.35, 0.55

ROUTE_PL = {"hiking": "pieszy", "foot": "pieszy", "bicycle": "rowerowy", "mtb": "rowerowy",
            "horse": "konny", "ski": "narciarski"}
COLOURS = {"red": "#d7191c", "czerwony": "#d7191c", "blue": "#1f5fd1", "niebieski": "#1f5fd1",
           "green": "#1a9641", "zielony": "#1a9641", "yellow": "#f2c200", "żółty": "#f2c200",
           "black": "#222222", "czarny": "#222222"}


def http(url, params=None, data=None, timeout=330):
    if params:
        url += "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    body = urllib.parse.urlencode({"data": data}).encode() if data else None
    delays = [15, 30, 60, 90, 120]
    for attempt in range(len(delays) + 1):
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            code = getattr(e, "code", None)
            if attempt == len(delays) or (code is not None and code not in (429, 500, 502, 503, 504)):
                raise
            print(f"    serwer niedostępny ({code or e}), ponawiam za {delays[attempt]} s…")
            time.sleep(delays[attempt])


# --- zapis do GeoPackage -----------------------------------------------------------------------

def _count(path, layer=None):
    ds = ogr.Open(path)
    if ds is None:
        return 0
    lyr = ds.GetLayerByName(layer) if layer else ds.GetLayer(0)
    return lyr.GetFeatureCount() if lyr else 0


def to_gpkg(gpkg, src, name, src_srs, clip, geom_type=None, sql=None, where=None, src_layer=None, config=None):
    """Dopisuje warstwę do GeoPackage w PL-1992, przyciętą do clip (w układzie źródła). Pomija puste."""
    if not os.path.exists(src) or _count(src, src_layer) == 0:
        return 0
    for k, v in (config or {}).items():
        gdal.SetConfigOption(k, v)
    # GDAL 3.5 nie ma parametru clipSrc w VectorTranslateOptions – przekazujemy go jak w ogr2ogr
    opts = dict(options=["-clipsrc"] + [str(v) for v in clip],
                format="GPKG", accessMode="update" if os.path.exists(gpkg) else None, layerName=name,
                srcSRS=src_srs, dstSRS="EPSG:2180", geometryType=geom_type,
                SQLStatement=sql, SQLDialect="sqlite" if sql else None, where=where,
                layers=[src_layer] if src_layer and not sql else None)
    gdal.VectorTranslate(gpkg, src, **{k: v for k, v in opts.items() if v is not None})
    for k in (config or {}):
        gdal.SetConfigOption(k, None)
    n = _count(gpkg, name)
    if n == 0:
        ds = ogr.Open(gpkg, 1)
        ds.DeleteLayer(name)
    return n


def write_geojson(path, feats, epsg=None):
    fc = {"type": "FeatureCollection", "features": feats}
    if epsg:
        fc["crs"] = {"type": "name", "properties": {"name": f"urn:ogc:def:crs:EPSG::{epsg}"}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)


# --- GDOŚ ----------------------------------------------------------------------------------------

def pobierz_gdos(keys, box, raw, gpkg):
    for key in keys:
        feats = []
        for typename in GDOS_LAYERS[key]:
            # WFS 1.1.0 z SRSNAME=EPSG:2180 zwraca współrzędne w kolejności E,N
            data = json.loads(http(GDOS_WFS, {
                "SERVICE": "WFS", "VERSION": "1.1.0", "REQUEST": "GetFeature", "TYPENAME": typename,
                "SRSNAME": "EPSG:2180", "BBOX": f"{box[0]},{box[1]},{box[2]},{box[3]},EPSG:2180",
                "OUTPUTFORMAT": "application/json"}))
            sub = {"GDOS:SpecjalneObszaryOchrony": "siedliskowy", "GDOS:ObszarySpecjalnejOchrony": "ptasi"}.get(typename)
            for f in data["features"]:
                nazwa = f["properties"].get("nazwa") or ""
                f["properties"] = {
                    "nazwa": nazwa,
                    "typ": "otulina" if nazwa.lower().rstrip().endswith("otulina") else "obszar",
                    "rodzaj": sub or key,
                }
                feats.append(f)
        src = os.path.join(raw, f"gdos_{key}.geojson")
        write_geojson(src, feats, 2180)
        n = to_gpkg(gpkg, src, f"ochrona_{key}", "EPSG:2180", box, "PROMOTE_TO_MULTI")
        print(f"    {key}: {n}")


# --- Bank Danych o Lasach ----------------------------------------------------------------------

BDL = {
    # opcja: (warstwa BDL, warstwa GPKG, SQL)
    "zanocuj": ("Obszar_programu_Zanocuj_w_lesie", "zanocuj_w_lesie",
                "SELECT geometry, nzw_ob AS nazwa, link, round(st_area_shape_/10000,1) AS pow_ha FROM src"),
    "szlaki": ("Szlaki_turystyczne", "szlaki_lp",
               "SELECT geometry, nzw_ob AS nazwa, tur_line_cd AS rodzaj FROM src"),
    "sciezki_dydaktyczne": ("Ścieżki_dydaktyczne", "sciezki_dydaktyczne",
                            "SELECT geometry, replace(nzw_ob, '\\\"', '\"') AS nazwa FROM src"),
    "baza_lp": ("Kubaturowa_baza_noclegowa", "baza_noclegowa_lp",
                "SELECT geometry, nzw_ob AS nazwa, tur_sleep_pnt_cd AS rodzaj FROM src"),
}


def pobierz_bdl(keys, ll, raw, gpkg):
    s, w, n, e = ll
    for key in keys:
        layer, name, sql = BDL[key]
        # WFS 2.0.0 z BBOX w EPSG:4326 wymaga kolejności szer.,dł.
        data = http(BDL_WFS, {
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
            "TYPENAMES": f"WFS_BDL_mapa_turystyczna:{layer}",
            "BBOX": f"{s},{w},{n},{e},urn:ogc:def:crs:EPSG::4326", "OUTPUTFORMAT": "GEOJSON"})
        src = os.path.join(raw, "src.geojson")
        with open(src, "wb") as f:
            f.write(data)
        cnt = to_gpkg(gpkg, src, name, "EPSG:4326", (w, s, e, n), "PROMOTE_TO_MULTI" if key != "baza_lp" else None,
                      sql=sql)
        os.replace(src, os.path.join(raw, f"bdl_{name}.geojson"))
        print(f"    {key}: {cnt}")


# Wydzielenia są udostępniane osobno dla każdej regionalnej dyrekcji (RDLP)
BDL_DRZEWOSTANY_WFS = "https://wfs.bdl.lasy.gov.pl/geoserver/BDL/ows"
RDLP_WYDZIELENIA = [f"BDL:RDLP_{r}_wydzielenia" for r in (
    "Białystok", "Gdańsk", "Katowice", "Kraków", "Krosno", "Lublin", "Łódź", "Olsztyn", "Piła", "Poznań", "Radom",
    "Szczecin", "Szczecinek", "Toruń", "Warszawa", "Wrocław", "Zielona_Góra")]
GATUNKI = ("SO", "ŚW", "JD", "MD", "DB", "BK", "BRZ", "OL", "GB", "JS", "KL")


def pobierz_drzewostany(ll, box, raw, gpkg):
    s, w, n, e = ll
    q = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "OUTPUTFORMAT": "application/json",
         "BBOX": f"{s},{w},{n},{e},urn:ogc:def:crs:EPSG::4326"}
    regiony = {f["properties"]["region_name"] for f in json.loads(http(
        BDL_DRZEWOSTANY_WFS, {**q, "TYPENAMES": "BDL:RDLP", "PROPERTYNAME": "region_name"}))["features"]}
    feats = []
    for typename in RDLP_WYDZIELENIA:
        if typename[9:-12].replace("_", " ").upper() in regiony:
            feats += json.loads(http(BDL_DRZEWOSTANY_WFS, {
                **q, "TYPENAMES": typename, "PROPERTYNAME": "geom,area_type,species_cd"}))["features"]
    src = os.path.join(raw, "bdl_drzewostany.geojson")
    write_geojson(src, feats, 2180)
    # kod gatunku bez odmiany (DB.S, DB.C → DB; OL.S → OL), klon i jawor razem, rzadkie gatunki jako „inne”
    rodzaj = "CASE WHEN instr(species_cd, '.') > 0 THEN substr(species_cd, 1, instr(species_cd, '.') - 1) " \
             "ELSE species_cd END"
    gatunki = ", ".join(f"'{g}'" for g in GATUNKI)
    sql = (f"SELECT geometry, species_cd AS kod, CASE WHEN {rodzaj} = 'JW' THEN 'KL' "
           f"WHEN {rodzaj} IN ({gatunki}) THEN {rodzaj} ELSE 'inne' END AS gatunek "
           "FROM bdl_drzewostany WHERE area_type = 'D-STAN' AND species_cd IS NOT NULL")
    n = to_gpkg(gpkg, src, "drzewostany", "EPSG:2180", box, "PROMOTE_TO_MULTI", sql=sql)
    print(f"    drzewostany: {n} wydzieleń ({', '.join(r.title() for r in sorted(regiony)) or 'brak lasów LP'})")


# --- OpenStreetMap -------------------------------------------------------------------------------

POI_QUERIES = {
    "biwaki": ['nwr["tourism"="camp_site"]', 'nwr["amenity"="shelter"]', 'node["leisure"="firepit"]',
               'nwr["tourism"="wilderness_hut"]', 'nwr["tourism"="picnic_site"]'],
    "widokowe": ['node["tourism"="viewpoint"]', 'nwr["man_made"="tower"]["tower:type"="observation"]'],
    "stacje": ['node["railway"~"^(station|halt)$"]'],
    "sklepy": ['nwr["shop"~"^(convenience|supermarket|general|bakery)$"]'],
    "zrodla": ['node["natural"="spring"]', 'node["amenity"="drinking_water"]',
               'node["man_made"~"^(water_well|water_tap)$"]', 'node["drinking_water"="yes"]'],
}


def classify_poi(t):
    if t.get("natural") == "spring":
        return "zrodla", "źródło"
    if t.get("amenity") == "drinking_water" or t.get("man_made") == "water_tap" or (
            t.get("drinking_water") == "yes" and not t.get("man_made") == "water_well"):
        return "zrodla", "woda pitna"
    if t.get("man_made") == "water_well":
        return "zrodla", "studnia"
    if t.get("tourism") == "camp_site":
        return "biwaki", "pole biwakowe"
    if t.get("tourism") == "wilderness_hut":
        return "biwaki", "schron"
    if t.get("amenity") == "shelter":
        return "biwaki", "wiata"
    if t.get("leisure") == "firepit":
        return "biwaki", "miejsce na ognisko"
    if t.get("tourism") == "picnic_site":
        return "biwaki", "miejsce odpoczynku"
    if t.get("tourism") == "viewpoint":
        return "widokowe", "punkt widokowy"
    if t.get("man_made") == "tower":
        return "widokowe", "wieża widokowa"
    if t.get("railway") in ("station", "halt"):
        return "stacje", "stacja" if t["railway"] == "station" else "przystanek"
    if t.get("shop"):
        return "sklepy", "sklep"
    return None, None


def colour_of(t):
    raw = (t.get("colour") or t.get("osmc:symbol", "").split(":")[0]).strip().lower()
    if raw in COLOURS:
        return COLOURS[raw]
    if raw.startswith("#") and len(raw) in (4, 7):
        return raw
    return "#666666"


def chunks(ll):
    s, w, n, e = ll
    ny, nx = max(1, math.ceil((n - s) / CHUNK_LAT)), max(1, math.ceil((e - w) / CHUNK_LON))
    dy, dx = (n - s) / ny, (e - w) / nx
    return [(s + i * dy, w + j * dx, s + (i + 1) * dy, w + (j + 1) * dx) for i in range(ny) for j in range(nx)]


def _segments(geometry):
    """Geometria z 'out geom(bbox)' ma null w miejscu punktów poza ramką – dzielimy ją na odcinki."""
    segs, cur = [], []
    for p in geometry:
        if p is None:
            if len(cur) > 1:
                segs.append(cur)
            cur = []
        else:
            cur.append([p["lon"], p["lat"]])
    if len(cur) > 1:
        segs.append(cur)
    return segs


def _json_query(b, keys):
    parts = []
    if "szlaki" in keys:
        parts.append(f'relation["type"="route"]["route"~"^(hiking|foot|bicycle|horse|mtb|ski)$"]({b});out geom({b});')
    ways = []
    if "drogi_lesne" in keys:
        ways.append(f'way["highway"~"^(path|footway|track|cycleway|bridleway|steps)$"]({b});')
    if "wody" in keys:
        ways.append(f'way["waterway"~"^(river|stream|canal|ditch|drain)$"]({b});')
    if ways:
        parts.append("(" + "".join(ways) + ");out geom;")
    pois = [f"{q}({b});" for k in keys if k in POI_QUERIES for q in POI_QUERIES[k]]
    if pois:
        parts.append("(" + "".join(pois) + ");out center tags;")
    return "[out:json][timeout:300];" + "".join(parts) if parts else None


def _water_query(b):
    return ("[out:xml][timeout:300];("
            f'way["natural"="water"]({b});relation["natural"="water"]({b});'
            f'way["landuse"~"^(reservoir|basin)$"]({b});way["waterway"="riverbank"]({b});'
            ");(._;>;);out body;")


def pobierz_osm(keys, ll, raw, gpkg):
    routes, ways, pois = {}, {}, {}
    parts = chunks(ll)
    water_files = []
    for i, (s, w, n, e) in enumerate(parts, 1):
        b = f"{s:.5f},{w:.5f},{n:.5f},{e:.5f}"
        print(f"    OpenStreetMap: część {i}/{len(parts)}")
        q = _json_query(b, keys)
        if q:
            for el in json.loads(http(OVERPASS, data=q))["elements"]:
                t = el.get("tags", {})
                if el["type"] == "relation" and t.get("type") == "route":
                    r = routes.setdefault(el["id"], {"tags": t, "lines": []})
                    for m in el.get("members", []):
                        if m["type"] == "way" and m.get("geometry"):
                            r["lines"] += _segments(m["geometry"])
                elif el["type"] == "way" and el.get("geometry") and ("highway" in t or "waterway" in t):
                    ways[el["id"]] = el
                else:
                    lat = el.get("lat", el.get("center", {}).get("lat"))
                    lon = el.get("lon", el.get("center", {}).get("lon"))
                    if lat is not None:
                        pois[(el["type"], el["id"])] = (t, lat, lon)
        if "wody" in keys:
            path = os.path.join(raw, f"osm_wody_{i}.osm")
            with open(path, "wb") as f:
                f.write(http(OVERPASS, data=_water_query(b)))
            water_files.append(path)
        if i < len(parts):
            time.sleep(3)

    clip = (ll[1], ll[0], ll[3], ll[2])
    out = {}
    if "szlaki" in keys:
        feats = []
        for rid, r in routes.items():
            t = r["tags"]
            if not r["lines"]:
                continue
            marked = bool(t.get("colour") or t.get("osmc:symbol"))
            feats.append({"type": "Feature", "geometry": {"type": "MultiLineString", "coordinates": r["lines"]},
                          "properties": {"osm_id": rid, "rodzaj": ROUTE_PL.get(t.get("route"), t.get("route")),
                                         "nazwa": t.get("name"), "ref": t.get("ref"), "kolor": colour_of(t),
                                         "oznakowany": int(marked)}})
        src = os.path.join(raw, "osm_szlaki.geojson")
        write_geojson(src, feats)
        out["szlaki_osm"] = to_gpkg(gpkg, src, "szlaki_osm", "EPSG:4326", clip, "MULTILINESTRING")

    for key, tag, name, fields in (("drogi_lesne", "highway", "drogi_lesne_osm", ("highway", "name")),
                                   ("wody", "waterway", "cieki_osm", ("waterway", "name"))):
        if key not in keys:
            continue
        feats = [{"type": "Feature",
                  "geometry": {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in el["geometry"]]},
                  "properties": {"osm_id": el["id"], **{f: el["tags"].get(f) for f in fields}}}
                 for el in ways.values() if tag in el["tags"]]
        src = os.path.join(raw, f"{name}.geojson")
        write_geojson(src, feats)
        out[name] = to_gpkg(gpkg, src, name, "EPSG:4326", clip, "MULTILINESTRING")

    by_cat = {}
    for (typ, oid), (t, lat, lon) in pois.items():
        cat, rodzaj = classify_poi(t)
        if cat in keys:
            by_cat.setdefault(cat, []).append({
                "type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {"osm_id": f"{typ}/{oid}", "rodzaj": rodzaj, "nazwa": t.get("name")}})
    for cat in ("biwaki", "widokowe", "stacje", "sklepy", "zrodla"):
        if cat in keys:
            src = os.path.join(raw, f"osm_{cat}.geojson")
            write_geojson(src, by_cat.get(cat, []))
            out[f"poi_{cat}"] = to_gpkg(gpkg, src, f"poi_{cat}", "EPSG:4326", clip)

    if water_files:
        tmp = os.path.join(raw, "wody_tmp.gpkg")
        if os.path.exists(tmp):
            os.remove(tmp)
        cfg = {"OSM_USE_CUSTOM_INDEXING": "NO"}  # Overpass nie sortuje elementów po id
        for path in water_files:
            gdal.SetConfigOption("OSM_USE_CUSTOM_INDEXING", "NO")
            gdal.VectorTranslate(tmp, path, format="GPKG", accessMode="append" if os.path.exists(tmp) else None,
                                 layers=["multipolygons"], layerName="wody",
                                 where="\"natural\" = 'water' OR landuse IN ('reservoir','basin') OR other_tags LIKE '%\"waterway\"=>\"riverbank\"%'",
                                 selectFields=["osm_id", "osm_way_id", "name"], geometryType="MULTIPOLYGON")
            gdal.SetConfigOption("OSM_USE_CUSTOM_INDEXING", None)
        out["wody_osm"] = to_gpkg(
            gpkg, tmp, "wody_osm", "EPSG:4326", clip, "MULTIPOLYGON", config=cfg,
            sql="SELECT * FROM wody GROUP BY coalesce(osm_id, '') || '/' || coalesce(osm_way_id, '')")
    for name, n in out.items():
        print(f"    {name}: {n}")


# --- podkład 1:10 000 ----------------------------------------------------------------------------

TILE_M = 512 * 2.645838625  # bok kafla poziomu EPSG:2180:9 w metrach


def szacuj_10k(box):
    tiles = math.ceil((box[2] - box[0]) / TILE_M + 1) * math.ceil((box[3] - box[1]) / TILE_M + 1)
    km2 = (box[2] - box[0]) * (box[3] - box[1]) / 1e6
    # z pobrania dla Kozienic: ok. 1000 kafli w 76 s, 134 MB na 1880 km²
    return tiles, km2 * 0.072, tiles / 1000 * 1.4


def pobierz_10k(box, out):
    def progress(frac, _msg, _data):
        pct = int(frac * 100)
        if pct % 10 == 0 and progress.last != pct:
            progress.last = pct
            print(f"    podkład 1:10 000: {pct}%")
        return 1
    progress.last = -1
    tmp = out + ".tmp.tif"
    gdal.Translate(tmp, os.path.join(HERE, "topo_10k_wms.xml"), projWin=[box[0], box[3], box[2], box[1]],
                   creationOptions=["TILED=YES", "COMPRESS=JPEG", "JPEG_QUALITY=90", "PHOTOMETRIC=YCBCR",
                                    "BIGTIFF=IF_SAFER"], callback=progress)
    ds = gdal.Open(tmp, gdal.GA_Update)
    gdal.SetConfigOption("COMPRESS_OVERVIEW", "JPEG")
    gdal.SetConfigOption("PHOTOMETRIC_OVERVIEW", "YCBCR")
    ds.BuildOverviews("AVERAGE", [2, 4, 8, 16, 32])
    ds = None
    os.replace(tmp, out)
