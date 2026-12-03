"""Generator map turystycznych dla dowolnego prostokąta w Polsce – wersja bez okna.

Bez argumentów pyta krok po kroku. Z plikiem zadania (--zadanie) albo flagami działa bez pytań;
pyta tylko o folder na wyniki, jeśli nie podano go w pliku ani flagą --wyniki.
"""
import argparse
import json
import os
import sys

try:
    import readline  # noqa: F401 – edycja wpisywanego tekstu strzałkami
except ImportError:
    pass

import aktualizacje as akt
import geo
import magazyn
import podklady as pk
import profile_ustawien as pu
import zadanie as zd
from warstwy import OPCJE, czesci, normalizuj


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
    if text.upper() not in zd.FORMATY_ZESTAWOW:
        raise ValueError("wpisz A4 albo A3")
    return text.upper()


def parse_name(text):
    if not text:
        raise ValueError("podaj nazwę")
    return text


def parse_rog(text):
    if text.strip().lower() not in zd.POLOZENIA_LEGENDY:
        raise ValueError(f"wpisz jedno z: {', '.join(zd.POLOZENIA_LEGENDY)}")
    return text.strip().lower()


def parse_formaty_obrazu(text):
    keys = [k.strip().lower() for k in text.replace(";", ",").replace(" ", ",").split(",") if k.strip()]
    zle = [k for k in keys if k not in zd.FORMATY_OBRAZU]
    if zle or not keys:
        raise ValueError(f"wpisz {', '.join(zd.FORMATY_OBRAZU)} albo oba, oddzielone przecinkiem")
    return [k for k in zd.FORMATY_OBRAZU if k in keys]


def parse_dpi_obrazu(text):
    if text.strip() not in map(str, zd.DPI_OBRAZU):
        raise ValueError(f"wpisz {', '.join(map(str, zd.DPI_OBRAZU))}")
    return int(text)


def parse_dpi(text):
    if text.strip() not in ("300", "600"):
        raise ValueError("Wpisz 300 albo 600.")
    return int(text)


header = zd.header


# --- kroki ---------------------------------------------------------------------------------------

def ask_folder():
    header("Folder na wyniki")
    print("Program utworzy w nim podfolder z nazwą obszaru (wydruki i projekt QGIS). Pobrane dane trafiają "
          f"do magazynu: {zd.folder_magazynu()}")
    last = zd.ostatni_folder()
    return ask_parsed(f"Folder [{last}]: ", zd.sprawdz_folder, zd.sprawdz_folder(last))


def ask_area(meta):
    if meta and ask_yn(f"Folder już istnieje. Użyć zapisanego prostokąta "
                       f"({meta['p1'][0]:.4f}, {meta['p1'][1]:.4f} – {meta['p2'][0]:.4f}, {meta['p2'][1]:.4f})?", True):
        return tuple(meta["p1"]), tuple(meta["p2"])
    print("Podaj dwa przeciwległe narożniki prostokąta, np. 51.70, 21.20 (jak z Google Maps)\n"
          "albo w stopniach, minutach i sekundach, np. 51°42'00\"N 21°12'00\"E.")
    while True:
        p1 = ask_parsed("  Pierwszy narożnik: ", geo.parse_point)
        p2 = ask_parsed("  Drugi narożnik:    ", geo.parse_point)
        try:
            w, h = zd.sprawdz_obszar(p1, p2)
        except ValueError as e:
            print(f"  ! {str(e).capitalize()}. Podaj narożniki jeszcze raz.")
            continue
        print(f"  Obszar: od {min(p1[0], p2[0]):.4f} do {max(p1[0], p2[0]):.4f} N, "
              f"od {min(p1[1], p2[1]):.4f} do {max(p1[1], p2[1]):.4f} E – {w:.1f} × {h:.1f} km ({w * h:.0f} km²)")
        if ask_yn("  Zgadza się?", True):
            return p1, p2


