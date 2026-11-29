"""Katalog warstw do wyboru: klucz, grupa, opis, domyślnie włączona."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Opcja:
    key: str
    group: str
    label: str
    default: bool


OPCJE = [
    Opcja("parki_narodowe", "Ochrona przyrody (GDOŚ)", "Parki narodowe", True),
    Opcja("parki_krajobrazowe", "Ochrona przyrody (GDOŚ)", "Parki krajobrazowe z otulinami", True),
    Opcja("rezerwaty", "Ochrona przyrody (GDOŚ)", "Rezerwaty przyrody", True),
    Opcja("ochk", "Ochrona przyrody (GDOŚ)", "Obszary chronionego krajobrazu", False),
    Opcja("natura2000", "Ochrona przyrody (GDOŚ)", "Natura 2000 (siedliskowe i ptasie)", False),
    Opcja("szlaki", "Turystyka", "Szlaki turystyczne (OSM + szlaki Lasów Państwowych)", True),
    Opcja("sciezki_dydaktyczne", "Turystyka", "Ścieżki dydaktyczne (Lasy Państwowe)", True),
    Opcja("zanocuj", "Turystyka", "Obszary „Zanocuj w lesie” (Lasy Państwowe)", True),
    Opcja("baza_lp", "Turystyka", "Baza noclegowa Lasów Państwowych", True),
    Opcja("biwaki", "Turystyka", "Biwaki, wiaty, schrony, miejsca na ognisko (OSM)", True),
    Opcja("widokowe", "Turystyka", "Punkty i wieże widokowe (OSM)", True),
    Opcja("stacje", "Turystyka", "Stacje i przystanki kolejowe (OSM)", True),
    Opcja("sklepy", "Turystyka", "Sklepy spożywcze (OSM)", False),
    Opcja("wody", "Wody", "Cieki, rowy, jeziora i stawy (OSM)", True),
    Opcja("zrodla", "Wody", "Źródła i punkty z wodą pitną (OSM)", True),
    Opcja("drogi_lesne", "Drogi", "Drogi leśne i ścieżki (OSM, widoczne od 1:55 000)", True),
    Opcja("ulice", "Drogi", "Nazwy ulic (OSM, drobnym pismem)", False),
    Opcja("drzewostany", "Lasy", "Gatunki drzew – panujący gatunek w lasach państwowych (Lasy Państwowe)", False),
    Opcja("siatka", "Dodatki", "Siatka kilometrowa PL-1992 z opisami (na wydrukach)", False),
    Opcja("siatka_geo", "Dodatki", "Siatka kartograficzna: południki i równoleżniki z opisami (na wydrukach)", False),
    Opcja("cieniowanie", "Dodatki", "Cieniowanie rzeźby terenu (GUGiK NMT, online)", False),
]

GDOS_LAYERS = {
    "parki_narodowe": ["GDOS:ParkiNarodowe"],
    "parki_krajobrazowe": ["GDOS:ParkiKrajobrazowe"],
    "rezerwaty": ["GDOS:Rezerwaty"],
    "ochk": ["GDOS:ObszaryChronionegoKrajobrazu"],
    "natura2000": ["GDOS:SpecjalneObszaryOchrony", "GDOS:ObszarySpecjalnejOchrony"],
}

# Opcje wymagające danych z OSM (Overpass)
OSM_KEYS = {"szlaki", "biwaki", "widokowe", "stacje", "sklepy", "wody", "zrodla", "drogi_lesne", "ulice"}
POI_KEYS = ["biwaki", "widokowe", "stacje", "sklepy", "zrodla"]
