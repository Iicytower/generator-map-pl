"""Zadanie generowania map: parametry, plan z szacunkami i wykonanie. Wspólne dla wersji z oknem i bez okna."""
import datetime
import json
import math
import os
import shutil
import sys
import threading
from dataclasses import dataclass, field

import geo
import magazyn
import podklady as pk
from warstwy import OPCJE, GDOS_LAYERS, OSM_KEYS, filtry, normalizuj

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BDL_KEYS = {"zanocuj", "szlaki", "sciezki_dydaktyczne", "baza_lp"}
DRZEWOSTANY_KEYS = {"drzewostany"}
GDOS_KEYS = set(GDOS_LAYERS) | {"pomniki_gdos"}
DATA_KEYS = GDOS_KEYS | OSM_KEYS | BDL_KEYS | DRZEWOSTANY_KEYS | {"poziomice"}  # opcje wymagające pobrania
KLUCZE_WARSTW = [o.key for o in OPCJE]
DOMYSLNE_WARSTWY = {o.key for o in OPCJE if o.default}
FORMATY_ARKUSZY = ("A4", "A3", "A2", "A1", "A0")
FORMATY_ZESTAWOW = ("A4", "A3")
# położenie legendy na pojedynczych arkuszach: w rogu mapy albo na osobnej kartce A4 w tym samym PDF
ROGI_LEGENDY = {"lg": "lewy górny róg", "pg": "prawy górny róg", "ld": "lewy dolny róg", "pd": "prawy dolny róg"}
POLOZENIA_LEGENDY = {**ROGI_LEGENDY, geo.LEGENDA_KARTKA: "osobna kartka A4 w tym samym PDF"}
DUZO_KARTEK = 40
# względny czas eksportu i rozmiar PDF przy 600 dpi (pomiar: arkusz A3)
EXPORT_TIME = {300: 1, 600: 2.5}
SIZE_600 = "3–4"
FORMATY_OBRAZU = {"png": "PNG", "tif": "GeoTIFF"}
DPI_OBRAZU = (150, 300, 600)
# czas eksportu obrazu względem PDF 300 dpi o tej samej powierzchni mapy na papierze (pomiar: 105 Mpx przy 300 dpi
# ok. 6,5 min, 420 Mpx przy 600 dpi ok. 21 min)
OBRAZ_CZAS = {150: 0.8, 300: 1.3, 600: 4.5}
# pomiar (podkład 1:10 000, Bieszczady): szczyt pamięci procesu 0,6 GB przy 26 Mpx i 1,2 GB przy 105 Mpx, z zapasem;
# PNG ok. 1,2 MB, GeoTIFF ok. 1,3 MB na Mpx – ortofotomapa więcej
OBRAZ_RAM_MB, OBRAZ_RAM_NA_MPX = 500, 10
OBRAZ_MB_NA_MPX = 1.5
# MB w magazynie na kwadrat (pomiar: 4 kwadraty ze wszystkimi warstwami, razem z indeksami); pozostałe opcje są małe
# budynki, pokrycie, drogi i poziomice: pomiar dla 2 kwadratów pod Kozienicami (miasto, lasy, pola);
# skały i zabudowa: 4 kwadraty Zakopane–Tatry (skał najwięcej w Tatrach, gdzie indziej prawie nic);
# pokrycie razem z łąkami i sadami: 4 kwadraty pod Kazimierzem Dolnym
MB_NA_KWADRAT = {"drogi_lesne": 1.8, "ulice": 0.8, "wody": 0.8, "drzewostany": 0.4, "szlaki": 0.25, "budynki": 2.5,
                 "pokrycie": 1.5, "drogi": 0.4, "poziomice": 0.2, "skaly": 1.3, "zabudowa": 0.15}
MB_NA_KWADRAT_INNE = 0.05


# --- ustawienia, folder wyników i magazyn danych ------------------------------------------------