def ask_products(box):
    header("Pojedyncze arkusze z całym obszarem")
    while True:
        a = ask("Formaty oddzielone przecinkami (A4, A3, A2, A1, A0) albo Enter, aby pominąć: ").upper()
        papers = [p.strip() for p in a.replace(";", ",").replace(" ", ",").split(",") if p.strip()]
        bad = [p for p in papers if p not in zd.FORMATY_ARKUSZY]
        if bad:
            print(f"  ! Nieznany format: {', '.join(bad)}")
            continue
        break
    papers = list(dict.fromkeys(papers))
    for p in papers:
        print(f"  {zd.opis_arkusza(geo.plan_single(p, box))}")

    header("Zestawy kartek do sklejenia")
    sets = []
    while ask_yn("Dodać zestaw?" if not sets else "Dodać kolejny zestaw?", not papers and not sets):
        scale = ask_parsed("  Skala (np. 1:25 000, 25000 albo 25k): ", geo.parse_scale)
        paper = ask_parsed("  Format kartek, A4 czy A3 [A3]: ", parse_paper, "A3")
        ts = geo.plan_tiles(paper, scale, box, len(sets) + 1)
        print(f"  {zd.opis_zestawu(ts)}")
        if ts.rows * ts.cols > zd.DUZO_KARTEK:
            print("  ! To dużo kartek – rozważ mniejszą skalę albo większy format.")
        if ask_yn("  Zatwierdzić ten zestaw?", True):
            sets.append((scale, paper))
    return papers, sets


def ask_images(z, box):
    header("Obrazy z całym obszarem w podanej skali (PNG / GeoTIFF, bez strat jakości)")
    print("Obraz ma georeferencję w PL-1992 i legendę jak arkusze (w rogu albo w osobnym pliku PNG).")
    z.obrazy = []
    while ask_yn("Dodać obraz?" if not z.obrazy else "Dodać kolejny obraz?", False):
        scale = ask_parsed("  Skala (np. 1:25 000, 25000 albo 25k): ", geo.parse_scale)
        if scale not in z.obrazy:
            z.obrazy.append(scale)
    if not z.obrazy:
        return
    z.obraz_formaty = ask_parsed(f"  Formaty: {', '.join(f'{k} – {v}' for k, v in zd.FORMATY_OBRAZU.items())}, "
                                 "oddzielone przecinkiem [png]: ", parse_formaty_obrazu, ["png"])
    z.obraz_dpi = ask_parsed(f"  Rozdzielczość obrazów, {', '.join(map(str, zd.DPI_OBRAZU))} [300]: ",
                             parse_dpi_obrazu, 300)
    images = [geo.plan_image(s, z.obraz_dpi, box, False) for s in z.obrazy]
    for o in images:
        print(f"  {geo.fmt_scale(o.scale)}, {zd.opis_obrazu(o, z.obraz_formaty)}")
        if zd.duzy_obraz(o):
            print(f"  ! Duży obraz: {zd.ostrzezenie_obrazu(o)}.")
    if any(zd.duzy_obraz(o) for o in images):
        z.obraz_podzial = ask_yn(f"  Podzielić duże obrazy na części do {zd.tys(geo.OBRAZ_CZESC_PX)} × "
                                 f"{zd.tys(geo.OBRAZ_CZESC_PX)} px (każda z własną georeferencją)?", True)


def ask_podklady(plan, selected):
    header("Podkłady wydruków (każdy to osobny komplet PDF)")
    while True:
        for i, p in enumerate(pk.PODKLADY, 1):
            print(f"    {i}. [{'x' if p.key in selected else ' '}] {zd.opis_podkladu(plan, p.key)}")
        a = ask("Numery do włączenia/wyłączenia (np. 1 3) albo Enter, aby zatwierdzić: ")
        if not a:
            if selected:
                return [p.key for p in pk.PODKLADY if p.key in selected]
            print("  ! Wybierz co najmniej jeden podkład.")
            continue
        for tok in a.replace(",", " ").split():
            if tok.isdigit() and 1 <= int(tok) <= len(pk.PODKLADY):
                selected ^= {pk.PODKLADY[int(tok) - 1].key}
            else:
                print(f"  ! Pomijam „{tok}”")


def ask_layers(selected):
    header("Warstwy")
    while True:
        group = None
        for i, o in enumerate(OPCJE, 1):
            if o.group != group:
                group = o.group
                print(f"  {group}:")
            indent = "      " if o.parent else ""
            print(f"    {indent}{i:2d}. [{'x' if o.key in selected else ' '}] {o.opis}")
        a = ask("Numery do włączenia/wyłączenia (np. 4 5 17) albo Enter, aby zatwierdzić: ")
        if not a:
            return selected
        for tok in a.replace(",", " ").split():
            if tok.isdigit() and 1 <= int(tok) <= len(OPCJE):
                key = OPCJE[int(tok) - 1].key
                # numer warstwy z częściami przełącza wszystkie części naraz
                selected ^= {key} | (set(czesci(key)) if key not in selected else selected & set(czesci(key)))
                selected = normalizuj(selected)
            else:
                print(f"  ! Pomijam „{tok}”")


