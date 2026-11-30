"""Pobieranie danych (GDOŚ, Bank Danych o Lasach, OpenStreetMap, poziomice, podkłady GUGiK w kaflach) do magazynu.

Każdy obiekt dostaje zrodlo_id ze źródła: ponowne pobranie tego samego obiektu (np. z sąsiedniego kwadratu)
zastępuje go zamiast dublować. Obiekty nie są przycinane – w mozaice przycięte wielokąty miałyby sztuczne krawędzie.
"""
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import numpy
from osgeo import gdal, ogr, osr

import geo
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

# obiekt w rejestrze pomników przyrody -> rodzaj na mapie
POMNIKI = {"drzewo": "drzewo", "krzew": "drzewo", "skałka": "skała lub głaz", "głaz narzutowy": "skała lub głaz",
           "jaskinia": "skała lub głaz", "źródło": "źródło lub wodospad", "wywierzysko": "źródło lub wodospad",
           "wodospad": "źródło lub wodospad"}


def pobierz_pomniki_gdos(box, raw, gpkg):
    """Pomniki przyrody punktowe i powierzchniowe (te jako środek wielokąta) do jednej warstwy punktów."""
    feats = []
    for typename in ("GDOS:PomnikiPrzyrodyPunktowe", "GDOS:PomnikiPrzyrodyPowierzchniowe"):
        data = json.loads(http(GDOS_WFS, {
            "SERVICE": "WFS", "VERSION": "1.1.0", "REQUEST": "GetFeature", "TYPENAME": typename,
            "SRSNAME": "EPSG:2180", "BBOX": f"{box[0]},{box[1]},{box[2]},{box[3]},EPSG:2180",
            "OUTPUTFORMAT": "application/json"}))
        for f in data["features"]:
            if not f.get("geometry"):
                continue
            pt = ogr.CreateGeometryFromJson(json.dumps(f["geometry"])).PointOnSurface()
            p = f["properties"]
            feats.append({"type": "Feature", "geometry": json.loads(pt.ExportToJson()), "properties": {
                "zrodlo_id": f"{typename}:{p['gid']}", "nazwa": p.get("nazwa"), "obiekt": p.get("obiekt"),
                "rodzaj": POMNIKI.get(p.get("obiekt"), "inny")}})
    src = os.path.join(raw, "gdos_pomniki.geojson")
    write_geojson(src, feats, 2180)
    print(f"    pomniki przyrody: {to_gpkg(gpkg, src, 'pomniki_gdos', 'EPSG:2180', 'POINT')}")


def pobierz_gdos(keys, box, raw, gpkg):
    for key in keys:
        if key == "pomniki_gdos":
            pobierz_pomniki_gdos(box, raw, gpkg)
            continue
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
    "schroniska": ['nwr["tourism"="alpine_hut"]'],
    "widokowe": ['node["tourism"="viewpoint"]', 'nwr["man_made"="tower"]["tower:type"="observation"]'],
    "stacje": ['node["railway"~"^(station|halt)$"]'],
    "sklepy": ['nwr["shop"~"^(convenience|supermarket|general|bakery)$"]'],
    "zrodla": ['node["natural"="spring"]', 'node["amenity"="drinking_water"]',
               'node["man_made"~"^(water_well|water_tap)$"]', 'node["drinking_water"="yes"]'],
    "szczyty": ['node["natural"~"^(peak|volcano|hill|saddle)$"]', 'node["mountain_pass"="yes"]'],
    "skaly": ['node["natural"~"^(rock|stone|cave_entrance)$"]'],
    "miejscowosci": ['node["place"~"^(city|town|village|hamlet|isolated_dwelling)$"]'],
    "sakralne": ['nwr["amenity"="place_of_worship"]', 'node["historic"~"^(wayside_shrine|wayside_cross)$"]',
                 'node["man_made"="cross"]'],
    "zabytki": ['nwr["historic"~"^(castle|ruins|fort|archaeological_site)$"]'],
    "pomniki_osm": ['nwr["denotation"="natural_monument"]', 'nwr["protection_title"~"omnik przyrody"]'],
    "energetyka": ['nwr["man_made"~"^(mast|tower|chimney)$"]', 'node["generator:source"="wind"]'],
    "nazwy_terenowe": ['node["place"="locality"]["name"]', 'node["natural"~"^(valley|ridge)$"]["name"]'],
}
MIEJSCOWOSCI = {"city": "miasto", "town": "miasteczko", "village": "wieś", "hamlet": "przysiółek",
                "isolated_dwelling": "osada"}