def domyslny_magazyn():
    """Folder danych użytkownika: ustawienia, profile i (domyślnie) magazyn. Pliki programu leżą osobno, więc
    instalacja i aktualizacja ich nie ruszają."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        # nie XDG_CACHE_HOME: we Flatpaku QGIS wskazuje on katalog wewnątrz piaskownicy (~/.var/app/…)
        base = os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "generator-map-pl")


def _dokumenty():
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        import uuid
        # FOLDERID_Documents – uwzględnia przeniesienie Dokumentów, np. do OneDrive
        guid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7").bytes_le)
        path = wintypes.LPWSTR()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path)) == 0:
            try:
                return path.value
            finally:
                ctypes.windll.ole32.CoTaskMemFree(path)
        return os.path.join(os.path.expanduser("~"), "Documents")
    home = os.path.expanduser("~")
    try:
        with open(os.path.join(home, ".config", "user-dirs.dirs"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("XDG_DOCUMENTS_DIR="):
                    return line.split("=", 1)[1].strip().strip('"').replace("$HOME", home)
    except OSError:
        pass
    return os.path.join(home, "Documents")


USTAWIENIA = os.path.join(domyslny_magazyn(), "ustawienia.json")
DOMYSLNY_FOLDER = os.path.join(_dokumenty(), "generator-map-pl")


def przenies_stare_ustawienia():
    """Wersje sprzed instalatora trzymały ustawienia i obszary w folderze programu. Ustawienia przenosimy,
    a stary folder obszarów zostaje na miejscu i staje się folderem wyników, jeśli nie wybrano innego."""
    stare = os.path.join(ROOT, "ustawienia.json")
    if os.path.exists(USTAWIENIA) or not os.path.exists(stare):
        return
    try:
        with open(stare, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return
    obszary = os.path.join(ROOT, "obszary")
    if not d.get("folder_wynikow") and os.path.isdir(obszary) and os.listdir(obszary):
        d["folder_wynikow"] = obszary
    _zapisz(d)


def _ustawienia():
    try:
        with open(USTAWIENIA, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _zapisz(d):
    # przez plik tymczasowy: okno zapisuje ustawienia też z wątku sprawdzania aktualizacji, a instalatory je czytają
    tmp = f"{USTAWIENIA}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        os.makedirs(os.path.dirname(USTAWIENIA), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, USTAWIENIA)
    except OSError:
        pass  # bez zapisu po prostu nie pamiętamy wyboru


def zapisz_ustawienie(key, value):
    d = _ustawienia()
    d[key] = value
    _zapisz(d)


def ustawienie(key, default=None):
    return _ustawienia().get(key, default)


def ostatni_folder():
    return _ustawienia().get("folder_wynikow") or DOMYSLNY_FOLDER


def zapamietaj_folder(folder):
    zapisz_ustawienie("folder_wynikow", folder)


def folder_magazynu():
    return _ustawienia().get("magazyn") or domyslny_magazyn()


def ustaw_magazyn(text):
    if not text.strip():
        raise ValueError("podaj folder magazynu danych")
    path = os.path.abspath(os.path.expanduser(text.strip()))
    if os.path.exists(path) and not os.path.isdir(path):
        raise ValueError(f"{path} nie jest folderem")
    zapisz_ustawienie("magazyn", path)
    return path


def sprawdz_folder(text):
    if not text.strip():
        raise ValueError("podaj folder na wyniki")
    path = os.path.abspath(os.path.expanduser(text.strip()))
    if os.path.exists(path) and not os.path.isdir(path):
        raise ValueError(f"{path} nie jest folderem")
    return path


def wczytaj_meta(out_dir):
    path = os.path.join(out_dir, "meta.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def zasieg_obszaru(meta):
    """Zasięg danych zapisanego obszaru w PL-1992 (starsze foldery mają tylko narożniki)."""
    if meta.get("data_box"):
        return tuple(meta["data_box"])
    return geo.grow(geo.ll_box_to_2180(tuple(meta["p1"]), tuple(meta["p2"])), 500)


def zapisane_obszary(folder):
    """Obszary wygenerowane wcześniej w folderze: lista metadanych (nazwa, narożniki, warstwy…)."""
    if not os.path.isdir(folder):
        return []
    metas = [wczytaj_meta(os.path.join(folder, d)) for d in sorted(os.listdir(folder))]
    return [m for m in metas if m]


# --- parametry -----------------------------------------------------------------------------------

@dataclass
class Zadanie:
    folder: str               # folder nadrzędny; obszar trafia do podfolderu
    nazwa: str
    p1: tuple
    p2: tuple
    arkusze: list = field(default_factory=list)   # pojedyncze arkusze: "A3"…
    zestawy: list = field(default_factory=list)   # zestawy do sklejenia: (skala, "A4"/"A3")
    warstwy: set = field(default_factory=lambda: set(DOMYSLNE_WARSTWY))
    podklady: list = field(default_factory=lambda: ["skala"])   # klucze z podklady.PO_KLUCZU
    dpi: int = 300
    uzyj_pobranych: bool = True
    legenda: str = None       # None albo klucz z POLOZENIA_LEGENDY
    czarno_biale: bool = False
    obrazy: list = field(default_factory=list)    # skale obrazów z całym obszarem
    obraz_dpi: int = 300
    obraz_formaty: list = field(default_factory=lambda: ["png"])   # klucze z FORMATY_OBRAZU
    obraz_podzial: bool = False   # duże obrazy w częściach do OBRAZ_CZESC_PX

    @property
    def kafle(self):
        """Klucze pokrycia magazynu dla wybranych podkładów zapisywanych w kaflach."""
        return [pk.PO_KLUCZU[k].magazyn for k in self.podklady if pk.PO_KLUCZU[k].magazyn]

    @property
    def slug(self):
        return geo.slugify(self.nazwa)

    @property
    def out_dir(self):
        return os.path.join(self.folder, self.slug)

    @property
    def qgz(self):
        return os.path.join(self.out_dir, f"{self.slug}.qgz")

    def do_slownika(self):
        return {"folder": self.folder, "nazwa": self.nazwa, "rog1": list(self.p1), "rog2": list(self.p2),
                "uzyj_pobranych": self.uzyj_pobranych, **ustawienia_do_slownika(vars(self))}


def ustawienia_do_slownika(u):
    """Sprawdzone ustawienia wydruków (pola Zadania poza folderem, obszarem i doborem danych z magazynu) w postaci
    pliku zadania – to zapisuje profil."""
    return {"arkusze": u["arkusze"], "zestawy": [{"skala": s, "format": p} for s, p in u["zestawy"]],
            "warstwy": sorted(u["warstwy"]), "podklady": u["podklady"], "dpi": u["dpi"], "legenda": u["legenda"],
            "czarno_biale": u["czarno_biale"], "obrazy": u["obrazy"], "obraz_dpi": u["obraz_dpi"],
            "obraz_formaty": u["obraz_formaty"], "obraz_podzial": u["obraz_podzial"]}


def _punkt(v):
    if isinstance(v, (list, tuple)):
        if len(v) != 2:
            raise ValueError("narożnik to dwie liczby: szerokość i długość geograficzna")
        v = f"{v[0]}, {v[1]}"
    return geo.parse_point(str(v))


def sprawdz_obszar(p1, p2):
    w, h = geo.size_km(geo.ll_box_to_2180(p1, p2))
    if w < 0.5 or h < 0.5:
        raise ValueError("prostokąt jest za mały (co najmniej 0,5 km na bok)")
    return w, h


def zadanie_ze_slownika(d):
    """Zadanie z pliku JSON lub z formularza. Brakujące narożniki i warstwy bierze z zapisanego obszaru."""
    folder = sprawdz_folder(d.get("folder") or "")
    nazwa = (d.get("nazwa") or "").strip()
    if not nazwa:
        raise ValueError("podaj nazwę obszaru")
    meta = wczytaj_meta(os.path.join(folder, geo.slugify(nazwa)))
    if d.get("rog1") and d.get("rog2"):
        p1, p2 = _punkt(d["rog1"]), _punkt(d["rog2"])
    elif meta:
        p1, p2 = tuple(meta["p1"]), tuple(meta["p2"])
    else:
        raise ValueError("podaj oba narożniki obszaru")
    sprawdz_obszar(p1, p2)
    return Zadanie(folder, nazwa, p1, p2, uzyj_pobranych=bool(d.get("uzyj_pobranych", True)),
                   **ustawienia_ze_slownika(d, meta))


def ustawienia_ze_slownika(d, meta=None):
    """Sprawdzone ustawienia wydruków (jak w ustawienia_do_slownika). Brakujące warstwy bierze z zapisanego obszaru."""
    arkusze = list(dict.fromkeys(str(a).strip().upper() for a in d.get("arkusze") or []))
    zle = [a for a in arkusze if a not in FORMATY_ARKUSZY]
    if zle:
        raise ValueError(f"nieznany format arkusza: {', '.join(zle)} (dozwolone: {', '.join(FORMATY_ARKUSZY)})")
    zestawy = []
    for z in d.get("zestawy") or []:
        if not z.get("skala"):
            raise ValueError("zestaw bez skali")
        paper = str(z.get("format") or "A3").upper()
        if paper not in FORMATY_ZESTAWOW:
            raise ValueError(f"format kartek zestawu musi być A4 albo A3, a jest {paper}")
        zestawy.append((geo.parse_scale(str(z["skala"])), paper))
    obrazy = list(dict.fromkeys(geo.parse_scale(str(s)) for s in d.get("obrazy") or []))
    if not arkusze and not zestawy and not obrazy:
        raise ValueError("nie wybrano żadnych wydruków (pojedynczych arkuszy, zestawów ani obrazów)")
    formaty = {str(f).strip().lower() for f in d.get("obraz_formaty") or ["png"]}
    zle = formaty - set(FORMATY_OBRAZU)
    if zle:
        raise ValueError(f"nieznany format obrazu: {', '.join(sorted(zle))} (dozwolone: {', '.join(FORMATY_OBRAZU)})")
    if obrazy and not formaty:
        raise ValueError("wybierz format obrazu (PNG albo GeoTIFF)")
    obraz_dpi = int(d.get("obraz_dpi") or 300)
    if obraz_dpi not in DPI_OBRAZU:
        raise ValueError(f"rozdzielczość obrazu musi wynosić {', '.join(map(str, DPI_OBRAZU))} dpi")

    if d.get("warstwy") is not None:
        warstwy = set(d["warstwy"])
        zle = warstwy - set(KLUCZE_WARSTW)
        if zle:
            raise ValueError(f"nieznane warstwy: {', '.join(sorted(zle))}")
    else:
        warstwy = set(meta["layers"]) if meta else set(DOMYSLNE_WARSTWY)
    warstwy = normalizuj(warstwy)
    dpi = int(d.get("dpi") or 300)
    if dpi not in EXPORT_TIME:
        raise ValueError("rozdzielczość musi wynosić 300 albo 600 dpi")
    legenda = d.get("legenda") or None
    # „podklad” z plików zadań sprzed wielokrotnego wyboru podkładów
    podklady = pk.normalizuj(d["podklady"] if d.get("podklady") is not None else d.get("podklad") or "skala")
    if not podklady:
        raise ValueError("wybierz co najmniej jeden podkład")
    if legenda is not None and legenda not in POLOZENIA_LEGENDY:
        raise ValueError(f"nieznane położenie legendy: {legenda} (dozwolone: {', '.join(POLOZENIA_LEGENDY)})")
    return {"arkusze": arkusze, "zestawy": zestawy, "warstwy": warstwy, "podklady": podklady, "dpi": dpi,
            "legenda": legenda, "czarno_biale": bool(d.get("czarno_biale", False)), "obrazy": obrazy,
            "obraz_dpi": obraz_dpi, "obraz_formaty": [f for f in FORMATY_OBRAZU if f in formaty],
            "obraz_podzial": bool(d.get("obraz_podzial"))}


# --- plan ----------------------------------------------------------------------------------------

def file_plan(slug, singles, sets):
    plan = [(f"{slug}_{s.paper}_1-{s.scale}", s) for s in singles]
    for ts in sets:
        n = ts.rows * ts.cols
        plan += [(f"{slug}_zestaw{s.set_nr}_{n}x{s.paper}_1-{s.scale}_arkusz{s.nr:02d}", s) for s in ts.sheets]
    return plan


@dataclass
class Plan:
    box: tuple
    singles: list
    sets: list
    obrazy: list              # geo.Obraz
    files: list               # (nazwa pliku bez rozszerzenia, Sheet)
    data_box: tuple
    need: set                 # opcje wymagające danych
    meta: dict
    magazyn: object
    cells: set                # kwadraty magazynu pod zasięgiem danych
    brak: set                 # kwadraty, w których brakuje danych którejś z wybranych warstw
    brak_kafli: dict          # klucz pokrycia podkładu w kaflach -> liczba kwadratów bez niego
    stan: str                 # data najstarszych danych z magazynu w zasięgu albo None
    zapytania_osm: int

    @property
    def kompletne(self):
        return not self.brak

    def pominiete(self, key):
        """Arkusze i zestawy, których podkład nie obejmuje (za mała skala)."""
        p = pk.PO_KLUCZU[key]
        return ([s for s in self.singles if not pk.pasuje(p, s.scale)],
                [ts for ts in self.sets if not pk.pasuje(p, ts.scale)])

    def liczba_pdf(self, podklady, legenda=None):
        n = 0
        for key in podklady:
            p = pk.PO_KLUCZU[key]
            singles = [s for s in self.singles if pk.pasuje(p, s.scale)]
            sets = [ts for ts in self.sets if pk.pasuje(p, ts.scale)]
            # każdy arkusz to jeden PDF, każdy zestaw (wszystkie kartki i ewentualna legenda) też
            n += len(singles) + len(sets)
        return n

    def liczba_obrazow(self, podklady):
        return sum(pk.pasuje(pk.PO_KLUCZU[key], o.scale) for key in podklady for o in self.obrazy)

    def liczba_wydrukow(self, podklady):
        return self.liczba_pdf(podklady) + self.liczba_obrazow(podklady)

    def czas_eksportu(self, podklady):
        a3_equiv = sum(geo.PAPER[s.paper][0] * geo.PAPER[s.paper][1] / (420 * 297)
                       for key in podklady for _, s in self.files if pk.pasuje(pk.PO_KLUCZU[key], s.scale))
        obrazy = sum(czas_obrazu(o) for key in podklady for o in self.obrazy if pk.pasuje(pk.PO_KLUCZU[key], o.scale))
        # z testów: ok. 45 s na arkusz A3 w wariancie wg skali przy 300 dpi, inne podkłady podobnie
        return {d: max(1, math.ceil((a3_equiv * 45 * EXPORT_TIME[d] + obrazy) / 60)) for d in EXPORT_TIME}


def czas_obrazu(o):
    """Szacowany czas eksportu obrazu z jednym podkładem [s]."""
    w, h = o.size
    return w * h / (420 * 297) * 45 * OBRAZ_CZAS[o.dpi]


def ram_obrazu(o):
    """Szacowana pamięć RAM [MB] potrzebna do eksportu największej części obrazu."""
    return OBRAZ_RAM_MB + max(p.mpx for p in o.parts) * OBRAZ_RAM_NA_MPX


def wolna_pamiec_mb():
    """Dostępna pamięć RAM [MB] albo None, gdy nie da się jej odczytać."""
    if sys.platform == "win32":
        import ctypes

        class Stan(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + \
                       [(n, ctypes.c_ulonglong) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile",
                                                          "ullAvailPageFile", "ullTotalVirtual", "ullAvailVirtual",
                                                          "ullAvailExtendedVirtual")]
        st = Stan()
        st.dwLength = ctypes.sizeof(Stan)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return None
        return st.ullAvailPhys / 1e6
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) / 1e3
    except OSError:
        pass
    return None


def przygotuj(z):
    box = geo.ll_box_to_2180(z.p1, z.p2)
    singles = [geo.plan_single(p, box) for p in z.arkusze]
    sets = [geo.plan_tiles(paper, scale, box, i) for i, (scale, paper) in enumerate(z.zestawy, 1)]
    obrazy = [geo.plan_image(scale, z.obraz_dpi, box, z.obraz_podzial) for scale in z.obrazy]
    sheets = singles + [s for ts in sets for s in ts.sheets]
    data_box = geo.grow(geo.union([s.extent for s in sheets] + [o.extent for o in obrazy]), 500)
    need = z.warstwy & DATA_KEYS
    mag = magazyn.Magazyn(folder_magazynu())
    cells = magazyn.komorki(data_box)
    keys = magazyn.klucze(need)
    brak = set(cells) if keys and not z.uzyj_pobranych else set().union(*(mag.brakujace(k, cells) for k in keys))
    return Plan(box, singles, sets, obrazy, file_plan(z.slug, singles, sets), data_box, need, wczytaj_meta(z.out_dir), mag,
                cells, brak, {k: len(mag.brakujace(k, cells)) for k in magazyn.KAFLE}, mag.stan(keys, cells),
                magazyn.liczba_zapytan_osm(mag, need, cells, not z.uzyj_pobranych))


def orient_pl(o):
    return "poziomo" if o == "landscape" else "pionowo"


def opis_arkusza(s):
    return f"{s.paper}: {orient_pl(s.orientation)}, skala {geo.fmt_scale(s.scale)}"


def opis_zestawu(ts):
    cw, ch = geo.size_km(ts.coverage)
    return (f"{ts.rows * ts.cols} kartek {ts.paper} {orient_pl(ts.orientation)}, "
            f"{ts.cols} kolumn × {ts.rows} rzędów, po sklejeniu mapa {cw:.1f} × {ch:.1f} km")


def mb(x):
    return f"{x / 1000:.1f} GB" if x >= 1000 else f"{x:.0f} MB"


def duzy_obraz(o):
    return len(o.parts) == 1 and o.mpx > geo.OBRAZ_CZESC_PX ** 2 / 1e6


def tys(n):
    return f"{n:,.0f}".replace(",", " ")


def opis_obrazu(o, formaty):
    w, h = o.size
    text = (f"{o.dpi} dpi: {tys(o.width)} × {tys(o.height)} px ({tys(o.mpx)} Mpx), mapa {w / 10:.0f} × {h / 10:.0f} cm, "
            f"{' + '.join(FORMATY_OBRAZU[f] for f in formaty)}, ok. {mb(o.mpx * OBRAZ_MB_NA_MPX * len(formaty))} "
            "na podkład")
    if len(o.parts) > 1:
        text += (f"; {len(o.parts)} części ({o.cols} kolumn × {o.rows} rzędów) do "
                 f"{tys(geo.OBRAZ_CZESC_PX)} × {tys(geo.OBRAZ_CZESC_PX)} px")
        if o.width * o.height > geo.OBRAZ_MAX_PX:
            text += " – za duży na jeden plik, dzielony zawsze"
    return text


def ostrzezenie_obrazu(o):
    wolne = wolna_pamiec_mb()
    return (f"eksport potrzebuje ok. {mb(ram_obrazu(o))} pamięci RAM"
            + (f" (dostępne teraz: {mb(wolne)})" if wolne is not None else "")
            + f" i potrwa ok. {max(1, math.ceil(czas_obrazu(o) / 60))} min na każdy podkład")


def opis_osm(plan):
    return (f"OpenStreetMap: {plan.zapytania_osm} zapytań do Overpass"
            + (" – pobieranie może potrwać kilkanaście minut" if plan.zapytania_osm > 3 else ""))


def opis_kafli(plan, key):
    """Stan podkładu zapisywanego w kaflach magazynu pod zasięgiem danych."""
    if not plan.brak_kafli[key]:
        return "w magazynie"
    tiles, mb, minutes = magazyn.szacuj_kafle(key, plan.brak_kafli[key])
    return f"do pobrania ok. {tiles} kafli, {mb:.0f} MB, {max(1, math.ceil(minutes))} min pobierania"


def opis_podkladu(plan, key):
    p = pk.PO_KLUCZU[key]
    text = p.opis
    if p.magazyn:
        text += f" – {opis_kafli(plan, p.magazyn)}"
    singles, sets = plan.pominiete(key)
    if singles or sets:
        what = [f"arkusz {s.paper} ({geo.fmt_scale(s.scale)})" for s in singles]
        what += [f"zestaw {ts.sheets[0].set_nr} ({geo.fmt_scale(ts.scale)})" for ts in sets]
        text += f"; ! pominięte (skala mniejsza niż {geo.fmt_scale(p.max_skala)}): {', '.join(what)}"
    return text


def opis_danych(z, plan):
    if not plan.need:
        return None
    if not z.uzyj_pobranych:
        text = f"zostaną pobrane od nowa ({len(plan.cells)} kwadratów)"
    elif plan.kompletne:
        return f"Dane: wszystkie są w magazynie (najstarsze z {plan.stan})"
    else:
        text = (f"do pobrania {len(plan.brak)} z {len(plan.cells)} kwadratów"
                + (f", reszta z magazynu (najstarsze z {plan.stan})" if plan.stan else ""))
    return f"Dane: {text}" + (f"; {opis_osm(plan)}" if plan.need & OSM_KEYS and plan.zapytania_osm else "")


def opis(z, plan):
    """Podsumowanie zadania przed uruchomieniem, linia po linii."""
    lines = [f"Wyniki: {z.out_dir}"]
    lines += [f"Arkusz {opis_arkusza(s)}" for s in plan.singles]
    for i, ts in enumerate(plan.sets, 1):
        lines.append(f"Zestaw {i}, {geo.fmt_scale(ts.scale)}: {opis_zestawu(ts)}")
        if ts.rows * ts.cols > DUZO_KARTEK:
            lines.append("  ! To dużo kartek – rozważ mniejszą skalę albo większy format.")
    dw, dh = geo.size_km(plan.data_box)
    lines.append(f"Zasięg danych (wszystkie arkusze + 0,5 km): {dw:.1f} × {dh:.1f} km ({dw * dh:.0f} km²), "
                 f"{len(plan.cells)} kwadratów magazynu po ok. {magazyn.CELL_KM:.0f} km")
    lines.append(f"Magazyn danych: {plan.magazyn.folder}")
    dane = opis_danych(z, plan)
    if dane:
        lines.append(dane)
    lines += [f"Podkład: {opis_podkladu(plan, k)}" for k in z.podklady]
    if z.legenda:
        if z.legenda == geo.LEGENDA_KARTKA:
            extra = "; w PDF zestawu legenda to ostatnia strona" if plan.sets else ""
        else:
            extra = ", przy zestawach osobna kartka na końcu PDF zestawu" if plan.sets else ""
        lines.append(f"Legenda: {POLOZENIA_LEGENDY[z.legenda]}{extra}")
    for o in plan.obrazy:
        lines.append(f"Obraz {geo.fmt_scale(o.scale)}, {opis_obrazu(o, z.obraz_formaty)}")
        if duzy_obraz(o):
            lines.append(f"  ! Duży obraz: {ostrzezenie_obrazu(o)}. Rozważ dzielenie na części.")
    if z.czarno_biale:
        lines.append("Wydruki czarno-białe (skala szarości)")
    co = []
    if plan.liczba_pdf(z.podklady):
        co.append(f"{plan.liczba_pdf(z.podklady)} plików PDF, {z.dpi} dpi")
    if plan.liczba_obrazow(z.podklady):
        co.append(f"obrazy: {plan.liczba_obrazow(z.podklady)}"
                  + (" (legenda w osobnym pliku PNG)" if z.legenda == geo.LEGENDA_KARTKA else ""))
    lines.append(f"Wydruki: {', '.join(co) or 'brak'}, eksport ok. {plan.czas_eksportu(z.podklady)[z.dpi]} min")
    return lines


def do_pobrania_mb(z, plan):
    """Szacowany przyrost magazynu po pobraniu brakujących danych."""
    mb = 0
    for o in plan.need:
        keys = magazyn.klucze({o})
        brak = set(plan.cells) if not z.uzyj_pobranych else set().union(
            *(plan.magazyn.brakujace(k, plan.cells) for k in keys))
        mb += len(brak) * MB_NA_KWADRAT.get(o, MB_NA_KWADRAT_INNE)
    for k in z.kafle:
        mb += magazyn.szacuj_kafle(k, plan.brak_kafli[k])[1]
    return mb


def wolne_mb(folder):
    while not os.path.isdir(folder):
        folder = os.path.dirname(folder)
    return shutil.disk_usage(folder).free / 1e6


def pytania(z, plan):
    """Pytania do potwierdzenia przed startem: (treść, domyślna odpowiedź). Odpowiedź „nie” przerywa generowanie."""
    out = []
    if not plan.liczba_wydrukow(z.podklady):
        out.append(("Żaden wydruk nie pasuje do wybranych podkładów (za mała skala), powstanie tylko projekt QGIS. "
                    "Kontynuować?", False))
    if os.path.exists(z.qgz):
        out.append((f"Projekt QGIS {z.qgz} już istnieje. Zostanie nadpisany, a zmiany wprowadzone w nim ręcznie "
                    "przepadną. Nadpisać?", False))
    for o in plan.obrazy:
        if duzy_obraz(o):
            wolne = wolna_pamiec_mb()
            malo = wolne is not None and ram_obrazu(o) > wolne
            out.append((f"Obraz {geo.fmt_scale(o.scale)} ma {tys(o.width)} × {tys(o.height)} px ({tys(o.mpx)} Mpx): "
                        f"{ostrzezenie_obrazu(o)}." + (" To może być za mało pamięci." if malo else "")
                        + f" Można go podzielić na części do {tys(geo.OBRAZ_CZESC_PX)} × {tys(geo.OBRAZ_CZESC_PX)} px "
                        "(opcja dzielenia obrazów). Kontynuować bez dzielenia?", not malo))
    do_pobrania = do_pobrania_mb(z, plan)
    if do_pobrania:
        # zapas na niedokładny szacunek (gęstość danych OSM bywa różna) i pliki pośrednie pobierania
        potrzeba = do_pobrania * 1.5 + 50
        wolne = wolne_mb(plan.magazyn.folder)
        brak = " To może być za mało." if wolne < potrzeba else ""
        out.append((f"Do pobrania ok. {do_pobrania:.0f} MB. Z zapasem potrzeba {potrzeba:.0f} MB wolnego miejsca na dysku "
                    f"z magazynem danych ({plan.magazyn.folder}), wolne jest {wolne:.0f} MB.{brak} "
                    "Czy jest tyle miejsca i pobrać dane?", not brak))
    return out


# --- wykonanie -----------------------------------------------------------------------------------

def header(text):
    print(f"\n=== {text} ===")


ZRODLA_POZIOMIC = {
    # pełne brzmienie wymagane licencją; dłuższy opis program drukuje mniejszym pismem
    "eu-dem": "poziomice: Mapzen Terrain Tiles, produced using Copernicus data and information funded by the "
              "European Union – EU-DEM layers",
    "copernicus": "poziomice: produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and "
                  "Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved",
}


def attribution(keys, date, podklad, poziomice=()):
    parts = [podklad.zrodlo] if podklad.zrodlo else []
    if "cieniowanie" in keys and (not podklad.zrodlo or "GUGiK" not in podklad.zrodlo):
        parts.append("cieniowanie terenu © GUGiK")
    if keys & GDOS_KEYS:
        parts.append("formy ochrony przyrody: GDOŚ")
    if keys & (BDL_KEYS | DRZEWOSTANY_KEYS):
        parts.append("Lasy Państwowe (Bank Danych o Lasach)")
    if keys & OSM_KEYS:
        parts.append("© współtwórcy OpenStreetMap (ODbL)")
    parts += [ZRODLA_POZIOMIC[z] for z in sorted(poziomice)]
    return " · ".join(parts + [f"stan danych {date}", "PL-1992"])


def uruchom_qgis():
    """Start QGIS bez okna. Sprawdza wersję i dostawców danych, zanim cokolwiek zostanie pobrane."""
    from qgis.core import Qgis, QgsApplication, QgsProviderRegistry
    if Qgis.QGIS_VERSION_INT >= 40000:
        raise SystemExit(f"QGIS {Qgis.QGIS_VERSION} nie jest jeszcze obsługiwany – program wymaga QGIS 3.x "
                         "(zalecany 3.44 LTR).")
    app = QgsApplication([], False)
    app.initQgis()
    # przy złej ścieżce QGIS (QGIS_PREFIX_PATH) warstwy byłyby po cichu pomijane i mapy wyszłyby puste
    missing = {"wms", "ogr", "gdal"} - set(QgsProviderRegistry.instance().providerList())
    if missing:
        raise SystemExit(f"QGIS nie wczytał dostawców danych: {', '.join(sorted(missing))}. "
                         f"Sprawdź QGIS_PREFIX_PATH (teraz: {QgsApplication.prefixPath()}).")
    print(f"  QGIS {Qgis.QGIS_VERSION}")
    return app


def zapisz_zadanie(z):
    os.makedirs(z.out_dir, exist_ok=True)
    with open(os.path.join(z.out_dir, "zadanie.json"), "w", encoding="utf-8") as f:
        json.dump(z.do_slownika(), f, ensure_ascii=False, indent=1)


def wykonaj(z, plan):
    header("Start")
    app = uruchom_qgis()  # noqa: F841 – aplikacja QGIS musi żyć do końca eksportu
    zapamietaj_folder(z.folder)
    out_dir, slug, mag = z.out_dir, z.slug, plan.magazyn
    date = datetime.date.today().isoformat()
    zapisz_zadanie(z)
    print(f"  Magazyn danych: {mag.folder}")

    header("Dane")
    keys = magazyn.klucze(plan.need)
    if not z.uzyj_pobranych and keys:
        print("  usuwanie z magazynu dotychczasowych danych tego zasięgu")
        magazyn.wyczysc(mag, plan.data_box, keys)
    failed = magazyn.pobierz(mag, plan.need, plan.data_box, z.kafle, date)
    podklady = []   # (Podklad, plik VRT albo None)
    for key in z.podklady:
        p = pk.PO_KLUCZU[key]
        if not plan.liczba_wydrukow([key]):
            print(f"  ! {p.label}: żaden wydruk nie mieści się w zakresie skal – pomijam ten podkład")
            continue
        if p.magazyn and mag.brakujace(p.magazyn, plan.cells):
            print(f"  ! {p.label}: niepełne dane w magazynie – pomijam ten podkład")
            continue
        podklady.append((p, mag.vrt(p.magazyn) if p.magazyn else None))
    if not podklady and any(pk.PO_KLUCZU[k].magazyn for k in z.podklady):
        print("  Wydruki powstaną z podkładem dobranym do skali.")
        podklady = [(pk.PO_KLUCZU["skala"], None)]
    complete = {o for o in plan.need if not any(mag.brakujace(k, plan.cells) for k in magazyn.klucze({o}))}
    stan = mag.stan(magazyn.klucze(complete), plan.cells) or date
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"name": z.nazwa, "p1": z.p1, "p2": z.p2, "layers": sorted(z.warstwy),
                   "data_box": plan.data_box, "date": stan}, f, ensure_ascii=False, indent=1)

    header("Projekt QGIS i wydruki")
    import projekt
    import wydruki
    qgz = z.qgz
    proj = projekt.zbuduj_projekt(qgz, mag.gpkg, magazyn.warstwy_gpkg(plan.need), podklady,
                                  "cieniowanie" in z.warstwy, plan.box, z.nazwa, z.czarno_biale,
                                  filtry(z.warstwy))
    print(f"  Projekt: {qgz}")
    # wcześniejsze wydruki zostają; nadpisywane są tylko pliki o tej samej nazwie
    zrodla = complete | ({"cieniowanie"} & z.warstwy)
    poziomice = magazyn.zrodla_poziomic(mag, plan.cells) if "poziomice" in complete else set()
    done = wydruki.generuj(proj, plan.files, plan.sets, out_dir, slug, z.nazwa,
                           "siatka" in z.warstwy, "siatka_geo" in z.warstwy,
                           [(p, attribution(zrodla, stan, p, poziomice)) for p, _ in podklady],
                           z.dpi, z.legenda, z.czarno_biale, plan.obrazy, z.obraz_formaty)

    header("Gotowe")
    pdf = sum(p.endswith(".pdf") for p in done)
    print(f"  {pdf} plików PDF" + (f", {len(done) - pdf} plików obrazów" if len(done) > pdf else "")
          + f" w {os.path.join(out_dir, 'wydruki')}")
    if pdf:
        print("  Drukuj w rzeczywistym rozmiarze (100%), bez dopasowania do strony.")
    if failed:
        print(f"  ! Nie pobrano: {', '.join(failed)} – tych danych brakuje na mapach. Uruchom ponownie później, "
              "program dobierze tylko brakujące.")