def wczytaj_profile():
    try:
        return pu.wczytaj()
    except (OSError, ValueError) as e:
        sys.exit(f"Błąd: {e}")


def ask_profil():
    """Nazwa wybranego profilu albo None – wtedy program pyta o wszystkie ustawienia."""
    try:
        profile = pu.wczytaj()
    except (OSError, ValueError) as e:
        print(f"  ! Pomijam profile: {e}")
        return None
    if not profile:
        return None
    header("Profil – zapisane ustawienia wydruków, warstw i podkładów")
    nazwy = list(profile)
    for i, nazwa in enumerate(nazwy, 1):
        print(f"    {i}. {nazwa} – {pu.opis(profile[nazwa])}")

    def parse(text):
        if not text.isdigit() or not 1 <= int(text) <= len(nazwy):
            raise ValueError(f"wpisz numer od 1 do {len(nazwy)} albo Enter")
        return nazwy[int(text) - 1]
    return ask_parsed("Numer profilu albo Enter, aby wybrać ustawienia samemu: ", parse, "") or None


def ask_zapisz_profil(z):
    if not ask_yn("  Zapisać te ustawienia (bez obszaru) jako profil?", False):
        return
    profile = wczytaj_profile()
    while True:
        nazwa = ask_parsed("  Nazwa profilu: ", parse_name)
        if nazwa not in profile or ask_yn(f"  Profil „{nazwa}” już istnieje. Nadpisać?", False):
            break
    try:
        pu.zapisz(nazwa, z.do_slownika())
    except (OSError, ValueError) as e:
        print(f"  ! Nie udało się zapisać profilu: {e}")
        return
    print(f"  Zapisano profil „{nazwa}” w {pu.PLIK}")


# --- tryb z pytaniami ----------------------------------------------------------------------------

