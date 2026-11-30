"""Pobieranie danych (GDOŚ, Bank Danych o Lasach, OpenStreetMap, podkłady GUGiK w kaflach) do magazynu.

Każdy obiekt dostaje zrodlo_id ze źródła: ponowne pobranie tego samego obiektu (np. z sąsiedniego kwadratu)
zastępuje go zamiast dublować. Obiekty nie są przycinane – w mozaice przycięte wielokąty miałyby sztuczne krawędzie.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from osgeo import gdal, ogr

from warstwy import GDOS_LAYERS

gdal.UseExceptions()

UA = "qgis-map-builder/1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
OVERPASS = "https://overpass-api.de/api/interpreter"
GDOS_WFS = "https://sdi.gdos.gov.pl/wfs"
BDL_WFS = "https://mapserver.bdl.lasy.gov.pl/arcgis/services/WFS_BDL_mapa_turystyczna/MapServer/WFSServer"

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


def to_gpkg(gpkg, src, name, src_srs, geom_type=None, sql=None, src_layer=None, config=None):
    """Wstawia obiekty ze źródła do warstwy GeoPackage w PL-1992, zastępując te o tym samym zrodlo_id.
    Zwraca liczbę wstawionych obiektów."""
    if not os.path.exists(src) or _count(src, src_layer) == 0:
        return 0
    stage = os.path.join(os.path.dirname(src), "etap.gpkg")
    if os.path.exists(stage):
        os.remove(stage)
    for k, v in (config or {}).items():
        gdal.SetConfigOption(k, v)
    opts = dict(format="GPKG", layerName=name, srcSRS=src_srs, dstSRS="EPSG:2180", geometryType=geom_type,
                SQLStatement=sql, SQLDialect="sqlite" if sql else None,
                layers=[src_layer] if src_layer and not sql else None)
    gdal.VectorTranslate(stage, src, **{k: v for k, v in opts.items() if v is not None})
    for k in (config or {}):
        gdal.SetConfigOption(k, None)
    ds = ogr.Open(stage)
    lyr = ds.GetLayerByName(name)
    ids = [f.GetField("zrodlo_id") for f in lyr] if lyr else []
    lyr = ds = None
    if not ids:
        return 0
    # GDAL 3.5 nie ma -upsert: najpierw usuwamy stare wersje obiektów, potem dopisujemy nowe
    ds = ogr.Open(gpkg, 1) if os.path.exists(gpkg) else None
    if ds is not None and ds.GetLayerByName(name):
        ds.StartTransaction()
        for i in range(0, len(ids), 500):
            quoted = ",".join("'" + str(v).replace("'", "''") + "'" for v in ids[i:i + 500])
            ds.ExecuteSQL(f'DELETE FROM "{name}" WHERE zrodlo_id IN ({quoted})')
        ds.CommitTransaction()
    ds = None
    gdal.VectorTranslate(gpkg, stage, format="GPKG", accessMode="append" if os.path.exists(gpkg) else None,
                         layerName=name, layers=[name])
    ds = ogr.Open(gpkg, 1)
    ds.ExecuteSQL(f'CREATE INDEX IF NOT EXISTS "{name}_zrodlo_id" ON "{name}" (zrodlo_id)')
    ds = None
    return len(ids)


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
                # identyfikator obiektu w WFS zmienia się między zapytaniami, gid jest stały
                f["properties"] = {
                    "zrodlo_id": f"{typename}:{f['properties']['gid']}",
                    "nazwa": nazwa,
                    "typ": "otulina" if nazwa.lower().rstrip().endswith("otulina") else "obszar",
                    "rodzaj": sub or key,
                }
                feats.append(f)
        src = os.path.join(raw, f"gdos_{key}.geojson")
        write_geojson(src, feats, 2180)
        n = to_gpkg(gpkg, src, f"ochrona_{key}", "EPSG:2180", "PROMOTE_TO_MULTI")
        print(f"    {key}: {n}")


# --- Bank Danych o Lasach ----------------------------------------------------------------------

BDL = {
    # opcja: (warstwa BDL, warstwa GPKG, SQL)
    "zanocuj": ("Obszar_programu_Zanocuj_w_lesie", "zanocuj_w_lesie",
                "SELECT geometry, GmlID AS zrodlo_id, nzw_ob AS nazwa, link, "
                "round(st_area_shape_/10000,1) AS pow_ha FROM src"),
    "szlaki": ("Szlaki_turystyczne", "szlaki_lp",
               "SELECT geometry, GmlID AS zrodlo_id, nzw_ob AS nazwa, tur_line_cd AS rodzaj FROM src"),
    "sciezki_dydaktyczne": ("Ścieżki_dydaktyczne", "sciezki_dydaktyczne",
                            "SELECT geometry, GmlID AS zrodlo_id, replace(nzw_ob, '\\\"', '\"') AS nazwa FROM src"),
    "baza_lp": ("Kubaturowa_baza_noclegowa", "baza_noclegowa_lp",
                "SELECT geometry, GmlID AS zrodlo_id, nzw_ob AS nazwa, tur_sleep_pnt_cd AS rodzaj FROM src"),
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
        cnt = to_gpkg(gpkg, src, name, "EPSG:4326", "PROMOTE_TO_MULTI" if key != "baza_lp" else None, sql=sql)
        os.remove(src)
        print(f"    {key}: {cnt}")


# Wydzielenia są udostępniane osobno dla każdej regionalnej dyrekcji (RDLP)
BDL_DRZEWOSTANY_WFS = "https://wfs.bdl.lasy.gov.pl/geoserver/BDL/ows"
RDLP_WYDZIELENIA = [f"BDL:RDLP_{r}_wydzielenia" for r in (
    "Białystok", "Gdańsk", "Katowice", "Kraków", "Krosno", "Lublin", "Łódź", "Olsztyn", "Piła", "Poznań", "Radom",
    "Szczecin", "Szczecinek", "Toruń", "Warszawa", "Wrocław", "Zielona_Góra")]
GATUNKI = ("SO", "ŚW", "JD", "MD", "DB", "BK", "BRZ", "OL", "GB", "JS", "KL")


def pobierz_drzewostany(ll, raw, gpkg):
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
    # a_i_num nie jest unikalny (wydzielenie bywa kilkoma wielokątami); identyfikator obiektu GeoServera jest
    for f in feats:
        f["properties"]["wfs_id"] = f["id"]
    src = os.path.join(raw, "bdl_drzewostany.geojson")
    write_geojson(src, feats, 2180)
    # kod gatunku bez odmiany (DB.S, DB.C → DB; OL.S → OL), klon i jawor razem, rzadkie gatunki jako „inne”
    rodzaj = "CASE WHEN instr(species_cd, '.') > 0 THEN substr(species_cd, 1, instr(species_cd, '.') - 1) " \
             "ELSE species_cd END"
    gatunki = ", ".join(f"'{g}'" for g in GATUNKI)
    sql = (f"SELECT geometry, wfs_id AS zrodlo_id, species_cd AS kod, "
           f"CASE WHEN {rodzaj} = 'JW' THEN 'KL' WHEN {rodzaj} IN ({gatunki}) THEN {rodzaj} ELSE 'inne' END "
           "AS gatunek FROM bdl_drzewostany WHERE area_type = 'D-STAN' AND species_cd IS NOT NULL")
    n = to_gpkg(gpkg, src, "drzewostany", "EPSG:2180", "PROMOTE_TO_MULTI", sql=sql)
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
DROGI = ("path", "footway", "track", "cycleway", "bridleway", "steps")
ULICE = ("motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
         "pedestrian", "service")
CIEKI = ("river", "stream", "canal", "ditch", "drain")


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


def _json_query(b, keys):
    parts = []
    if "szlaki" in keys:
        # odcinki dróg szlaku w pełnej geometrii: przycięta geometria relacji nie łączyłaby się z sąsiednim kwadratem
        parts.append(f'relation["type"="route"]["route"~"^(hiking|foot|bicycle|horse|mtb|ski)$"]({b})->.r;'
                     f'.r out body;way(r.r)({b});out geom;')
    ways = []
    if "drogi_lesne" in keys:
        ways.append(f'way["highway"~"^({"|".join(DROGI)})$"]({b});')
    if "ulice" in keys:
        ways.append(f'way["highway"~"^({"|".join(ULICE)})$"]["name"]({b});')
    if "wody" in keys:
        ways.append(f'way["waterway"~"^({"|".join(CIEKI)})$"]({b});')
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


def _line(el):
    return {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in el["geometry"]]}


def pobierz_osm(keys, ll, raw, gpkg):
    """Jedno zapytanie do Overpass dla prostokąta ll (płd., zach., płn., wsch.)."""
    s, w, n, e = ll
    b = f"{s:.5f},{w:.5f},{n:.5f},{e:.5f}"
    routes, ways, pois = {}, {}, {}
    q = _json_query(b, keys)
    if q:
        for el in json.loads(http(OVERPASS, data=q))["elements"]:
            t = el.get("tags", {})
            if el["type"] == "relation" and t.get("type") == "route":
                routes[el["id"]] = el
            elif el["type"] == "way" and el.get("geometry"):
                ways[el["id"]] = el
            else:
                lat = el.get("lat", el.get("center", {}).get("lat"))
                lon = el.get("lon", el.get("center", {}).get("lon"))
                if lat is not None:
                    pois[(el["type"], el["id"])] = (t, lat, lon)

    out = {}
    if "szlaki" in keys:
        feats, seen = [], set()
        for rid, rel in routes.items():
            t = rel["tags"]
            marked = bool(t.get("colour") or t.get("osmc:symbol"))
            props = {"osm_id": rid, "rodzaj": ROUTE_PL.get(t.get("route"), t.get("route")), "nazwa": t.get("name"),
                     "ref": t.get("ref"), "kolor": colour_of(t), "oznakowany": int(marked)}
            for m in rel.get("members", []):
                sid = f"{rid}/{m['ref']}"
                if m["type"] == "way" and m["ref"] in ways and sid not in seen:
                    seen.add(sid)
                    feats.append({"type": "Feature", "geometry": _line(ways[m["ref"]]),
                                  "properties": {"zrodlo_id": sid, **props}})
        src = os.path.join(raw, "osm_szlaki.geojson")
        write_geojson(src, feats)
        out["szlaki_osm"] = to_gpkg(gpkg, src, "szlaki_osm", "EPSG:4326", "MULTILINESTRING")

    # odcinki szlaków też są drogami i ciekami – do warstw trafiają tylko pasujące do zapytań o drogi i cieki
    for key, tag, values, name, fields in (("drogi_lesne", "highway", DROGI, "drogi_lesne_osm", ("highway", "name")),
                                           ("ulice", "highway", ULICE, "ulice_osm", ("highway", "name")),
                                           ("wody", "waterway", CIEKI, "cieki_osm", ("waterway", "name"))):
        if key not in keys:
            continue
        feats = [{"type": "Feature", "geometry": _line(el),
                  "properties": {"zrodlo_id": str(el["id"]), "osm_id": el["id"],
                                 **{f: el["tags"].get(f) for f in fields}}}
                 for el in ways.values() if el.get("tags", {}).get(tag) in values
                 and (key != "ulice" or el["tags"].get("name"))]
        src = os.path.join(raw, f"{name}.geojson")
        write_geojson(src, feats)
        out[name] = to_gpkg(gpkg, src, name, "EPSG:4326", "MULTILINESTRING")

    by_cat = {}
    for (typ, oid), (t, lat, lon) in pois.items():
        cat, rodzaj = classify_poi(t)
        if cat in keys:
            by_cat.setdefault(cat, []).append({
                "type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {"zrodlo_id": f"{typ}/{oid}", "osm_id": f"{typ}/{oid}", "rodzaj": rodzaj,
                               "nazwa": t.get("name")}})
    for cat in ("biwaki", "widokowe", "stacje", "sklepy", "zrodla"):
        if cat in keys:
            src = os.path.join(raw, f"osm_{cat}.geojson")
            write_geojson(src, by_cat.get(cat, []))
            out[f"poi_{cat}"] = to_gpkg(gpkg, src, f"poi_{cat}", "EPSG:4326")

    if "wody" in keys:
        path = os.path.join(raw, "osm_wody.osm")
        with open(path, "wb") as f:
            f.write(http(OVERPASS, data=_water_query(b)))
        tmp = os.path.join(raw, "wody_tmp.gpkg")
        if os.path.exists(tmp):
            os.remove(tmp)
        cfg = {"OSM_USE_CUSTOM_INDEXING": "NO"}  # Overpass nie sortuje elementów po id
        gdal.SetConfigOption("OSM_USE_CUSTOM_INDEXING", "NO")
        gdal.VectorTranslate(tmp, path, format="GPKG", layers=["multipolygons"], layerName="wody",
                             where="\"natural\" = 'water' OR landuse IN ('reservoir','basin') OR other_tags LIKE '%\"waterway\"=>\"riverbank\"%'",
                             selectFields=["osm_id", "osm_way_id", "name"], geometryType="MULTIPOLYGON")
        gdal.SetConfigOption("OSM_USE_CUSTOM_INDEXING", None)
        out["wody_osm"] = to_gpkg(
            gpkg, tmp, "wody_osm", "EPSG:4326", "MULTIPOLYGON", config=cfg,
            sql="SELECT *, coalesce(osm_id, '') || '/' || coalesce(osm_way_id, '') AS zrodlo_id FROM wody "
                "GROUP BY zrodlo_id")
    for name, cnt in out.items():
        print(f"    {name}: {cnt}")


# --- podkłady w kaflach magazynu ----------------------------------------------------------------

TILE_M = 512 * 2.645838625  # bok kafla poziomu EPSG:2180:9 mapy topograficznej w metrach


def pobierz_kafel(wms, box, out, jakosc, piramidy):
    """Kafel magazynu: prostokąt box (wyrównany do siatki pikseli źródła) z definicji GDAL WMS jako GeoTIFF
    z piramidami."""
    tmp = out + ".tmp.tif"
    delays = [10, 30, 60]
    for attempt in range(len(delays) + 1):
        try:
            gdal.Translate(tmp, os.path.join(HERE, wms), projWin=[box[0], box[3], box[2], box[1]],
                           creationOptions=["TILED=YES", "COMPRESS=JPEG", f"JPEG_QUALITY={jakosc}",
                                            "PHOTOMETRIC=YCBCR", "BIGTIFF=IF_SAFER"])
            break
        except RuntimeError as e:
            # serwer GUGiK co jakiś czas zrywa połączenia TLS przy wielu kaflach naraz
            if attempt == len(delays):
                raise
            print(f"    serwer niedostępny ({str(e).splitlines()[0][:120]}), ponawiam za {delays[attempt]} s…")
            time.sleep(delays[attempt])
    ds = gdal.Open(tmp, gdal.GA_Update)
    gdal.SetConfigOption("COMPRESS_OVERVIEW", "JPEG")
    gdal.SetConfigOption("PHOTOMETRIC_OVERVIEW", "YCBCR")
    ds.BuildOverviews("AVERAGE", list(piramidy))
    ds = None
    os.replace(tmp, out)


# --- BDOT10k --------------------------------------------------------------------------------------

BDOT_WMS = "https://mapy.geoportal.gov.pl/wss/service/pub/guest/kompozycja_BDOT10k_WMS/MapServer/WMSServer"


def warstwy_bdot():
    """Nazwy warstw kompozycji BDOT10k w kolejności rysowania. Usługa nie ma jednej warstwy zbiorczej."""
    ns = {"w": "http://www.opengis.net/wms"}
    root = ET.fromstring(http(BDOT_WMS, {"SERVICE": "WMS", "REQUEST": "GetCapabilities"}, timeout=60))
    names = []

    def walk(lyr):
        kids = lyr.findall("w:Layer", ns)
        name = lyr.find("w:Name", ns)
        if not kids and name is not None:
            names.append(name.text)
        for k in kids:
            walk(k)

    walk(root.find("w:Capability/w:Layer", ns))
    return names
