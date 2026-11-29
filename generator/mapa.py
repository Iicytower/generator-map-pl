"""Generator map turystycznych dla dowolnego prostokąta w Polsce.

Uruchomienie: generator/mapa.sh  (pyta krok po kroku i zapisuje wyniki w obszary/<nazwa>/)
"""
import datetime
import json
import math
import os
import shutil
import sys

try:
    import readline  # noqa: F401 – edycja wpisywanego tekstu strzałkami
except ImportError:
    pass

import geo
import pobieranie
from warstwy import OPCJE, GDOS_LAYERS, OSM_KEYS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BDL_KEYS = {"zanocuj", "szlaki", "sciezki_dydaktyczne", "baza_lp"}
DATA_KEYS = set(GDOS_LAYERS) | OSM_KEYS | BDL_KEYS  # opcje wymagające pobrania danych
# względny czas eksportu i rozmiar PDF przy 600 dpi (pomiar: arkusz A3)
EXPORT_TIME = {300: 1, 600: 2.5}
SIZE_600 = "3–4"


# --- pytania -------------------------------------------------------------------------------------

def ask(prompt, default=""):
    try:
        ans = input(prompt).strip()
    except EOFError:
        print()
        sys.exit("Brak odpowiedzi – przerywam.")
    return ans or default


def ask_yn(prompt, default):
    hint = "[T/n]" if default else "[t/N]"
    while True:
        a = ask(f"{prompt} {hint}: ").lower()
        if not a:
            return default
        if a in ("t", "tak", "y", "yes"):
            return True
        if a in ("n", "nie", "no"):
            return False
        print("  Odpowiedz t (tak) albo n (nie).")


def ask_parsed(prompt, parser, default=None):
    while True:
        a = ask(prompt)
        if not a and default is not None:
            return default
        try:
            return parser(a)
        except ValueError as e:
            print(f"  ! {e}")


def parse_paper(text):
    if text.upper() not in ("A3", "A4"):
        raise ValueError("wpisz A4 albo A3")
    return text.upper()


def parse_name(text):
    if not text:
        raise ValueError("podaj nazwę")
    return text


def header(text):
    print(f"\n=== {text} ===")


# --- kroki ---------------------------------------------------------------------------------------

def parse_dpi(text):
    if text.strip() not in ("300", "600"):
        raise ValueError("Wpisz 300 albo 600.")
    return int(text)


def ask_area(meta):
    if meta and ask_yn(f"Folder już istnieje. Użyć zapisanego prostokąta "
                       f"({meta['p1'][0]:.4f}, {meta['p1'][1]:.4f} – {meta['p2'][0]:.4f}, {meta['p2'][1]:.4f})?", True):
        return tuple(meta["p1"]), tuple(meta["p2"])
    print("Podaj dwa przeciwległe narożniki prostokąta, np. 51.70, 21.20 (jak z Google Maps)\n"
          "albo w stopniach, minutach i sekundach, np. 51°42'00\"N 21°12'00\"E.")
    while True:
        p1 = ask_parsed("  Pierwszy narożnik: ", geo.parse_point)
        p2 = ask_parsed("  Drugi narożnik:    ", geo.parse_point)
        box = geo.ll_box_to_2180(p1, p2)
        w, h = geo.size_km(box)
        if w < 0.5 or h < 0.5:
            print("  ! Prostokąt jest za mały (co najmniej 0,5 km na bok). Podaj narożniki jeszcze raz.")
            continue
        print(f"  Obszar: od {min(p1[0], p2[0]):.4f} do {max(p1[0], p2[0]):.4f} N, "
              f"od {min(p1[1], p2[1]):.4f} do {max(p1[1], p2[1]):.4f} E – {w:.1f} × {h:.1f} km ({w * h:.0f} km²)")
        if ask_yn("  Zgadza się?", True):
            return p1, p2


def orient_pl(o):
    return "poziomo" if o == "landscape" else "pionowo"