KOLEJ = ("rail", "narrow_gauge", "preserved")
ZABUDOWA = ("residential", "farmyard", "industrial", "commercial", "retail")
SKALY = ("bare_rock", "rock", "scree", "shingle")
# admin_level granic: państwo, województwo, gmina
GRANICE = {2: "państwo", 4: "województwo", 7: "gmina"}
# drogi, na których most ma szerokie obramowanie
SZEROKIE = ("motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary",
            "secondary_link", "tertiary", "tertiary_link")
ENERGETYKA = ("line", "minor_line")
NAZWY_TERENOWE = ("valley", "ridge", "arete")
DROGI = ("path", "footway", "track", "cycleway", "bridleway", "steps")
ULICE = ("motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
         "pedestrian", "service")
CIEKI = ("river", "stream", "canal", "ditch", "drain")
# drogi publiczne; drogi leśne i ścieżki to osobna warstwa (DROGI), drogi dojazdowe do posesji pominięte
DROGI_PUBLICZNE = ("motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary",
                   "secondary_link", "tertiary", "tertiary_link", "unclassified", "residential", "living_street",
                   "road")


def classify_poi(t):
    """(kategoria, rodzaj) każdej pasującej kategorii (szczyt bywa też punktem widokowym); w kategorii liczy się
    pierwszy pasujący rodzaj."""
    if t.get("natural") == "spring":
        yield "zrodla", "źródło"
    if t.get("amenity") == "drinking_water" or t.get("man_made") == "water_tap" or (
            t.get("drinking_water") == "yes" and not t.get("man_made") == "water_well"):
        yield "zrodla", "woda pitna"
    if t.get("man_made") == "water_well":
        yield "zrodla", "studnia"
    if t.get("tourism") == "camp_site":
        yield "biwaki", "pole biwakowe"
    if t.get("tourism") == "wilderness_hut":
        yield "biwaki", "schron"
    if t.get("amenity") == "shelter":
        yield "biwaki", "wiata"
    if t.get("leisure") == "firepit":
        yield "biwaki", "miejsce na ognisko"
    if t.get("tourism") == "picnic_site":
        yield "biwaki", "miejsce odpoczynku"
    if t.get("tourism") == "viewpoint":
        yield "widokowe", "punkt widokowy"
    if t.get("man_made") == "tower":
        yield "widokowe", "wieża widokowa"
    if t.get("railway") in ("station", "halt"):
        yield "stacje", "stacja" if t["railway"] == "station" else "przystanek"
    if t.get("shop"):
        yield "sklepy", "sklep"
    if t.get("tourism") == "alpine_hut":
        yield "schroniska", "schronisko"
    if t.get("natural") == "saddle" or t.get("mountain_pass") == "yes":
        yield "szczyty", "przełęcz"
    if t.get("natural") in ("peak", "volcano", "hill"):
        yield "szczyty", "szczyt"
    if t.get("natural") == "cave_entrance":
        yield "skaly", "jaskinia"
    if t.get("natural") in ("rock", "stone"):
        yield "skaly", "skała"
    if t.get("place") in MIEJSCOWOSCI:
        yield "miejscowosci", MIEJSCOWOSCI[t["place"]]
    if t.get("amenity") == "place_of_worship":
        yield "sakralne", "kaplica" if "chapel" in (t.get("building"), t.get("place_of_worship")) else "kościół"
    if t.get("historic") == "wayside_shrine":
        yield "sakralne", "kapliczka"
    if t.get("historic") == "wayside_cross" or t.get("man_made") == "cross":
        yield "sakralne", "krzyż"
    if t.get("historic") == "castle":
        yield "zabytki", "zamek"
    if t.get("historic") in ("ruins", "fort"):
        yield "zabytki", "ruiny lub fort"
    if t.get("historic") == "archaeological_site":
        yield "zabytki", "grodzisko" if t.get("site_type") == "fortification" else "stanowisko archeologiczne"
    if t.get("denotation") == "natural_monument" or "pomnik przyrody" in t.get("protection_title", "").lower():
        yield "pomniki_osm", {"tree": "drzewo", "stone": "skała lub głaz", "rock": "skała lub głaz",
                              "spring": "źródło lub wodospad"}.get(t.get("natural") or t.get("waterway"), "inny")
    if t.get("man_made") == "mast" or (t.get("man_made") == "tower" and t.get("tower:type") != "observation"):
        yield "energetyka", "maszt lub wieża"
    if t.get("man_made") == "chimney":
        yield "energetyka", "komin"
    if t.get("generator:source") == "wind":
        yield "energetyka", "elektrownia wiatrowa"
    if t.get("name") and (t.get("place") == "locality" or t.get("natural") in ("valley", "ridge")):
        yield "nazwy_terenowe", {"valley": "dolina", "ridge": "grzbiet"}.get(t.get("natural"), "uroczysko")


