"""Zadanie generowania map: parametry, plan z szacunkami i wykonanie. Wspólne dla wersji z oknem i bez okna."""
import datetime
import json
import math
import os
import shutil
from dataclasses import dataclass, field

import geo
import pobieranie
from warstwy import OPCJE, GDOS_LAYERS, OSM_KEYS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOMYSLNY_FOLDER = os.path.join(ROOT, "obszary")
USTAWIENIA = os.path.join(ROOT, "ustawienia.json")

BDL_KEYS = {"zanocuj", "szlaki", "sciezki_dydaktyczne", "baza_lp"}
DRZEWOSTANY_KEYS = {"drzewostany"}
DATA_KEYS = set(GDOS_LAYERS) | OSM_KEYS | BDL_KEYS | DRZEWOSTANY_KEYS  # opcje wymagające pobrania danych
KLUCZE_WARSTW = [o.key for o in OPCJE]
DOMYSLNE_WARSTWY = {o.key for o in OPCJE if o.default}
FORMATY_ARKUSZY = ("A3", "A2", "A1", "A0")
FORMATY_ZESTAWOW = ("A4", "A3")
# położenie legendy na pojedynczych arkuszach
ROGI_LEGENDY = {"lg": "lewy górny róg", "pg": "prawy górny róg", "ld": "lewy dolny róg", "pd": "prawy dolny róg"}
DUZO_KARTEK = 40
# względny czas eksportu i rozmiar PDF przy 600 dpi (pomiar: arkusz A3)
EXPORT_TIME = {300: 1, 600: 2.5}
SIZE_600 = "3–4"


# --- ustawienia i folder wyników -----------------------------------------------------------------

def ostatni_folder():
    try:
        with open(USTAWIENIA, encoding="utf-8") as f:
            return json.load(f)["folder_wynikow"]
    except (OSError, ValueError, KeyError):
        return DOMYSLNY_FOLDER


def zapamietaj_folder(folder):
    try:
        with open(USTAWIENIA, "w", encoding="utf-8") as f:
            json.dump({"folder_wynikow": folder}, f, ensure_ascii=False, indent=1)
    except OSError:
        pass  # folder programu może być tylko do odczytu – wtedy po prostu nie pamiętamy wyboru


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
    podklad_10k: bool = False
    dpi: int = 300
    uzyj_pobranych: bool = True
    legenda: str = None       # None albo róg z ROGI_LEGENDY

    @property
    def slug(self):
        return geo.slugify(self.nazwa)

    @property
    def out_dir(self):
        return os.path.join(self.folder, self.slug)

    def do_slownika(self):
        return {"folder": self.folder, "nazwa": self.nazwa, "rog1": list(self.p1), "rog2": list(self.p2),
                "arkusze": self.arkusze, "zestawy": [{"skala": s, "format": p} for s, p in self.zestawy],
                "warstwy": sorted(self.warstwy), "podklad_10k": self.podklad_10k, "dpi": self.dpi,
                "uzyj_pobranych": self.uzyj_pobranych, "legenda": self.legenda}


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
    if not arkusze and not zestawy:
        raise ValueError("nie wybrano żadnych wydruków (pojedynczych arkuszy ani zestawów)")

    if d.get("warstwy") is not None:
        warstwy = set(d["warstwy"])
        zle = warstwy - set(KLUCZE_WARSTW)
        if zle:
            raise ValueError(f"nieznane warstwy: {', '.join(sorted(zle))}")
    else:
        warstwy = set(meta["layers"]) if meta else set(DOMYSLNE_WARSTWY)
    dpi = int(d.get("dpi") or 300)
    if dpi not in EXPORT_TIME:
        raise ValueError("rozdzielczość musi wynosić 300 albo 600 dpi")
    legenda = d.get("legenda") or None
    if legenda is not None and legenda not in ROGI_LEGENDY:
        raise ValueError(f"nieznane położenie legendy: {legenda} (dozwolone: {', '.join(ROGI_LEGENDY)})")
    return Zadanie(folder, nazwa, p1, p2, arkusze, zestawy, warstwy, bool(d.get("podklad_10k", False)), dpi,
                   bool(d.get("uzyj_pobranych", True)), legenda)


# --- plan ----------------------------------------------------------------------------------------

def covers(outer, inner):
    return outer[0] <= inner[0] and outer[1] <= inner[1] and outer[2] >= inner[2] and outer[3] >= inner[3]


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
    files: list               # (nazwa pliku bez rozszerzenia, Sheet)
    data_box: tuple
    ll: tuple
    need: set
    meta: dict
    reuse_possible: bool      # zapisane dane obejmują zasięg i wszystkie warstwy
    have_10k: bool            # zapisany podkład 1:10 000 obejmuje zasięg

    def liczba_pdf(self, with_10k, legenda=None):
        # przy legendzie każdy zestaw dostaje dodatkową kartkę z legendą
        return (len(self.files) + (len(self.sets) if legenda else 0)) * (2 if with_10k else 1)

    def czas_eksportu(self, with_10k):
        a3_equiv = sum(geo.PAPER[s.paper][0] * geo.PAPER[s.paper][1] / (420 * 297) for _, s in self.files)
        # z testów: ok. 45 s na arkusz A3 w wariancie wg skali przy 300 dpi, drugi wariant podobnie
        return {d: max(1, math.ceil(a3_equiv * 45 * EXPORT_TIME[d] * (2 if with_10k else 1) / 60))
                for d in EXPORT_TIME}


