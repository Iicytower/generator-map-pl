"""Magazyn pobranych danych: jedna mozaika dla całej Polski, wspólna dla wszystkich obszarów.

Kraj jest podzielony na stałą siatkę kwadratów. Dla każdej warstwy magazyn pamięta, które kwadraty są pobrane
(i kiedy), więc kolejne obszary pobierają tylko brakujące kwadraty. Obiekty wektorowe leżą w jednym GeoPackage,
podkłady zapisywane w magazynie (1:10 000, ortofotomapa) w kaflach po jednym na kwadrat, połączonych plikiem VRT.
"""
import json
import math
import os
import re
import shutil
import tempfile
import time
from dataclasses import dataclass

from osgeo import gdal, ogr

import geo
import pobieranie
from warstwy import GDOS_LAYERS, POI_KEYS

# siatka wyrównana do kafli WMTS podkładu 1:10 000 (8 × 8 kafli po 512 px, ok. 10,8 km),
# dzięki temu kafle magazynu łączą się bez szwów; ortofotomapa GUGiK ma tę samą siatkę kafli WMTS
X0, Y0 = 139285.411904, 791749.2168319999
CELL = 8 * pobieranie.TILE_M
CELL_KM = CELL / 1000

TOPO10K = "topo10k"   # klucz pokrycia podkładu 1:10 000


@dataclass(frozen=True)
class Kafle:
    """Podkład zapisywany w magazynie: jeden GeoTIFF na kwadrat, pobrany według definicji GDAL WMS."""
    opis: str
    folder: str           # podfolder magazynu z kaflami; obok leży <folder>.vrt
    wms: str              # plik definicji GDAL WMS w folderze programu
    jakosc: int           # JPEG
    piramidy: tuple
    kafle_wms: int        # kafli WMTS na kwadrat
    mb_km2: float
    s_na_kwadrat: float


# klucz pokrycia -> kafle; szacunki z pobrań: 1:10 000 Kozienice (ok. 1000 kafli w 76 s, 134 MB na 1880 km²),
# ortofotomapa jeden kwadrat w okolicy Kozienic (14,6 MB, 13 s); w miastach ortofotomapa zajmuje więcej
KAFLE = {
    TOPO10K: Kafle("podkład 1:10 000 (GUGiK)", "topo_10k", "topo_10k_wms.xml", 90, (2, 4, 8, 16, 32),
                   64, 0.072, 5.4),
    # nazwy folderów nietypowe: magazyn wskazuje użytkownik, a czyszczenie usuwa z nich kafle
    "orto": Kafle("ortofotomapa (GUGiK)", "ortofotomapa_gugik", "orto_wms.xml", 85, (2, 4, 8, 16, 32, 64), 256, 0.14, 13),
}

# klucz pokrycia ("źródło:opcja") -> warstwy GeoPackage
WARSTWY = {f"gdos:{k}": [f"ochrona_{k}"] for k in GDOS_LAYERS}
WARSTWY.update({f"bdl:{k}": [v[1]] for k, v in pobieranie.BDL.items()})
WARSTWY["bdl:drzewostany"] = ["drzewostany"]
WARSTWY["gdos:pomniki_gdos"] = ["pomniki_gdos"]
WARSTWY.update({"osm:szlaki": ["szlaki_osm"], "osm:drogi_lesne": ["drogi_lesne_osm"],
                "osm:ulice": ["ulice_osm"], "osm:drogi": ["drogi_osm"], "osm:pokrycie": ["pokrycie_osm"],
                "osm:budynki": ["budynki_osm"], "osm:kolej": ["kolej_osm"], "osm:zabudowa": ["zabudowa_osm"],
                # łąki i sady dodane później do opcji pokrycie: osobny klucz, żeby nie pobierać lasów od nowa
                "osm:laki": ["pokrycie_osm"], "osm:mosty": ["mosty_osm"], "osm:granice": ["granice_osm"],
                "osm:cmentarze": ["cmentarze_osm"],
                "nmt:poziomice": ["poziomice"],
                "osm:wody": ["cieki_osm", "wody_osm"]})
WARSTWY.update({f"osm:{k}": [f"poi_{k}"] for k in POI_KEYS})
WARSTWY["osm:skaly"] += ["urwiska_osm", "skaly_osm"]
WARSTWY["osm:energetyka"] += ["energetyka_osm"]
WARSTWY["osm:nazwy_terenowe"] += ["nazwy_terenowe_osm"]
# klucz pokrycia -> opcja warstwy, gdy różnią się nazwą
OPCJA_KLUCZA = {"osm:laki": "pokrycie"}