def wysokosc(t):
    """Wysokość z tagu ele (np. „1346”, „1346 m”, „1346,5”) w pełnych metrach."""
    m = re.match(r"-?\d+(?:[.,]\d+)?", t.get("ele", "").replace(" ", ""))
    return round(float(m.group().replace(",", "."))) if m else None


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
    if "drogi" in keys:
        ways.append(f'way["highway"~"^({"|".join(DROGI_PUBLICZNE)})$"]({b});')
    if "kolej" in keys:
        ways.append(f'way["railway"~"^({"|".join(KOLEJ)})$"]({b});')
    if "skaly" in keys:
        ways.append(f'way["natural"="cliff"]({b});')
    if "energetyka" in keys:
        ways.append(f'way["power"~"^({"|".join(ENERGETYKA)})$"]({b});')
    if "nazwy_terenowe" in keys:
        ways.append(f'way["natural"~"^({"|".join(NAZWY_TERENOWE)})$"]["name"]({b});')
    if "mosty" in keys:
        ways.append(f'way["bridge"]["bridge"!="no"]["highway"~"^({"|".join(DROGI_PUBLICZNE + DROGI)})$"]({b});'
                    f'way["bridge"]["bridge"!="no"]["railway"~"^({"|".join(KOLEJ)})$"]({b});'
                    f'way["man_made"~"^(embankment|dyke)$"]({b});way["waterway"~"^(dam|weir)$"]({b});')
    if ways:
        parts.append("(" + "".join(ways) + ");out geom;")
    if "granice" in keys:
        # relacje z listą odcinków (bez geometrii); odcinki w zasięgu z geometrią
        levels = "|".join(str(k) for k in GRANICE)
        parts.append(f'relation["boundary"="administrative"]["admin_level"~"^({levels})$"]({b})->.g;'
                     f'.g out body;way(r.g)({b});out geom;')
    pois = [f"{q}({b});" for k in keys if k in POI_QUERIES for q in POI_QUERIES[k]]
    if pois:
        parts.append("(" + "".join(pois) + ");out center tags;")
    return "[out:json][timeout:300];" + "".join(parts) if parts else None


def _water_query(b):
    return ("[out:xml][timeout:300];("
            f'way["natural"="water"]({b});relation["natural"="water"]({b});'
            f'way["landuse"~"^(reservoir|basin)$"]({b});way["waterway"="riverbank"]({b});'
            ");(._;>;);out body;")


def _pokrycie_query(b):
    return ("[out:xml][timeout:300];("
            f'way["landuse"="forest"]({b});relation["landuse"="forest"]({b});'
            f'way["natural"="wood"]({b});relation["natural"="wood"]({b});'
            f'way["natural"~"^(wetland|sand|dune|beach)$"]({b});relation["natural"~"^(wetland|sand|dune|beach)$"]({b});'
            f'way["landuse"~"^(quarry|farmland)$"]({b});relation["landuse"~"^(quarry|farmland)$"]({b});'
            ");(._;>;);out body;")


def _zabudowa_query(b):
    return ("[out:xml][timeout:300];("
            f'way["landuse"~"^({"|".join(ZABUDOWA)})$"]({b});relation["landuse"~"^({"|".join(ZABUDOWA)})$"]({b});'
            ");(._;>;);out body;")


