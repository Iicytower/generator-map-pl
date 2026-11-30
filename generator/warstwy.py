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

    @property
    def opis(self):
        return f"{self.label} [{self.zasieg}]"


OPCJE = [
    Opcja("parki_narodowe", "Ochrona przyrody (GDOŚ)", "Parki narodowe", True, PL),
    Opcja("parki_krajobrazowe", "Ochrona przyrody (GDOŚ)", "Parki krajobrazowe z otulinami", True, PL),
    Opcja("rezerwaty", "Ochrona przyrody (GDOŚ)", "Rezerwaty przyrody", True, PL),
    Opcja("ochk", "Ochrona przyrody (GDOŚ)", "Obszary chronionego krajobrazu", False, PL),
    Opcja("natura2000", "Ochrona przyrody (GDOŚ)", "Natura 2000 (siedliskowe i ptasie)", False, PL),
    Opcja("szlaki", "Turystyka", "Szlaki turystyczne (OSM + szlaki Lasów Państwowych)", True, SWIAT_LP),
    Opcja("sciezki_dydaktyczne", "Turystyka", "Ścieżki dydaktyczne (Lasy Państwowe)", True, PL),
    Opcja("zanocuj", "Turystyka", "Obszary „Zanocuj w lesie” (Lasy Państwowe)", True, PL),
    Opcja("baza_lp", "Turystyka", "Baza noclegowa Lasów Państwowych", True, PL),
    Opcja("biwaki", "Turystyka", "Biwaki, wiaty, schrony, miejsca na ognisko (OSM)", True, SWIAT),
    Opcja("widokowe", "Turystyka", "Punkty i wieże widokowe (OSM)", True, SWIAT),
    Opcja("stacje", "Turystyka", "Stacje i przystanki kolejowe (OSM)", True, SWIAT),
    Opcja("sklepy", "Turystyka", "Sklepy spożywcze (OSM)", False, SWIAT),
    Opcja("wody", "Wody", "Cieki, rowy, jeziora i stawy (OSM)", True, SWIAT),
    Opcja("zrodla", "Wody", "Źródła i punkty z wodą pitną (OSM)", True, SWIAT),
    Opcja("drogi", "Drogi", "Drogi publiczne z numerami dróg (OSM)", False, SWIAT),
    Opcja("drogi_lesne", "Drogi", "Drogi leśne i ścieżki (OSM, widoczne od 1:55 000)", True, SWIAT),
    Opcja("ulice", "Drogi", "Nazwy ulic (OSM, drobnym pismem)", False, SWIAT),
    Opcja("poziomice", "Teren", "Poziomice co 5, 10 albo 20 m zależnie od skali (EU-DEM / Copernicus DEM)", False, SWIAT),
    Opcja("pokrycie", "Teren", "Lasy i pola (wypełnienie) oraz obrysy bagien i piasków (OSM)", False, SWIAT),
    Opcja("budynki", "Teren", "Budynki (OSM, widoczne od 1:55 000)", False, SWIAT),
    Opcja("drzewostany", "Lasy", "Gatunki drzew – panujący gatunek w lasach państwowych (Lasy Państwowe)", False, PL),
    Opcja("siatka", "Dodatki", "Siatka kilometrowa PL-1992 z opisami (na wydrukach)", False, PL),
    Opcja("siatka_geo", "Dodatki", "Siatka kartograficzna: południki i równoleżniki z opisami (na wydrukach)", False, SWIAT),
    Opcja("cieniowanie", "Dodatki", "Cieniowanie rzeźby terenu (GUGiK NMT, online)", False, PL),
]

GDOS_LAYERS = {
    "parki_narodowe": ["GDOS:ParkiNarodowe"],
    "parki_krajobrazowe": ["GDOS:ParkiKrajobrazowe"],
    "rezerwaty": ["GDOS:Rezerwaty"],
    "ochk": ["GDOS:ObszaryChronionegoKrajobrazu"],
    "natura2000": ["GDOS:SpecjalneObszaryOchrony", "GDOS:ObszarySpecjalnejOchrony"],
}

# Opcje wymagające danych z OSM (Overpass)
OSM_KEYS = {"szlaki", "biwaki", "widokowe", "stacje", "sklepy", "wody", "zrodla", "drogi_lesne", "ulice", "drogi",
            "pokrycie", "budynki"}
POI_KEYS = ["biwaki", "widokowe", "stacje", "sklepy", "zrodla"]