def interaktywnie(tak):
    print("Generator map turystycznych (dane: GUGiK, GDOŚ, Lasy Państwowe, OpenStreetMap)")
    folder = ask_folder()
    header("Obszar")
    name = ask_parsed("Nazwa obszaru (np. Kozienice wschód): ", parse_name)
    z = zd.Zadanie(folder, name, None, None)
    meta = zd.wczytaj_meta(z.out_dir)
    print(f"  Wyniki: {z.out_dir}")
    z.p1, z.p2 = ask_area(meta)
    box = geo.ll_box_to_2180(z.p1, z.p2)

    profil = ask_profil()
    if profil:
        try:
            ustawienia = zd.ustawienia_ze_slownika(pu.profil(profil))
        except ValueError as e:
            sys.exit(f"Błąd w profilu „{profil}”: {e}")
        for key, val in ustawienia.items():
            setattr(z, key, val)
    else:
        z.arkusze, z.zestawy = ask_products(box)
        ask_images(z, box)
        if not z.arkusze and not z.zestawy and not z.obrazy:
            sys.exit("Nie wybrano żadnych wydruków – koniec.")
        z.warstwy = ask_layers(normalizuj(meta["layers"] if meta else zd.DOMYSLNE_WARSTWY))
    plan = zd.przygotuj(z)

    header("Podsumowanie")
    if not profil:
        dw, dh = geo.size_km(plan.data_box)
        print(f"  Zasięg danych (wszystkie arkusze + 0,5 km): {dw:.1f} × {dh:.1f} km ({dw * dh:.0f} km²)")
        print(f"  Magazyn danych: {plan.magazyn.folder}")
    if plan.need and plan.stan:
        z.uzyj_pobranych = ask_yn(
            f"  Magazyn ma dane dla {'całego' if plan.kompletne else 'części'} zasięgu (najstarsze z {plan.stan}). "
            "Użyć ich" + ("" if plan.kompletne else " i pobrać tylko brakujące") + "?", True)
        if not z.uzyj_pobranych:
            plan = zd.przygotuj(z)
    if profil:
        print(f"  Profil: {profil}")
        for line in zd.opis(z, plan):
            print(f"  {line}")
        potwierdz(z, plan, tak)
        if not ask_yn("Rozpocząć?", True):
            sys.exit("Przerwano.")
        zd.wykonaj(z, plan)
        return
    if plan.need:
        print(f"  {zd.opis_danych(z, plan)}")

    z.podklady = ask_podklady(plan, {"skala"} | ({"10k"} if not plan.brak_kafli[magazyn.TOPO10K] else set()))

    if ask_yn("  Dodać legendę? (w rogu arkusza razem ze skalą albo na osobnej kartce A4 w tym samym PDF)", False):
        print("  " + ", ".join(f"{k} – {v}" for k, v in zd.POLOZENIA_LEGENDY.items()))
        z.legenda = ask_parsed("  Położenie legendy [lg]: ", parse_rog, "lg")
    z.czarno_biale = ask_yn("  Wydruki czarno-białe (cała mapa w skali szarości)?", False)
    est = plan.czas_eksportu(z.podklady)
    print(f"  Wydruki: {plan.liczba_pdf(z.podklady)} plików PDF"
          + (f", obrazy: {plan.liczba_obrazow(z.podklady)}" if z.obrazy else ""))
    print(f"  Rozdzielczość: 300 dpi – eksport ok. {est[300]} min; 600 dpi – ostrzejszy podkład, "
          f"pliki ok. {zd.SIZE_600}× większe, eksport ok. {est[600]} min.\n"
          "  Przy 600 dpi wariant wg skali dostaje dokładniejszą mapę GUGiK (inny wygląd niż przy 300 dpi).")
    z.dpi = ask_parsed("  Rozdzielczość wydruków, 300 albo 600 [300]: ", parse_dpi, 300)
    ask_zapisz_profil(z)
    potwierdz(z, plan, tak)
    if not ask_yn("Rozpocząć?", True):
        sys.exit("Przerwano.")
    zd.wykonaj(z, plan)


def potwierdz(z, plan, tak):
    for text, default in zd.pytania(z, plan):
        if tak:
            print(f"  {text} – tak (--tak)")
        elif not ask_yn(f"  {text}", default):
            sys.exit("Przerwano.")


# --- tryb bez pytań ------------------------------------------------------------------------------

# --- aktualizacje --------------------------------------------------------------------------------

def aktualizuj(w):
    """Pobiera i uruchamia instalator nowej wersji; po tym program trzeba zakończyć."""
    print(f"Pobieranie instalatora {w.wersja}…")
    try:
        path = akt.pobierz(w, lambda done, total: print(
            f"\r  {done / 1e6:.1f}" + (f" z {total / 1e6:.1f}" if total else "") + " MB", end="", flush=True))
    except OSError as e:
        print()
        sys.exit(f"Nie udało się pobrać instalatora: {e}")
    print()
    akt.zainstaluj(path, okno=False)
    print("Instaluję nową wersję. Po zakończeniu instalacji uruchom program ponownie.")


def zapytaj_o_aktualizacje():
    if not akt.wlaczone():
        return
    w = akt.sprawdz()
    if not w:
        return
    print(f"Dostępna nowa wersja programu: {w.wersja} (masz {akt.opis_wersji()}).")
    if not akt.mozna_zainstalowac(w):
        print(f"  Pobierz ją ze strony {akt.STRONA}")
        return
    if ask_yn("Zaktualizować teraz?", True):
        aktualizuj(w)
        sys.exit(0)


def informuj_o_aktualizacji():
    """Wersja bez pytań: tylko informacja, żeby nie zmieniać niczego w trakcie automatycznej pracy."""
    w = akt.sprawdz() if akt.wlaczone() else None
    if w:
        jak = "uruchom program z --aktualizuj" if akt.mozna_zainstalowac(w) else f"pobierz ją ze strony {akt.STRONA}"
        print(f"Dostępna nowa wersja programu: {w.wersja} (masz {akt.opis_wersji()}) – {jak}.", file=sys.stderr)