def _skaly_query(b):
    return ("[out:xml][timeout:300];("
            f'way["natural"~"^({"|".join(SKALY)})$"]({b});relation["natural"~"^({"|".join(SKALY)})$"]({b});'
            ");(._;>;);out body;")


def _rodzaj_mostu(t):
    if t.get("bridge", "no") != "no" and (t.get("highway") in DROGI_PUBLICZNE + DROGI or t.get("railway") in KOLEJ):
        return "most" if t.get("highway") in SZEROKIE or t.get("railway") else "mostek lub kładka"
    if t.get("man_made") in ("embankment", "dyke"):
        return "wał"
    if t.get("waterway") == "dam":
        return "zapora"
    if t.get("waterway") == "weir":
        return "jaz"
    return None


def _cmentarze_query(b):
    return ("[out:xml][timeout:300];("
            f'way["landuse"="cemetery"]({b});relation["landuse"="cemetery"]({b});'
            f'way["amenity"="grave_yard"]({b});relation["amenity"="grave_yard"]({b});'
            ");(._;>;);out body;")


def _laki_query(b):
    return ("[out:xml][timeout:300];("
            f'way["landuse"~"^(meadow|grassland|orchard|vineyard)$"]({b});'
            f'relation["landuse"~"^(meadow|grassland|orchard|vineyard)$"]({b});'
            f'way["natural"~"^(grassland|heath)$"]({b});relation["natural"~"^(grassland|heath)$"]({b});'
            ");(._;>;);out body;")


def _wielokaty(query, raw, gpkg, name, where, fields, columns):
    """Wielokąty OSM (obiekty zamknięte i relacje) z zapytania Overpass do warstwy name magazynu.
    columns: kolumny wynikowe (SQL) obok geometrii i zrodlo_id."""
    path = os.path.join(raw, f"{name}.osm")
    with open(path, "wb") as f:
        f.write(http(OVERPASS, data=query))
    tmp = os.path.join(raw, f"{name}_tmp.gpkg")
    if os.path.exists(tmp):
        os.remove(tmp)
    cfg = {"OSM_USE_CUSTOM_INDEXING": "NO"}  # Overpass nie sortuje elementów po id
    gdal.SetConfigOption("OSM_USE_CUSTOM_INDEXING", "NO")
    gdal.VectorTranslate(tmp, path, format="GPKG", layers=["multipolygons"], layerName="w", where=where,
                         selectFields=["osm_id", "osm_way_id"] + fields, geometryType="MULTIPOLYGON")
    gdal.SetConfigOption("OSM_USE_CUSTOM_INDEXING", None)
    return to_gpkg(gpkg, tmp, name, "EPSG:4326", "MULTIPOLYGON", config=cfg,
                   sql=f"SELECT geom, coalesce(osm_id, '') || '/' || coalesce(osm_way_id, '') AS zrodlo_id, "
                       f"{columns} FROM w GROUP BY zrodlo_id")


def _line(el):
    return {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in el["geometry"]]}


