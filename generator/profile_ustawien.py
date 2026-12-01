"""Profile: nazwane ustawienia wydruków (wszystko poza folderem, nazwą i obszarem) w pliku obok magazynu danych."""
import json
import os

import geo
import podklady as pk
import zadanie as zd
from warstwy import OPCJE

# domyślny magazyn, nie wybrany przez użytkownika: profile nie znikają po zmianie folderu magazynu
PLIK = os.path.join(zd.domyslny_magazyn(), "profile.json")

_TURYSTYKA = ["szlaki", "sciezki_dydaktyczne", "biwaki", "widokowe", "zrodla", "wody"]
# zapisywane tylko wtedy, gdy pliku profili jeszcze nie ma – usunięte przykłady nie wracają
PRZYKLADY = {
    "Góry (OpenTopoMap)": {
        "arkusze": [], "zestawy": [{"skala": 25000, "format": "A3"}], "obrazy": [],
        "warstwy": _TURYSTYKA + ["schroniska", "szczyty", "skaly", "stacje", "parki_narodowe", "rezerwaty",
                                 "siatka_geo"],
        "podklady": ["otm"], "dpi": 300, "legenda": "kartka", "czarno_biale": False,
    },
    "Las i biwak (mapa 1:10 000)": {
        "arkusze": [], "zestawy": [{"skala": 25000, "format": "A4"}], "obrazy": [],
        "warstwy": _TURYSTYKA + ["zanocuj", "baza_lp", "drzewostany", "drogi_lesne", "sklepy", "stacje",
                                 "parki_narodowe", "parki_krajobrazowe", "rezerwaty", "siatka"],
        "podklady": ["10k"], "dpi": 300, "legenda": "kartka", "czarno_biale": False,
    },
    "Turystyczna bez podkładu": {
        "arkusze": ["A3"], "zestawy": [{"skala": 25000, "format": "A4"}], "obrazy": [],
        "warstwy": _TURYSTYKA + ["zanocuj", "schroniska", "stacje", "sklepy", "drogi", "kolej", "mosty",
                                 "drogi_lesne", "miejscowosci", "zabudowa", "granice", "sakralne", "cmentarze",
                                 "zabytki", "szczyty", "nazwy_terenowe", "poziomice", "pokrycie", "budynki",
                                 "parki_narodowe", "rezerwaty", "siatka"],
        "podklady": ["brak"], "dpi": 300, "legenda": "pd", "czarno_biale": False,
    },
}


def _zapisz(profile):
    os.makedirs(os.path.dirname(PLIK), exist_ok=True)
    tmp = PLIK + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=1)
    os.replace(tmp, PLIK)


def wczytaj():
    """Nazwa -> ustawienia (jak w pliku zadania). Przy pierwszym uruchomieniu zapisuje przykładowe profile."""
    if not os.path.exists(PLIK):
        profile = {nazwa: zd.ustawienia_do_slownika(zd.ustawienia_ze_slownika(d)) for nazwa, d in PRZYKLADY.items()}
        _zapisz(profile)
        return profile
    try:
        with open(PLIK, encoding="utf-8") as f:
            return json.load(f)
    except ValueError as e:
        raise ValueError(f"uszkodzony plik profili {PLIK}: {e}") from None


def profil(nazwa):
    profile = wczytaj()
    if nazwa not in profile:
        raise ValueError(f"nie ma profilu „{nazwa}” (dostępne: {', '.join(profile) or 'brak'})")
    return profile[nazwa]


def zapisz(nazwa, d):
    """Zapisuje ustawienia wydruków ze słownika (formularz, plik zadania) jako profil; istniejący nadpisuje."""
    nazwa = nazwa.strip()
    if not nazwa:
        raise ValueError("podaj nazwę profilu")
    profile = wczytaj()
    profile[nazwa] = zd.ustawienia_do_slownika(zd.ustawienia_ze_slownika(d))
    _zapisz(profile)


def usun(nazwa):
    profile = wczytaj()
    if nazwa not in profile:
        raise ValueError(f"nie ma profilu „{nazwa}”")
    del profile[nazwa]
    _zapisz(profile)


def zmien_nazwe(stara, nowa):
    nowa = nowa.strip()
    if not nowa:
        raise ValueError("podaj nazwę profilu")
    profile = wczytaj()
    if nowa in profile:
        raise ValueError(f"profil „{nowa}” już istnieje")
    # ta sama kolejność na liście
    _zapisz({nowa if k == stara else k: v for k, v in profile.items()})


def opis(d):
    """Jednolinijkowy opis profilu: podkłady, wydruki, liczba warstw."""
    podklady = ", ".join(pk.PO_KLUCZU[k].warstwa or "bez podkładu" for k in d["podklady"])
    wydruki = [f"arkusz {a}" for a in d["arkusze"]]
    wydruki += [f"zestaw {geo.fmt_scale(z['skala'])} {z['format']}" for z in d["zestawy"]]
    wydruki += [f"obraz {geo.fmt_scale(s)}" for s in d["obrazy"]]
    warstwy = sum(o.key in d["warstwy"] for o in OPCJE if not o.parent)
    return f"{podklady}; {', '.join(wydruki)}; warstw: {warstwy}" + ("; czarno-białe" if d["czarno_biale"] else "")