def ask_products(box):
    singles, sets = [], []
    header("Pojedyncze arkusze z całym obszarem")
    while True:
        a = ask("Formaty oddzielone przecinkami (A3, A2, A1, A0) albo Enter, aby pominąć: ").upper()
        papers = [p.strip() for p in a.replace(";", ",").replace(" ", ",").split(",") if p.strip()]
        bad = [p for p in papers if p not in ("A3", "A2", "A1", "A0")]
        if bad:
            print(f"  ! Nieznany format: {', '.join(bad)}")
            continue
        break
    for p in dict.fromkeys(papers):
        s = geo.plan_single(p, box)
        print(f"  {p}: {orient_pl(s.orientation)}, skala {geo.fmt_scale(s.scale)}")
        singles.append(s)

    header("Zestawy kartek do sklejenia")
    while ask_yn("Dodać zestaw?" if not sets else "Dodać kolejny zestaw?", not singles and not sets):
        scale = ask_parsed("  Skala (np. 1:25 000, 25000 albo 25k): ", geo.parse_scale)
        paper = ask_parsed("  Format kartek, A4 czy A3 [A3]: ", parse_paper, "A3")
        ts = geo.plan_tiles(paper, scale, box, len(sets) + 1)
        cw, ch = geo.size_km(ts.coverage)
        print(f"  {ts.rows * ts.cols} kartek {paper} {orient_pl(ts.orientation)}, "
              f"{ts.cols} kolumn × {ts.rows} rzędów, po sklejeniu mapa {cw:.1f} × {ch:.1f} km")
        if ts.rows * ts.cols > 40:
            print("  ! To dużo kartek – rozważ mniejszą skalę albo większy format.")
        if ask_yn("  Zatwierdzić ten zestaw?", True):
            sets.append(ts)
    return singles, sets


def ask_layers(selected):
    header("Warstwy")
    while True:
        group = None
        for i, o in enumerate(OPCJE, 1):
            if o.group != group:
                group = o.group
                print(f"  {group}:")
            print(f"    {i:2d}. [{'x' if o.key in selected else ' '}] {o.label}")
        a = ask("Numery do włączenia/wyłączenia (np. 4 5 17) albo Enter, aby zatwierdzić: ")
        if not a:
            return selected
        for tok in a.replace(",", " ").split():
            if tok.isdigit() and 1 <= int(tok) <= len(OPCJE):
                key = OPCJE[int(tok) - 1].key
                selected ^= {key}
            else:
                print(f"  ! Pomijam „{tok}”")


def attribution(keys, date):
    parts = ["Podkład © GUGiK"]
    if keys & set(GDOS_LAYERS):
        parts.append("formy ochrony przyrody: GDOŚ")
    if keys & BDL_KEYS:
        parts.append("Lasy Państwowe (Bank Danych o Lasach)")
    if keys & OSM_KEYS:
        parts.append("© współtwórcy OpenStreetMap (ODbL)")
    return " · ".join(parts + [f"stan danych {date}", "PL-1992"])


def covers(outer, inner):
    return outer[0] <= inner[0] and outer[1] <= inner[1] and outer[2] >= inner[2] and outer[3] >= inner[3]


def file_plan(slug, singles, sets):
    plan = [(f"{slug}_{s.paper}_1-{s.scale}", s) for s in singles]
    for ts in sets:
        n = ts.rows * ts.cols
        plan += [(f"{slug}_zestaw{s.set_nr}_{n}x{s.paper}_1-{s.scale}_arkusz{s.nr:02d}", s) for s in ts.sheets]
    return plan


# --- główny przebieg ------------------------------------------------------------------------------