def pobierz_osm(keys, ll, raw, gpkg):
    """Jedno zapytanie do Overpass dla prostokąta ll (płd., zach., płn., wsch.)."""
    s, w, n, e = ll
    b = f"{s:.5f},{w:.5f},{n:.5f},{e:.5f}"
    routes, granice, ways, pois = {}, {}, {}, {}
    q = _json_query(b, keys)
    if q:
        for el in json.loads(http(OVERPASS, data=q))["elements"]:
            t = el.get("tags", {})
            if el["type"] == "relation" and t.get("type") == "route":
                routes[el["id"]] = el
            elif el["type"] == "relation" and t.get("boundary") == "administrative":
                granice[el["id"]] = el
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
                                           ("wody", "waterway", CIEKI, "cieki_osm", ("waterway", "name")),
                                           ("drogi", "highway", DROGI_PUBLICZNE, "drogi_osm",
                                            ("highway", "name", "ref")),
                                           ("kolej", "railway", KOLEJ, "kolej_osm",
                                            ("railway", "name", "service", "tunnel")),
                                           ("skaly", "natural", ("cliff",), "urwiska_osm", ("natural", "name")),
                                           ("energetyka", "power", ENERGETYKA, "energetyka_osm", ("power", "name")),
                                           ("nazwy_terenowe", "natural", NAZWY_TERENOWE, "nazwy_terenowe_osm",
                                            ("natural", "name"))):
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

    if "mosty" in keys:
        feats = [{"type": "Feature", "geometry": _line(el),
                  "properties": {"zrodlo_id": str(el["id"]), "osm_id": el["id"], "rodzaj": _rodzaj_mostu(el["tags"]),
                                 "nazwa": el["tags"].get("name")}}
                 for el in ways.values() if _rodzaj_mostu(el.get("tags", {}))]
        src = os.path.join(raw, "mosty_osm.geojson")
        write_geojson(src, feats)
        out["mosty_osm"] = to_gpkg(gpkg, src, "mosty_osm", "EPSG:4326", "MULTILINESTRING")
    if "granice" in keys:
        # odcinek wspólny kilku granic (np. gminy i województwa) dostaje najważniejszą z nich
        level = {}
        for rel in granice.values():
            lvl = int(rel["tags"]["admin_level"])
            for m in rel.get("members", []):
                if m["type"] == "way" and m["ref"] in ways:
                    level[m["ref"]] = min(level.get(m["ref"], lvl), lvl)
        feats = [{"type": "Feature", "geometry": _line(ways[w]),
                  "properties": {"zrodlo_id": str(w), "osm_id": w, "rodzaj": GRANICE[lvl]}}
                 for w, lvl in level.items()]
        src = os.path.join(raw, "granice_osm.geojson")
        write_geojson(src, feats)
        out["granice_osm"] = to_gpkg(gpkg, src, "granice_osm", "EPSG:4326", "MULTILINESTRING")

    by_cat = {}
    for (typ, oid), (t, lat, lon) in pois.items():
        found = {}
        for cat, rodzaj in classify_poi(t):
            found.setdefault(cat, rodzaj)
        for cat, rodzaj in found.items():
            if cat not in keys:
                continue
            props = {"zrodlo_id": f"{typ}/{oid}", "osm_id": f"{typ}/{oid}", "rodzaj": rodzaj, "nazwa": t.get("name")}
            if cat == "szczyty":
                props["wysokosc"] = wysokosc(t)
            by_cat.setdefault(cat, []).append({
                "type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": props})
    for cat in POI_QUERIES:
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
    if "pokrycie" in keys:
        out["pokrycie_osm"] = _wielokaty(
            _pokrycie_query(b), raw, gpkg, "pokrycie_osm",
            "landuse IN ('forest','quarry','farmland') OR \"natural\" IN ('wood','wetland','sand','dune','beach')",
            ["name", "landuse", "natural"],
            "name, CASE WHEN landuse = 'forest' OR \"natural\" = 'wood' THEN 'las' "
            "WHEN \"natural\" = 'wetland' THEN 'bagno' WHEN landuse = 'farmland' THEN 'pole' "
            "ELSE 'piach' END AS rodzaj")
    if "laki" in keys:
        # osobny klucz magazynu, ale ta sama warstwa co lasy i pola
        out["pokrycie_osm (łąki i sady)"] = _wielokaty(
            _laki_query(b), raw, gpkg, "pokrycie_osm",
            "landuse IN ('meadow','grassland','orchard','vineyard') OR \"natural\" IN ('grassland','heath')",
            ["name", "landuse", "natural"],
            "name, CASE WHEN landuse IN ('orchard','vineyard') THEN 'sad' WHEN \"natural\" = 'heath' "
            "THEN 'wrzosowisko' ELSE 'łąka' END AS rodzaj")
    if "cmentarze" in keys:
        out["cmentarze_osm"] = _wielokaty(
            _cmentarze_query(b), raw, gpkg, "cmentarze_osm", "landuse = 'cemetery' OR amenity = 'grave_yard'",
            ["name", "landuse", "amenity", "other_tags"],
            "name, CASE WHEN other_tags LIKE '%\"cemetery\"=>\"war_cemetery\"%' THEN 'wojenny' ELSE 'cmentarz' END "
            "AS rodzaj")
    if "zabudowa" in keys:
        out["zabudowa_osm"] = _wielokaty(
            _zabudowa_query(b), raw, gpkg, "zabudowa_osm",
            "landuse IN (" + ",".join(f"'{v}'" for v in ZABUDOWA) + ")", ["name", "landuse"],
            "CASE WHEN landuse IN ('residential', 'farmyard') THEN 'mieszkaniowa' ELSE 'przemysłowa' END "
            "AS rodzaj")
    if "skaly" in keys:
        out["skaly_osm"] = _wielokaty(
            _skaly_query(b), raw, gpkg, "skaly_osm",
            "\"natural\" IN (" + ",".join(f"'{v}'" for v in SKALY) + ")", ["name", "natural"],
            "CASE WHEN \"natural\" IN ('scree', 'shingle') THEN 'piarg' ELSE 'skały' END AS rodzaj")
    if "budynki" in keys:
        out["budynki_osm"] = _wielokaty(
            f'[out:xml][timeout:300];(way["building"]({b});relation["building"]({b}););(._;>;);out body;',
            raw, gpkg, "budynki_osm", "building IS NOT NULL", ["building"], "building")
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