def klucze(opcje):
    """Klucze pokrycia dla opcji warstw (np. szlaki -> bdl:szlaki i osm:szlaki)."""
    return sorted(k for k in WARSTWY if OPCJA_KLUCZA.get(k, k.split(":")[1]) in opcje)


def warstwy_gpkg(opcje):
    return {name for k in klucze(opcje) for name in WARSTWY[k]}


# --- siatka --------------------------------------------------------------------------------------

def komorki(box):
    """Kwadraty siatki (kolumna, wiersz) zachodzące na prostokąt w PL-1992."""
    c0, c1 = math.floor((box[0] - X0) / CELL), math.ceil((box[2] - X0) / CELL)
    r0, r1 = math.floor((Y0 - box[3]) / CELL), math.ceil((Y0 - box[1]) / CELL)
    return {(c, r) for c in range(c0, c1) for r in range(r0, r1)}


def zasieg(c, r, n=1, m=1):
    """Prostokąt n kolumn × m wierszy kwadratów od (c, r) w PL-1992."""
    return (X0 + c * CELL, Y0 - (r + m) * CELL, X0 + (c + n) * CELL, Y0 - r * CELL)


def kwadrat(box):
    """Identyfikator kwadratu o zasięgu box."""
    return f"{round((box[0] - X0) / CELL)},{round((Y0 - box[3]) / CELL)}"


def zrodla_poziomic(mag, cells):
    """Modele terenu, z których powstały poziomice w kwadratach (do opisu źródeł)."""
    ds = ogr.Open(mag.gpkg) if os.path.exists(mag.gpkg) else None
    if ds is None or ds.GetLayerByName("poziomice") is None:
        return set()
    ids = ",".join(f"'{c},{r}'" for c, r in cells)
    res = ds.ExecuteSQL(f"SELECT DISTINCT zrodlo FROM poziomice WHERE kwadrat IN ({ids})")
    out = {f.GetField(0) for f in res}
    ds.ReleaseResultSet(res)
    return out


def prostokaty(cells, maks):
    """Kwadraty złączone w prostokąty o boku do maks kwadratów – mniej zapytań do serwerów."""
    left, out = set(cells), []
    while left:
        c, r = min(left, key=lambda k: (k[1], k[0]))
        n = 1
        while n < maks and (c + n, r) in left:
            n += 1
        m = 1
        while m < maks and all((c + i, r + m) in left for i in range(n)):
            m += 1
        out.append((c, r, n, m))
        left -= {(c + i, r + j) for i in range(n) for j in range(m)}
    return out


def _ll(box):
    # zapas, bo krawędzie prostokąta PL-1992 są w stopniach lekko wygięte
    return geo.box_2180_to_ll(geo.grow(box, 100))


# --- magazyn -------------------------------------------------------------------------------------

class Magazyn:
    def __init__(self, folder):
        self.folder = folder
        self.gpkg = os.path.join(folder, "polska.gpkg")
        self.plik_pokrycia = os.path.join(folder, "pokrycie.json")
        self.pokrycie = self._wczytaj()

    def _wczytaj(self):
        try:
            with open(self.plik_pokrycia, encoding="utf-8") as f:
                return {k: {tuple(map(int, c.split(","))): d for c, d in v.items()} for k, v in json.load(f).items()}
        except (OSError, ValueError):
            return {}

    def zapisz(self):
        os.makedirs(self.folder, exist_ok=True)
        tmp = self.plik_pokrycia + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({k: {f"{c},{r}": d for (c, r), d in sorted(v.items())} for k, v in self.pokrycie.items() if v},
                      f, indent=0)
        os.replace(tmp, self.plik_pokrycia)

    def brakujace(self, key, cells):
        have = self.pokrycie.get(key, {})
        return {c for c in cells if c not in have}

    def oznacz(self, keys, cells, date):
        for k in keys:
            self.pokrycie.setdefault(k, {}).update({c: date for c in cells})
        self.zapisz()

    def stan(self, keys, cells):
        """Data najstarszych danych w kwadratach albo None, gdy nic nie ma."""
        dates = [self.pokrycie[k][c] for k in keys if k in self.pokrycie for c in cells if c in self.pokrycie[k]]
        return min(dates) if dates else None

    def kafle(self, key):
        return os.path.join(self.folder, KAFLE[key].folder)

    def vrt(self, key):
        return self.kafle(key) + ".vrt"

    def kafel(self, key, c, r):
        return os.path.join(self.kafle(key), f"{c}_{r}.tif")

    def pliki_kafli(self, key, tmp=False):
        """Kafle podkładu; z tmp także pliki pośrednie po przerwanym pobieraniu."""
        pattern = r"\d+_\d+\.tif(\.tmp\.tif)?" if tmp else r"\d+_\d+\.tif"
        d = self.kafle(key)
        return sorted(os.path.join(d, f) for f in (os.listdir(d) if os.path.isdir(d) else [])
                      if re.fullmatch(pattern, f))

    def zbuduj_vrt(self, key):
        tiles = self.pliki_kafli(key)
        if tiles:
            gdal.BuildVRT(self.vrt(key), tiles)
        elif os.path.exists(self.vrt(key)):
            os.remove(self.vrt(key))

    def pliki(self):
        """Pliki utworzone przez program. Folder magazynu wskazuje użytkownik, więc mogą w nim leżeć też jego pliki.
        pokrycie.json jest pierwsze: przy nieudanym usuwaniu lepiej zgubić pokrycie niż dane, które ono opisuje."""
        names = [self.plik_pokrycia, self.plik_pokrycia + ".tmp"]
        names += [self.gpkg + s for s in ("", "-wal", "-shm", "-journal")]
        names += [p for k in KAFLE for p in (self.vrt(k), self.vrt(k) + ".aux.xml")]
        tiles = [p for k in KAFLE for p in self.pliki_kafli(k, tmp=True)]
        return [p for p in names if os.path.isfile(p)] + tiles

    def rozmiar_mb(self):
        return sum(os.path.getsize(p) for p in self.pliki()) / 1e6


