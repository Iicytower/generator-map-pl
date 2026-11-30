"""Katalog warstw do wyboru: klucz, grupa, opis, domyślnie włączona, zasięg danych."""
from dataclasses import dataclass


# zasięg danych źródła: w Polsce działa wszystko, poza Polską tylko źródła ogólnoświatowe
PL = "Polska"
SWIAT = "świat"
SWIAT_LP = "świat; szlaki LP: Polska"


@dataclass(frozen=True)
class Opcja:
    key: str
    group: str
    label: str
    default: bool
    zasieg: str
    parent: str = None    # część warstwy nadrzędnej (np. lasy w pokryciu terenu)

    @property
    def opis(self):
        # części mają zasięg warstwy nadrzędnej, podany przy niej
        return self.label if self.parent else f"{self.label} [{self.zasieg}]"


OPCJE = [
    Opcja("parki_narodowe", "Ochrona przyrody (GDOŚ)", "Parki narodowe", True, PL),
    Opcja("parki_krajobrazowe", "Ochrona przyrody (GDOŚ)", "Parki krajobrazowe z otulinami", True, PL),
    Opcja("rezerwaty", "Ochrona przyrody (GDOŚ)", "Rezerwaty przyrody", True, PL),
    Opcja("ochk", "Ochrona przyrody (GDOŚ)", "Obszary chronionego krajobrazu", False, PL),
    Opcja("natura2000", "Ochrona przyrody (GDOŚ)", "Natura 2000 (siedliskowe i ptasie)", False, PL),
    Opcja("pomniki_gdos", "Ochrona przyrody (GDOŚ)", "Pomniki przyrody (rejestr GDOŚ)", False, PL),
    Opcja("szlaki", "Turystyka", "Szlaki turystyczne (OSM + szlaki Lasów Państwowych)", True, SWIAT_LP),
    Opcja("sciezki_dydaktyczne", "Turystyka", "Ścieżki dydaktyczne (Lasy Państwowe)", True, PL),
    Opcja("zanocuj", "Turystyka", "Obszary „Zanocuj w lesie” (Lasy Państwowe)", True, PL),
    Opcja("baza_lp", "Turystyka", "Baza noclegowa Lasów Państwowych", True, PL),
    Opcja("biwaki", "Turystyka", "Biwaki, wiaty, schrony, miejsca na ognisko (OSM)", True, SWIAT),
    Opcja("schroniska", "Turystyka", "Schroniska górskie (OSM)", True, SWIAT),
    Opcja("widokowe", "Turystyka", "Punkty i wieże widokowe (OSM)", True, SWIAT),
    Opcja("stacje", "Turystyka", "Stacje i przystanki kolejowe (OSM)", True, SWIAT),
    Opcja("sklepy", "Turystyka", "Sklepy spożywcze (OSM)", False, SWIAT),
    Opcja("wody", "Wody", "Wody: cieki, rowy, jeziora i stawy (OSM)", True, SWIAT),
    Opcja("wody_rzeki", "Wody", "Rzeki", True, SWIAT, "wody"),
    Opcja("wody_kanaly", "Wody", "Kanały", True, SWIAT, "wody"),
    Opcja("wody_strumienie", "Wody", "Strumienie i potoki", True, SWIAT, "wody"),
    Opcja("wody_rowy", "Wody", "Rowy melioracyjne (widoczne od 1:55 000)", True, SWIAT, "wody"),
    Opcja("wody_zbiorniki", "Wody", "Jeziora, stawy i zbiorniki", True, SWIAT, "wody"),
    Opcja("zrodla", "Wody", "Źródła i punkty z wodą pitną (OSM)", True, SWIAT),
    Opcja("drogi", "Drogi", "Drogi publiczne z numerami dróg (OSM)", False, SWIAT),
    Opcja("kolej", "Drogi", "Linie kolejowe (OSM)", False, SWIAT),
    Opcja("mosty", "Drogi", "Mosty, wały przeciwpowodziowe, groble, zapory i jazy (OSM)", False, SWIAT),
    Opcja("drogi_lesne", "Drogi", "Drogi leśne i ścieżki (OSM, widoczne od 1:55 000)", True, SWIAT),
    Opcja("ulice", "Drogi", "Nazwy ulic (OSM, drobnym pismem)", False, SWIAT),
    Opcja("miejscowosci", "Miejscowości", "Nazwy miejscowości (OSM)", False, SWIAT),
    Opcja("zabudowa", "Miejscowości", "Tereny zabudowane: mieszkaniowe i przemysłowe (OSM)", False, SWIAT),
    Opcja("granice", "Granice", "Granice państw, województw i gmin (OSM)", False, SWIAT),
    Opcja("sakralne", "Obiekty orientacyjne", "Kościoły, kaplice, kapliczki i krzyże (OSM)", False, SWIAT),
    Opcja("cmentarze", "Obiekty orientacyjne", "Cmentarze, także wojenne (OSM)", False, SWIAT),
    Opcja("zabytki", "Obiekty orientacyjne", "Zamki, ruiny, forty i grodziska (OSM)", False, SWIAT),
    Opcja("pomniki_osm", "Obiekty orientacyjne", "Pomniki przyrody (OSM)", False, SWIAT),
    Opcja("energetyka", "Obiekty orientacyjne",
          "Linie energetyczne, maszty, kominy i elektrownie wiatrowe (OSM)", False, SWIAT),
    Opcja("szczyty", "Teren", "Szczyty i przełęcze z nazwami i wysokościami (OSM)", True, SWIAT),
    Opcja("skaly", "Teren", "Skały, urwiska, piargi i jaskinie (OSM)", False, SWIAT),
    Opcja("nazwy_terenowe", "Teren", "Nazwy terenowe: uroczyska, doliny, grzbiety (OSM)", False, SWIAT),
    Opcja("poziomice", "Teren", "Poziomice co 5, 10 albo 20 m zależnie od skali (EU-DEM / Copernicus DEM)", False, SWIAT),
    Opcja("pokrycie", "Teren", "Pokrycie terenu (OSM, półprzezroczyste wypełnienia)", False, SWIAT),
    Opcja("pokrycie_las", "Teren", "Lasy", False, SWIAT, "pokrycie"),
    Opcja("pokrycie_pole", "Teren", "Pola uprawne", False, SWIAT, "pokrycie"),
    Opcja("pokrycie_laki", "Teren", "Łąki i pastwiska", False, SWIAT, "pokrycie"),
    Opcja("pokrycie_sady", "Teren", "Sady i winnice", False, SWIAT, "pokrycie"),
    Opcja("pokrycie_wrzosowiska", "Teren", "Wrzosowiska", False, SWIAT, "pokrycie"),
    Opcja("pokrycie_bagna", "Teren", "Bagna i mokradła", False, SWIAT, "pokrycie"),
    Opcja("pokrycie_piaski", "Teren", "Piaski, wydmy, plaże i wyrobiska", False, SWIAT, "pokrycie"),
    Opcja("budynki", "Teren", "Budynki (OSM, widoczne od 1:55 000)", False, SWIAT),
    Opcja("drzewostany", "Lasy", "Gatunki drzew – panujący gatunek w lasach państwowych (Lasy Państwowe)", False, PL),
    Opcja("siatka", "Dodatki", "Siatka kilometrowa PL-1992 z opisami (na wydrukach)", False, PL),
    Opcja("siatka_geo", "Dodatki", "Siatka kartograficzna: południki i równoleżniki z opisami (na wydrukach)", False, SWIAT),
    Opcja("cieniowanie", "Dodatki", "Cieniowanie rzeźby terenu (GUGiK NMT, online)", False, PL),
]