def przygotuj(z):
    box = geo.ll_box_to_2180(z.p1, z.p2)
    singles = [geo.plan_single(p, box) for p in z.arkusze]
    sets = [geo.plan_tiles(paper, scale, box, i) for i, (scale, paper) in enumerate(z.zestawy, 1)]
    sheets = singles + [s for ts in sets for s in ts.sheets]
    data_box = geo.grow(geo.union([s.extent for s in sheets]), 500)
    meta = wczytaj_meta(z.out_dir)
    need = z.warstwy & DATA_KEYS
    gpkg = os.path.join(z.out_dir, "dane", "obszar.gpkg")
    topo10k = os.path.join(z.out_dir, "dane", "topo_10k.tif")
    reuse = bool(meta and os.path.exists(gpkg) and covers(meta["data_box"], data_box)
                 and need <= set(meta["downloaded"]))
    have_10k = bool(meta and meta.get("box_10k") and os.path.exists(topo10k) and covers(meta["box_10k"], data_box))
    return Plan(box, singles, sets, file_plan(z.slug, singles, sets), data_box, geo.box_2180_to_ll(data_box),
                need, meta, reuse, have_10k)


def orient_pl(o):
    return "poziomo" if o == "landscape" else "pionowo"


def opis_arkusza(s):
    return f"{s.paper}: {orient_pl(s.orientation)}, skala {geo.fmt_scale(s.scale)}"


def opis_zestawu(ts):
    cw, ch = geo.size_km(ts.coverage)
    return (f"{ts.rows * ts.cols} kartek {ts.paper} {orient_pl(ts.orientation)}, "
            f"{ts.cols} kolumn × {ts.rows} rzędów, po sklejeniu mapa {cw:.1f} × {ch:.1f} km")


def opis_osm(plan):
    dw, dh = geo.size_km(plan.data_box)
    return (f"OpenStreetMap: {len(pobieranie.chunks(plan.ll))} zapytań do Overpass"
            + (" – duży obszar, pobieranie może potrwać kilkanaście minut" if dw * dh > 5000 else ""))


def opis_10k(plan):
    tiles, mb, minutes = pobieranie.szacuj_10k(plan.data_box)
    return f"ok. {tiles} kafli, {mb:.0f} MB, {max(1, math.ceil(minutes))} min pobierania"


def opis(z, plan):
    """Podsumowanie zadania przed uruchomieniem, linia po linii."""
    lines = [f"Wyniki: {z.out_dir}"]
    lines += [f"Arkusz {opis_arkusza(s)}" for s in plan.singles]
    for i, ts in enumerate(plan.sets, 1):
        lines.append(f"Zestaw {i}, {geo.fmt_scale(ts.scale)}: {opis_zestawu(ts)}")
        if ts.rows * ts.cols > DUZO_KARTEK:
            lines.append("  ! To dużo kartek – rozważ mniejszą skalę albo większy format.")
    dw, dh = geo.size_km(plan.data_box)
    lines.append(f"Zasięg danych (wszystkie arkusze + 0,5 km): {dw:.1f} × {dh:.1f} km ({dw * dh:.0f} km²)")
    if z.uzyj_pobranych and plan.reuse_possible:
        lines.append(f"Dane: zostaną użyte dane pobrane {plan.meta['date']}")
    elif plan.need:
        lines.append("Dane: zostaną pobrane" + (f"; {opis_osm(plan)}" if plan.need & OSM_KEYS else ""))
    if plan.have_10k:
        lines.append("Podkład 1:10 000: już pobrany" + ("" if z.podklad_10k else " (niewybrany)"))
    else:
        lines.append(f"Podkład 1:10 000: {'do pobrania' if z.podklad_10k else 'niewybrany'} – {opis_10k(plan)}")
    if z.legenda:
        lines.append(f"Legenda: {ROGI_LEGENDY[z.legenda]}" + (", przy zestawach osobna kartka" if plan.sets else ""))
    lines.append(f"Wydruki: {plan.liczba_pdf(z.podklad_10k, z.legenda)} plików PDF, {z.dpi} dpi, "
                 f"eksport ok. {plan.czas_eksportu(z.podklad_10k)[z.dpi]} min")
    return lines


# --- wykonanie -----------------------------------------------------------------------------------

def header(text):
    print(f"\n=== {text} ===")