# --- poziomice -------------------------------------------------------------------------------------

POZIOMICE_CO = 5     # m; styl pokazuje co którą według skali wydruku
DEM_PX = 10          # m, siatka modelu terenu w PL-1992
DEM_ZAPAS = 200      # m wokół kwadratu, żeby interpolacja na brzegu nie zniekształcała poziomic
MIN_PETLA = 300      # m; krótsze zamknięte poziomice to zwykle szum modelu (np. kępy drzew)
NODATA = -9999
COPERNICUS = "/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/{0}/{0}.tif"


def _siatka(box):
    # stała siatka pikseli dla całego kraju: kwadraty liczone osobno mają te same poziomice na wspólnej krawędzi
    return (math.floor((box[0] - DEM_ZAPAS) / DEM_PX) * DEM_PX, math.floor((box[1] - DEM_ZAPAS) / DEM_PX) * DEM_PX,
            math.ceil((box[2] + DEM_ZAPAS) / DEM_PX) * DEM_PX, math.ceil((box[3] + DEM_ZAPAS) / DEM_PX) * DEM_PX)


def _warp(dst, src, box):
    gdal.Warp(dst, src, dstSRS="EPSG:2180", outputBounds=_siatka(box), xRes=DEM_PX, yRes=DEM_PX,
              resampleAlg="cubicspline", srcNodata=NODATA, dstNodata=NODATA, format="GTiff")


def _dem_terrarium(box, raw, dst):
    rgb = os.path.join(raw, "terrarium.tif")
    ext = geo.grow(_siatka(box), 100)
    gdal.Translate(rgb, os.path.join(HERE, "terrarium_wms.xml"), projWin=[ext[0], ext[3], ext[2], ext[1]],
                   projWinSRS="EPSG:2180")
    ds = gdal.Open(rgb)
    r, g, b = (ds.GetRasterBand(i).ReadAsArray().astype("float32") for i in (1, 2, 3))
    # dekodowanie w siatce źródła; interpolacja dopiero na wysokościach, nie na kanałach koloru
    elev = numpy.where((r == 0) & (g == 0) & (b == 0), NODATA, r * 256 + g + b / 256 - 32768)
    path = os.path.join(raw, "terrarium_m.tif")
    out = gdal.GetDriverByName("GTiff").Create(path, ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Float32)
    out.SetGeoTransform(ds.GetGeoTransform())
    out.SetProjection(ds.GetProjection())
    out.GetRasterBand(1).SetNoDataValue(NODATA)
    out.GetRasterBand(1).WriteArray(elev)
    out = ds = None
    _warp(dst, path, box)


def _dem_copernicus(box, dst):
    s, w, n, e = geo.box_2180_to_ll(_siatka(box))
    tiles = []
    for lat in range(math.floor(s), math.floor(n) + 1):
        for lon in range(math.floor(w), math.floor(e) + 1):
            path = COPERNICUS.format(f"Copernicus_DSM_COG_10_N{lat:02d}_00_E{lon:03d}_00_DEM")
            try:
                gdal.Open(path)
            except RuntimeError:
                continue  # nad morzem nie ma kafli
            tiles.append(path)
    if not tiles:
        raise RuntimeError("brak kafli Copernicus DEM dla tego obszaru")
    _warp(dst, tiles, box)