def main():
    print("Generator map turystycznych (dane: GUGiK, GDOŚ, Lasy Państwowe, OpenStreetMap)")
    header("Obszar")
    name = ask_parsed("Nazwa obszaru (np. Kozienice wschód): ", parse_name)
    slug = geo.slugify(name)
    out_dir = os.path.join(ROOT, "obszary", slug)
    meta_path = os.path.join(out_dir, "meta.json")
    meta = json.load(open(meta_path, encoding="utf-8")) if os.path.exists(meta_path) else None
    print(f"  Wyniki: {out_dir}")
    p1, p2 = ask_area(meta)
    box = geo.ll_box_to_2180(p1, p2)

    singles, sets = ask_products(box)
    if not singles and not sets:
        sys.exit("Nie wybrano żadnych wydruków – koniec.")

    selected = ask_layers(set(meta["layers"]) if meta else {o.key for o in OPCJE if o.default})

    sheets = singles + [s for ts in sets for s in ts.sheets]
    data_box = geo.grow(geo.union([s.extent for s in sheets]), 500)
    ll = geo.box_2180_to_ll(data_box)
    need = selected & DATA_KEYS
    dw, dh = geo.size_km(data_box)

    header("Podsumowanie")
    print(f"  Zasięg danych (wszystkie arkusze + 0,5 km): {dw:.1f} × {dh:.1f} km ({dw * dh:.0f} km²)")
    gpkg = os.path.join(out_dir, "dane", "obszar.gpkg")
    reuse = bool(meta and os.path.exists(gpkg) and covers(meta["data_box"], data_box)
                 and need <= set(meta["downloaded"]))
    if reuse:
        reuse = ask_yn(f"  Dane pobrane {meta['date']} obejmują ten zasięg. Użyć ich zamiast pobierać od nowa?", True)
    if not reuse:
        if need & OSM_KEYS:
            print(f"  OpenStreetMap: {len(pobieranie.chunks(ll))} zapytań do Overpass"
                  + (" – duży obszar, pobieranie może potrwać kilkanaście minut" if dw * dh > 5000 else ""))

    topo10k = os.path.join(out_dir, "dane", "topo_10k.tif")
    have_10k = bool(meta and meta.get("box_10k") and os.path.exists(topo10k) and covers(meta["box_10k"], data_box))
    if have_10k:
        with_10k = ask_yn("  Podkład 1:10 000 jest już pobrany. Zrobić też wariant wydruków z tym podkładem?", True)
        download_10k = False
    else:
        tiles, mb, minutes = pobieranie.szacuj_10k(data_box)
        print(f"  Podkład 1:10 000 (wygląd jak przy dużym przybliżeniu): ok. {tiles} kafli, "
              f"{mb:.0f} MB, {max(1, math.ceil(minutes))} min pobierania")
        with_10k = download_10k = ask_yn("  Pobrać go i zrobić drugi wariant wydruków?", False)

    plan = file_plan(slug, singles, sets)
    n_pdf = len(plan) * (2 if with_10k else 1)
    a3_equiv = sum(geo.PAPER[s.paper][0] * geo.PAPER[s.paper][1] / (420 * 297) for _, s in plan)
    # z testów: ok. 45 s na arkusz A3 w wariancie wg skali przy 300 dpi, drugi wariant podobnie
    est = {d: max(1, math.ceil(a3_equiv * 45 * EXPORT_TIME[d] * (2 if with_10k else 1) / 60)) for d in EXPORT_TIME}
    print(f"  Wydruki: {n_pdf} plików PDF")
    print(f"  Rozdzielczość: 300 dpi – eksport ok. {est[300]} min; 600 dpi – ostrzejszy podkład, "
          f"pliki ok. {SIZE_600}× większe, eksport ok. {est[600]} min.\n"
          "  Przy 600 dpi wariant wg skali dostaje dokładniejszą mapę GUGiK (inny wygląd niż przy 300 dpi).")
    dpi = ask_parsed("  Rozdzielczość wydruków, 300 albo 600 [300]: ", parse_dpi, 300)
    if not ask_yn("Rozpocząć?", True):
        sys.exit("Przerwano.")

    date = datetime.date.today().isoformat()
    os.makedirs(os.path.join(out_dir, "dane"), exist_ok=True)
    failed = []
    if not reuse:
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
        box_10k = meta.get("box_10k") if have_10k else None
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({"name": name, "p1": p1, "p2": p2, "layers": sorted(selected), "downloaded": downloaded,
                   "data_box": data_box if not reuse else meta["data_box"],
                   "date": date if not reuse else meta["date"],
                   "box_10k": box_10k},
                  f, ensure_ascii=False, indent=1)

    header("Projekt QGIS i wydruki")
    from qgis.core import QgsApplication
    app = QgsApplication([], False)
    QgsApplication.setPrefixPath("/app", True)
    app.initQgis()
    import projekt
    import wydruki
    qgz = os.path.join(out_dir, f"{slug}.qgz")
    proj = projekt.zbuduj_projekt(qgz, gpkg, topo10k if with_10k else None, "cieniowanie" in selected, box, name)
    print(f"  Projekt: {qgz}")
    # wcześniejsze wydruki zostają; nadpisywane są tylko pliki o tej samej nazwie
    os.makedirs(os.path.join(out_dir, "podglad"), exist_ok=True)
    done = wydruki.generuj(proj, plan, out_dir, slug, name,
                           attribution(set(downloaded) | ({"cieniowanie"} & selected), meta["date"] if reuse else date),
                           "siatka" in selected, with_10k, dpi)

    header("Gotowe")
    print(f"  {len(done)} plików PDF w {os.path.join(out_dir, 'wydruki')}")
    print(f"  Podglądy PNG: {os.path.join(out_dir, 'podglad')}")
    print("  Drukuj w rzeczywistym rozmiarze (100%), bez dopasowania do strony.")
    if failed:
        print(f"  ! Nie pobrano: {', '.join(failed)} – tych warstw brakuje na mapach. Uruchom ponownie później.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nPrzerwano.")
        sys.exit(1)