def aktualizuj_teraz():
    print(f"Wersja programu: {akt.opis_wersji()}")
    try:
        w = akt.sprawdz(wymus=True, timeout=15)
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f"Nie udało się sprawdzić aktualizacji: {e}")
    if not w:
        print("To jest najnowsza wersja." if akt.numer(akt.wersja()) else
              "Ta kopia programu nie ma numeru wersji – aktualizacje działają w paczkach z GitHub Releases.")
        return
    print(f"Dostępna nowa wersja: {w.wersja}")
    if akt.mozna_zainstalowac(w):
        aktualizuj(w)
    else:
        print(f"Program nie jest zainstalowany instalatorem – pobierz nową wersję ze strony {akt.STRONA}")


def argumenty():
    p = argparse.ArgumentParser(
        description="Generator map turystycznych. Bez argumentów pyta krok po kroku.",
        epilog="Przykład: mapa.sh --wyniki ~/Mapy --nazwa \"Puszcza Kozienicka\" --rog1 \"51.70, 21.20\" "
               "--rog2 \"51.50, 21.60\" --arkusz A1 --zestaw 1:25000 A3")
    p.add_argument("--profil", metavar="NAZWA",
                   help="ustawienia wydruków, warstw i podkładów z zapisanego profilu (lista: --lista-profili); "
                        "łączy się tylko z --wyniki, --nazwa, --rog1, --rog2, --pobierz-od-nowa, --magazyn, --tak")
    p.add_argument("--lista-profili", action="store_true", help="wypisz zapisane profile i zakończ")
    p.add_argument("--zapisz-profil", metavar="NAZWA",
                   help="zapisz ustawienia wydruków z podanych argumentów (albo z --zadanie) jako profil, bez "
                        "generowania map; istniejący profil o tej nazwie zostanie nadpisany")
    p.add_argument("--usun-profil", metavar="NAZWA", help="usuń zapisany profil i zakończ")
    p.add_argument("--zadanie", metavar="PLIK", help="plik zadania JSON (np. zapisany w oknie programu); "
                                                     "pozostałe flagi nadpisują jego wartości")
    p.add_argument("--wyniki", metavar="FOLDER", help="folder na wyniki; obszar trafi do jego podfolderu")
    p.add_argument("--nazwa", help="nazwa obszaru")
    p.add_argument("--rog1", metavar="\"SZER, DŁ\"", help="pierwszy narożnik prostokąta")
    p.add_argument("--rog2", metavar="\"SZER, DŁ\"", help="drugi narożnik prostokąta")
    p.add_argument("--arkusz", action="append", choices=zd.FORMATY_ARKUSZY, type=str.upper,
                   help="pojedynczy arkusz z całym obszarem; można podać kilka razy")
    p.add_argument("--zestaw", action="append", nargs="+", metavar=("SKALA", "FORMAT"),
                   help="zestaw kartek do sklejenia, np. --zestaw 1:25000 A3 (format A4 albo A3, domyślnie A3); "
                        "można podać kilka razy")
    p.add_argument("--obraz", action="append", metavar="SKALA",
                   help="obraz PNG/GeoTIFF z całym obszarem w podanej skali, np. --obraz 1:25000; można podać kilka "
                        "razy")
    p.add_argument("--format-obrazu", metavar="FORMATY",
                   help="formaty obrazów oddzielone przecinkami: " +
                        ", ".join(f"{k} – {v}" for k, v in zd.FORMATY_OBRAZU.items()) + " (domyślnie png)")
    p.add_argument("--dpi-obrazu", type=int, choices=zd.DPI_OBRAZU, help="rozdzielczość obrazów (domyślnie 300)")
    p.add_argument("--dziel-obrazy", action="store_true",
                   help=f"duże obrazy w częściach do {geo.OBRAZ_CZESC_PX} × {geo.OBRAZ_CZESC_PX} px")
    p.add_argument("--warstwy", metavar="KLUCZE", help="warstwy oddzielone przecinkami (lista: --lista-warstw); "
                                                       "domyślnie jak przy ostatnim uruchomieniu albo domyślne")
    p.add_argument("--podklad", metavar="KLUCZE",
                   help="podkłady wydruków oddzielone przecinkami, każdy to osobny komplet PDF: " +
                        ", ".join(f"{p.key} – {p.opis}" for p in pk.PODKLADY) + " (domyślnie skala)")
    p.add_argument("--dpi", type=int, choices=(300, 600), help="rozdzielczość wydruków (domyślnie 300)")
    p.add_argument("--legenda", nargs="?", const="lg", choices=tuple(zd.POLOZENIA_LEGENDY),
                   help="legenda ze skalą: " +
                        ", ".join(f"{k} – {v}" for k, v in zd.POLOZENIA_LEGENDY.items()) +
                        " (domyślnie lg); zestawy dostają legendę na ostatniej stronie swojego PDF")
    p.add_argument("--czarno-biale", action="store_true",
                   help="wydruki czarno-białe: cała mapa w skali szarości (pliki z dopiskiem _cz-b)")
    p.add_argument("--pobierz-od-nowa", action="store_true",
                   help="pobierz dane zasięgu od nowa zamiast brać je z magazynu")
    p.add_argument("--magazyn", metavar="FOLDER", help="folder magazynu pobranych danych (zapamiętywany; "
                                                       f"domyślnie {zd.domyslny_magazyn()})")
    p.add_argument("--wyczysc-dane", nargs="?", const="", metavar="NAZWA",
                   help="usuń z magazynu dane obszaru o podanej nazwie (z folderu --wyniki albo ostatnio "
                        "używanego); bez nazwy – cały magazyn")
    p.add_argument("--tak", action="store_true",
                   help="odpowiedz „tak” na pytania o nadpisanie istniejącego projektu QGIS i o miejsce na dysku")
    p.add_argument("--lista-warstw", action="store_true", help="wypisz dostępne warstwy i zakończ")
    p.add_argument("--aktualizuj", action="store_true",
                   help="sprawdź, czy jest nowa wersja programu, i zainstaluj ją (w wersji z instalatora)")
    p.add_argument("--sprawdzaj-aktualizacje", choices=("tak", "nie"),
                   help="czy przy uruchomieniu sprawdzać (raz dziennie), czy jest nowa wersja (zapamiętywane)")
    return p.parse_args()