def attribution(keys, date):
    parts = ["Podkład © GUGiK"]
    if keys & set(GDOS_LAYERS):
        parts.append("formy ochrony przyrody: GDOŚ")
    if keys & (BDL_KEYS | DRZEWOSTANY_KEYS):
        parts.append("Lasy Państwowe (Bank Danych o Lasach)")
    if keys & OSM_KEYS:
        parts.append("© współtwórcy OpenStreetMap (ODbL)")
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


def wykonaj(z, plan):
    header("Start")
    app = uruchom_qgis()  # noqa: F841 – aplikacja QGIS musi żyć do końca eksportu
    zapamietaj_folder(z.folder)
    out_dir, slug, meta = z.out_dir, z.slug, plan.meta
    data_box, ll, need = plan.data_box, plan.ll, plan.need
    reuse = z.uzyj_pobranych and plan.reuse_possible
    with_10k = z.podklad_10k
    download_10k = with_10k and not plan.have_10k
    meta_path = os.path.join(out_dir, "meta.json")
    gpkg = os.path.join(out_dir, "dane", "obszar.gpkg")
    topo10k = os.path.join(out_dir, "dane", "topo_10k.tif")
    date = datetime.date.today().isoformat()
    os.makedirs(os.path.join(out_dir, "dane"), exist_ok=True)
    failed = []
    if not reuse:
        if meta:
            # przerwane pobieranie zostawiłoby niepełny GeoPackage, który kolejne uruchomienie uznałoby za kompletny
            meta["downloaded"] = []
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=1)
        header("Pobieranie danych")
        raw = os.path.join(out_dir, "dane", "zrodla")
        shutil.rmtree(raw, ignore_errors=True)
        os.makedirs(raw)
        if os.path.exists(gpkg):
            os.remove(gpkg)
        steps = [
            ("formy ochrony przyrody (GDOŚ)", need & set(GDOS_LAYERS),
             lambda k: pobieranie.pobierz_gdos(sorted(k), data_box, raw, gpkg)),
            ("Lasy Państwowe (BDL)", need & BDL_KEYS, lambda k: pobieranie.pobierz_bdl(sorted(k), ll, raw, gpkg)),
            ("OpenStreetMap", need & OSM_KEYS, lambda k: pobieranie.pobierz_osm(k, ll, raw, gpkg)),
            ("gatunki drzew (BDL)", need & DRZEWOSTANY_KEYS,
             lambda k: pobieranie.pobierz_drzewostany(ll, data_box, raw, gpkg)),
        ]
        for label, keys, fn in steps:
            if not keys:
                continue
            print(f"  {label}")
            try:
                fn(keys)
            except Exception as e:  # jedno niedostępne źródło nie powinno przerywać całej mapy
                print(f"  ! Nie udało się pobrać: {label}: {e}")
                failed.append(label)
        downloaded = sorted(need - {k for lbl, ks, _ in steps if lbl in failed for k in ks})
    else:
        downloaded = meta["downloaded"]
    if download_10k:
        print("  podkład 1:10 000 (GUGiK)")
        try:
            pobieranie.pobierz_10k(data_box, topo10k)
        except Exception as e:
            print(f"  ! Nie udało się pobrać podkładu 1:10 000: {e}")
            failed.append("podkład 1:10 000")
            with_10k = False

    if download_10k and with_10k:
        box_10k = data_box
    else:
        box_10k = meta.get("box_10k") if plan.have_10k else None
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({"name": z.nazwa, "p1": z.p1, "p2": z.p2, "layers": sorted(z.warstwy), "downloaded": downloaded,
                   "data_box": data_box if not reuse else meta["data_box"],
                   "date": date if not reuse else meta["date"],
                   "box_10k": box_10k},
                  f, ensure_ascii=False, indent=1)

    header("Projekt QGIS i wydruki")
    import projekt
    import wydruki
    qgz = os.path.join(out_dir, f"{slug}.qgz")
    proj = projekt.zbuduj_projekt(qgz, gpkg, topo10k if with_10k else None, "cieniowanie" in z.warstwy, plan.box,
                                  z.nazwa)
    print(f"  Projekt: {qgz}")
    # wcześniejsze wydruki zostają; nadpisywane są tylko pliki o tej samej nazwie
    os.makedirs(os.path.join(out_dir, "podglad"), exist_ok=True)
    done = wydruki.generuj(proj, plan.files, plan.sets if z.legenda else [], out_dir, slug, z.nazwa,
                           attribution(set(downloaded) | ({"cieniowanie"} & z.warstwy), meta["date"] if reuse else date),
                           "siatka" in z.warstwy, "siatka_geo" in z.warstwy, with_10k, z.dpi, z.legenda)

    header("Gotowe")
    print(f"  {len(done)} plików PDF w {os.path.join(out_dir, 'wydruki')}")
    print(f"  Podglądy PNG: {os.path.join(out_dir, 'podglad')}")
    print("  Drukuj w rzeczywistym rozmiarze (100%), bez dopasowania do strony.")
    if failed:
        print(f"  ! Nie pobrano: {', '.join(failed)} – tych warstw brakuje na mapach. Uruchom ponownie później.")