def plan_pobierania(mag, keys, cells, maks, wszystkie=False):
    """Zapytania do wykonania: (klucze pokrycia, prostokąt kwadratów). Klucze z tymi samymi brakami idą razem."""
    groups = {}
    for k in keys:
        miss = frozenset(cells if wszystkie else mag.brakujace(k, cells))
        if miss:
            groups.setdefault(miss, []).append(k)
    return [(ks, p) for miss, ks in groups.items() for p in prostokaty(miss, maks)]


def szacuj_kafle(key, n_cells):
    """(kafle WMTS, MB, minuty) pobierania podkładu do n_cells kwadratów."""
    k = KAFLE[key]
    return n_cells * k.kafle_wms, n_cells * CELL_KM ** 2 * k.mb_km2, n_cells * k.s_na_kwadrat / 60


def _zrodla(mag, keys, raw):
    """(opis, klucze pokrycia, maks. bok prostokąta w kwadratach, pauza między zapytaniami [s], pobranie)."""
    gpkg = mag.gpkg

    def opcje(ks):
        return [k.split(":")[1] for k in ks]

    return [
        ("formy ochrony przyrody (GDOŚ)", [k for k in keys if k.startswith("gdos:")], 5, 0,
         lambda ks, b: pobieranie.pobierz_gdos(opcje(ks), b, raw, gpkg)),
        ("Lasy Państwowe (BDL)", [k for k in keys if k.startswith("bdl:") and k != "bdl:drzewostany"], 5, 0,
         lambda ks, b: pobieranie.pobierz_bdl(opcje(ks), _ll(b), raw, gpkg)),
        # Overpass: ok. 43 × 43 km na zapytanie
        ("OpenStreetMap", [k for k in keys if k.startswith("osm:")], 4, 3,
         lambda ks, b: pobieranie.pobierz_osm(opcje(ks), _ll(b), raw, gpkg)),
        ("gatunki drzew (BDL)", [k for k in keys if k == "bdl:drzewostany"], 3, 0,
         lambda ks, b: pobieranie.pobierz_drzewostany(_ll(b), raw, gpkg)),
        # po jednym kwadracie: poziomice są przycinane do kwadratu i zastępowane całym kwadratem
        ("poziomice (model terenu EU-DEM / Copernicus DEM)", [k for k in keys if k.startswith("nmt:")], 1, 0,
         lambda ks, b: pobieranie.pobierz_poziomice(b, kwadrat(b), raw, gpkg)),
    ]


def liczba_zapytan_osm(mag, opcje, cells, wszystkie=False):
    return len(plan_pobierania(mag, [k for k in klucze(opcje) if k.startswith("osm:")], cells, 4, wszystkie))


def pobierz(mag, opcje, box, kafle, date):
    """Pobiera do magazynu brakujące kwadraty dla opcji warstw, podkładów kafle (klucze KAFLE) i zasięgu box
    (PL-1992). Zwraca listę opisów źródeł, których nie udało się pobrać."""
    # pliki pośrednie w folderze tymczasowym systemu: stały podfolder w magazynie mógłby być folderem użytkownika
    os.makedirs(mag.folder, exist_ok=True)
    raw = tempfile.mkdtemp(prefix="generator-map-pl-")
    try:
        return _pobierz(mag, opcje, box, kafle, date, raw)
    finally:
        shutil.rmtree(raw, ignore_errors=True)