def pobierz_poziomice(box, kwadrat, raw, gpkg):
    """Poziomice jednego kwadratu magazynu (box w PL-1992) z modelu terenu Terrain Tiles (EU-DEM),
    a gdy jest niedostępny – z Copernicus DEM."""
    dem = os.path.join(raw, "dem.tif")
    try:
        _dem_terrarium(box, raw, dem)
        zrodlo = "eu-dem"
    except RuntimeError as e:
        print(f"    Terrain Tiles niedostępne ({str(e).splitlines()[0][:120]}) – model terenu z Copernicus DEM")
        _dem_copernicus(box, dem)
        zrodlo = "copernicus"
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(2180)
    mem = ogr.GetDriverByName("Memory").CreateDataSource("")
    lines = mem.CreateLayer("c", srs, ogr.wkbLineString)
    lines.CreateField(ogr.FieldDefn("id", ogr.OFTInteger))
    lines.CreateField(ogr.FieldDefn("ele", ogr.OFTReal))
    ds = gdal.Open(dem)
    gdal.ContourGenerate(ds.GetRasterBand(1), POZIOMICE_CO, 0, [], 1, NODATA, lines, 0, 1)
    ds = None

    cell = ogr.CreateGeometryFromWkt(f"POLYGON(({box[0]} {box[1]},{box[2]} {box[1]},{box[2]} {box[3]},"
                                     f"{box[0]} {box[3]},{box[0]} {box[1]}))")
    tmp = os.path.join(raw, "poziomice.gpkg")
    if os.path.exists(tmp):
        os.remove(tmp)
    out_ds = ogr.GetDriverByName("GPKG").CreateDataSource(tmp)
    out = out_ds.CreateLayer("poziomice", srs, ogr.wkbMultiLineString)
    for name, typ in (("zrodlo_id", ogr.OFTString), ("kwadrat", ogr.OFTString), ("ele", ogr.OFTInteger),
                      ("zrodlo", ogr.OFTString)):
        out.CreateField(ogr.FieldDefn(name, typ))
    out.StartTransaction()
    for i, f in enumerate(lines):
        g = f.GetGeometryRef()
        if g.GetPoint(0) == g.GetPoint(g.GetPointCount() - 1) and g.Length() < MIN_PETLA:
            continue
        # najpierw przycięcie, potem uproszczenie: końce na krawędzi kwadratu zostają w miejscu
        g = g.Intersection(cell)
        parts = [g.GetGeometryRef(j) for j in range(g.GetGeometryCount())] if g.GetGeometryCount() else [g]
        multi = ogr.Geometry(ogr.wkbMultiLineString)
        for part in parts:
            if part.GetGeometryType() in (ogr.wkbLineString, ogr.wkbLineString25D) and part.GetPointCount() > 1:
                multi.AddGeometry(part.Simplify(1.0))
        if multi.IsEmpty():
            continue
        feat = ogr.Feature(out.GetLayerDefn())
        feat.SetGeometry(multi)
        feat.SetField("zrodlo_id", f"{kwadrat}/{i}")
        feat.SetField("kwadrat", kwadrat)
        feat.SetField("ele", round(f.GetField("ele")))
        feat.SetField("zrodlo", zrodlo)
        out.CreateFeature(feat)
    out.CommitTransaction()
    out = out_ds = None

    # poziomice nie mają stałych identyfikatorów – stare z tego kwadratu usuwane w całości
    ds = ogr.Open(gpkg, 1) if os.path.exists(gpkg) else None
    if ds is not None and ds.GetLayerByName("poziomice"):
        ds.ExecuteSQL(f"DELETE FROM poziomice WHERE kwadrat = '{kwadrat}'")
    ds = None
    n = to_gpkg(gpkg, tmp, "poziomice", "EPSG:2180", "MULTILINESTRING", src_layer="poziomice")
    print(f"    poziomice ({zrodlo}): {n}")