# argumenty ustawień wydruków – zamiast nich można podać --profil
USTAWIENIA_ARG = ("zadanie", "arkusz", "zestaw", "obraz", "format_obrazu", "dpi_obrazu", "dziel_obrazy", "warstwy",
                  "podklad", "dpi", "legenda", "czarno_biale")


def slownik_z_argumentow(args):
    d = {}
    if args.zadanie:
        with open(args.zadanie, encoding="utf-8") as f:
            d = json.load(f)
    for key, val in (("folder", args.wyniki), ("nazwa", args.nazwa), ("rog1", args.rog1), ("rog2", args.rog2),
                     ("arkusze", args.arkusz), ("dpi", args.dpi), ("podklady", args.podklad),
                     ("legenda", args.legenda), ("obrazy", args.obraz), ("obraz_dpi", args.dpi_obrazu)):
        if val is not None:
            d[key] = val
    if args.zestaw:
        if any(len(z) > 2 for z in args.zestaw):
            sys.exit("--zestaw przyjmuje skalę i opcjonalnie format, np. --zestaw 1:25000 A3")
        d["zestawy"] = [{"skala": z[0], "format": z[1] if len(z) > 1 else "A3"} for z in args.zestaw]
    if args.warstwy is not None:
        d["warstwy"] = [k.strip() for k in args.warstwy.split(",") if k.strip()]
    if args.format_obrazu is not None:
        try:
            d["obraz_formaty"] = parse_formaty_obrazu(args.format_obrazu)
        except ValueError as e:
            sys.exit(f"--format-obrazu: {e}")
    if args.dziel_obrazy:
        d["obraz_podzial"] = True
    if args.pobierz_od_nowa:
        d["uzyj_pobranych"] = False
    if args.czarno_biale:
        d["czarno_biale"] = True
    return d


def bez_pytan(args):
    d = slownik_z_argumentow(args)
    if args.profil:
        zle = [f"--{k.replace('_', '-')}" for k in USTAWIENIA_ARG if getattr(args, k) not in (None, False)]
        if zle:
            sys.exit(f"Albo profil, albo własne ustawienia wydruków: --profil nie łączy się z {', '.join(zle)}.")
        try:
            d.update(pu.profil(args.profil))
        except (OSError, ValueError) as e:
            sys.exit(f"Błąd: {e}")
    if not d.get("folder"):
        d["folder"] = ask_folder()
    try:
        z = zd.zadanie_ze_slownika(d)
    except ValueError as e:
        sys.exit(f"Błąd w zadaniu: {e}")
    plan = zd.przygotuj(z)
    header("Podsumowanie")
    for line in zd.opis(z, plan):
        print(f"  {line}")
    potwierdz(z, plan, args.tak)
    zd.wykonaj(z, plan)