# część warstwy -> (warstwa GeoPackage, filtr obiektów; None: cała warstwa). Pobierana jest zawsze cała warstwa
# nadrzędna, części tylko wybierają, co widać na mapie.
CZESCI = {
    "pokrycie_las": ("pokrycie_osm", "\"rodzaj\" = 'las'"),
    "pokrycie_pole": ("pokrycie_osm", "\"rodzaj\" = 'pole'"),
    "pokrycie_laki": ("pokrycie_osm", "\"rodzaj\" = 'łąka'"),
    "pokrycie_sady": ("pokrycie_osm", "\"rodzaj\" = 'sad'"),
    "pokrycie_wrzosowiska": ("pokrycie_osm", "\"rodzaj\" = 'wrzosowisko'"),
    "pokrycie_bagna": ("pokrycie_osm", "\"rodzaj\" = 'bagno'"),
    "pokrycie_piaski": ("pokrycie_osm", "\"rodzaj\" = 'piach'"),
    "wody_rzeki": ("cieki_osm", "\"waterway\" = 'river'"),
    "wody_kanaly": ("cieki_osm", "\"waterway\" = 'canal'"),
    "wody_strumienie": ("cieki_osm", "\"waterway\" = 'stream'"),
    "wody_rowy": ("cieki_osm", "\"waterway\" IN ('ditch', 'drain')"),
    "wody_zbiorniki": ("wody_osm", None),
}


def filtry(keys):
    """Warstwa GeoPackage -> filtr obiektów wybranych części (None: cała warstwa). Warstwa z częściami, z której
    nic nie wybrano, dostaje filtr FALSE."""
    out = {}
    for key, (layer, expr) in CZESCI.items():
        out.setdefault(layer, [])
        if key in keys:
            out[layer].append(expr)
    return {layer: None if None in exprs else " OR ".join(f"({e})" for e in exprs) or "FALSE"
            for layer, exprs in out.items()}


def czesci(key):
    return [o.key for o in OPCJE if o.parent == key]


def normalizuj(keys):
    """Warstwa nadrzędna wybrana bez części (np. ze starszego pliku zadania) oznacza wszystkie jej części;
    warstwa nadrzędna jest wybrana wtedy i tylko wtedy, gdy wybrana jest któraś z jej części."""
    keys = set(keys)
    for parent in {o.parent for o in OPCJE if o.parent}:
        subs = set(czesci(parent))
        if parent in keys and not keys & subs:
            keys |= subs
        if keys & subs:
            keys.add(parent)
        else:
            keys.discard(parent)
    return keys


GDOS_LAYERS = {
    "parki_narodowe": ["GDOS:ParkiNarodowe"],
    "parki_krajobrazowe": ["GDOS:ParkiKrajobrazowe"],
    "rezerwaty": ["GDOS:Rezerwaty"],
    "ochk": ["GDOS:ObszaryChronionegoKrajobrazu"],
    "natura2000": ["GDOS:SpecjalneObszaryOchrony", "GDOS:ObszarySpecjalnejOchrony"],
}

# Opcje wymagające danych z OSM (Overpass)
OSM_KEYS = {"szlaki", "biwaki", "widokowe", "stacje", "sklepy", "wody", "zrodla", "drogi_lesne", "ulice", "drogi",
            "pokrycie", "budynki", "schroniska", "kolej", "miejscowosci", "zabudowa", "szczyty", "skaly", "mosty",
            "granice", "sakralne", "cmentarze", "zabytki", "pomniki_osm", "energetyka", "nazwy_terenowe"}
POI_KEYS = ["biwaki", "schroniska", "widokowe", "stacje", "sklepy", "zrodla", "szczyty", "skaly", "miejscowosci",
            "sakralne", "zabytki", "pomniki_osm", "energetyka", "nazwy_terenowe"]