def _pobierz(mag, opcje, box, kafle, date, raw):
    cells = komorki(box)
    failed = []
    anything = False
    for label, keys, maks, pauza, fn in _zrodla(mag, klucze(opcje), raw):
        jobs = plan_pobierania(mag, keys, cells, maks)
        if not jobs:
            continue
        anything = True
        print(f"  {label}")
        for i, (ks, (c, r, n, m)) in enumerate(jobs, 1):
            if len(jobs) > 1:
                print(f"    część {i}/{len(jobs)}")
            try:
                fn(ks, zasieg(c, r, n, m))
            except Exception as e:  # jedno niedostępne źródło nie powinno przerywać całej mapy
                print(f"  ! Nie udało się pobrać: {label}: {e}")
                failed.append(label)
                break
            # dopiero po zapisaniu obiektów: przerwane pobieranie najwyżej powtórzy ten prostokąt
            mag.oznacz(ks, {(c + a, r + b) for a in range(n) for b in range(m)}, date)
            if pauza and i < len(jobs):
                time.sleep(pauza)

    for key in kafle:
        k = KAFLE[key]
        missing = sorted(mag.brakujace(key, cells), key=lambda cr: (cr[1], cr[0]))
        if not missing:
            continue
        anything = True
        print(f"  {k.opis}: {len(missing)} kafli magazynu")
        os.makedirs(mag.kafle(key), exist_ok=True)
        for i, (c, r) in enumerate(missing, 1):
            print(f"    kafel {i}/{len(missing)}")
            try:
                pobieranie.pobierz_kafel(k.wms, zasieg(c, r), mag.kafel(key, c, r), k.jakosc, k.piramidy)
            except Exception as e:
                print(f"  ! Nie udało się pobrać: {k.opis}: {e}")
                failed.append(k.opis)
                break
            mag.oznacz([key], {(c, r)}, date)
        mag.zbuduj_vrt(key)
    if not anything:
        print("  wszystkie dane są już w magazynie")
    return failed


def wyczysc(mag, box=None, keys=None):
    """Bez zasięgu: cały magazyn. Z zasięgiem: kwadraty pod nim (dla podanych kluczy pokrycia albo wszystkich)
    i obiekty leżące w całości w tych kwadratach."""
    if box is None:
        for p in mag.pliki():
            os.remove(p)
        for d in [mag.kafle(k) for k in KAFLE] + [mag.folder]:
            if os.path.isdir(d) and not os.listdir(d):
                os.rmdir(d)
        mag.pokrycie = {}
        return
    cells = komorki(box)
    keys = list(mag.pokrycie) if keys is None else keys
    c0, r0 = min(c for c, _ in cells), min(r for _, r in cells)
    c1, r1 = max(c for c, _ in cells), max(r for _, r in cells)
    x0, y0, x1, y1 = zasieg(c0, r0, c1 - c0 + 1, r1 - r0 + 1)
    area = ogr.CreateGeometryFromWkt(f"POLYGON(({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}))")
    ds = ogr.Open(mag.gpkg, 1) if os.path.exists(mag.gpkg) else None
    if ds is not None:
        for name in sorted({n for k in keys for n in WARSTWY.get(k, [])}):
            lyr = ds.GetLayerByName(name)
            if lyr is None:
                continue
            lyr.SetSpatialFilter(area)
            # obiekty wystające poza kwadraty zostają: sąsiednie kwadraty są oznaczone jako pobrane, więc usuniętych
            # nic by już nie pobrało; ponowne pobranie tych kwadratów i tak je zastąpi
            fids = [f.GetFID() for f in lyr if f.GetGeometryRef() and f.GetGeometryRef().Within(area)]
            lyr.SetSpatialFilter(None)
            ds.StartTransaction()
            for fid in fids:
                lyr.DeleteFeature(fid)
            ds.CommitTransaction()
        ds.ExecuteSQL("VACUUM")  # bez tego plik nie maleje po usunięciu obiektów
        ds = None
    for k in keys:
        for c in cells:
            mag.pokrycie.get(k, {}).pop(c, None)
    for key in KAFLE:
        if key not in keys:
            continue
        for c, r in cells:
            if os.path.exists(mag.kafel(key, c, r)):
                os.remove(mag.kafel(key, c, r))
        mag.zbuduj_vrt(key)
    mag.zapisz()