def lista_profili():
    profile = wczytaj_profile()
    print(f"Profile ({pu.PLIK}):")
    for nazwa, d in profile.items():
        print(f"  {nazwa} – {pu.opis(d)}")
    if not profile:
        print("  brak")


def zapisz_profil(args):
    if args.profil:
        sys.exit("--zapisz-profil zapisuje ustawienia z argumentów, nie łączy się z --profil.")
    istnieje = args.zapisz_profil.strip() in wczytaj_profile()
    try:
        pu.zapisz(args.zapisz_profil, slownik_z_argumentow(args))
    except (OSError, ValueError) as e:
        sys.exit(f"Błąd: {e}")
    print(f"{'Nadpisano' if istnieje else 'Zapisano'} profil „{args.zapisz_profil.strip()}” w {pu.PLIK}")


def usun_profil(args):
    try:
        pu.usun(args.usun_profil)
    except (OSError, ValueError) as e:
        sys.exit(f"Błąd: {e}")
    print(f"Usunięto profil „{args.usun_profil}”.")


def wyczysc_dane(args):
    mag = magazyn.Magazyn(zd.folder_magazynu())
    before = mag.rozmiar_mb()
    if not args.wyczysc_dane:
        if not ask_yn(f"Usunąć wszystkie pobrane dane ({before:.0f} MB) z magazynu {mag.folder}?", False):
            sys.exit("Przerwano.")
        try:
            magazyn.wyczysc(mag)
        except OSError as e:
            sys.exit(f"Nie udało się wyczyścić magazynu: {e}")
        print(f"Usunięto cały magazyn {mag.folder} ({before:.0f} MB).")
        return
    folder = zd.sprawdz_folder(args.wyniki or zd.ostatni_folder())
    meta = zd.wczytaj_meta(os.path.join(folder, geo.slugify(args.wyczysc_dane)))
    if not meta:
        sys.exit(f"Nie ma obszaru „{args.wyczysc_dane}” w {folder}.")
    if not ask_yn(f"Usunąć z magazynu {mag.folder} dane pod obszarem {meta['name']}?", False):
        sys.exit("Przerwano.")
    magazyn.wyczysc(mag, zd.zasieg_obszaru(meta))
    print(f"Usunięto z magazynu dane obszaru {meta['name']}: {before - mag.rozmiar_mb():.0f} MB "
          f"(zostało {mag.rozmiar_mb():.0f} MB).")


def main():
    args = argumenty()
    zd.przenies_stare_ustawienia()
    akt.posprzataj()
    if args.sprawdzaj_aktualizacje:
        akt.wlacz(args.sprawdzaj_aktualizacje == "tak")
        print(f"Sprawdzanie aktualizacji przy uruchomieniu: {'włączone' if akt.wlaczone() else 'wyłączone'}.")
        return
    if args.aktualizuj:
        aktualizuj_teraz()
        return
    pytania = not args.lista_warstw and not any(
        v not in (None, False) for k, v in vars(args).items() if k not in ("lista_warstw", "magazyn", "tak"))
    if pytania:
        zapytaj_o_aktualizacje()
    else:
        informuj_o_aktualizacji()
    if args.lista_warstw:
        for o in OPCJE:
            print(f"  {o.key:22s} {'[x]' if o.default else '[ ]'} {'  – ' if o.parent else ''}{o.opis}")
        return
    if args.magazyn:
        try:
            print(f"Magazyn danych: {zd.ustaw_magazyn(args.magazyn)}")
        except ValueError as e:
            sys.exit(f"Błąd: {e}")
    if args.wyczysc_dane is not None:
        wyczysc_dane(args)
        return
    if args.lista_profili:
        lista_profili()
        return
    if args.usun_profil is not None:
        usun_profil(args)
        return
    if args.zapisz_profil is not None:
        zapisz_profil(args)
        return
    if pytania:
        interaktywnie(args.tak)
    else:
        bez_pytan(args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nPrzerwano.")
        sys.exit(1)
