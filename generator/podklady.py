"""Podkłady wydruków. Każdy wybrany podkład to osobny komplet PDF we własnym podfolderze „wydruki”."""
from dataclasses import dataclass

from warstwy import PL, SWIAT

# serwer BDOT10k GUGiK nie rysuje większości obiektów w skalach mniejszych niż ok. 1:47 000
BDOT_MAX_SKALA = 47000


@dataclass(frozen=True)
class Podklad:
    key: str
    label: str
    warstwa: str          # nazwa warstwy w projekcie QGIS; None – bez podkładu
    folder: str           # podfolder wydruków
    dopisek: str          # do nazwy pliku PDF
    tytul: str            # do nazwy układu wydruku
    zrodlo: str           # opis źródła na marginesie; None – bez podkładu
    magazyn: str = None   # klucz pokrycia magazynu, gdy podkład jest zapisywany w kaflach
    m_px: float = None    # rozdzielczość kopii w magazynie
    max_skala: int = None
    zasieg: str = PL

    @property
    def opis(self):
        return f"{self.label} [{self.zasieg}]"


PODKLADY = [
    Podklad("skala", "GUGiK – mapa topograficzna dobrana do skali wydruku", "Mapa topograficzna (GUGiK)",
            "podklad_wg_skali", "", "", "Podkład © GUGiK"),
    Podklad("10k", "GUGiK – mapa topograficzna 1:10 000 (wygląd jak przy dużym przybliżeniu; magazyn)",
            "Mapa topograficzna 1:10 000 (GUGiK, kopia lokalna)", "podklad_10k", "_podklad10k",
            " – podkład 1:10 000", "Podkład © GUGiK", "topo10k", 2.6458),
    Podklad("orto", "GUGiK – ortofotomapa 1,3 m/px (magazyn)", "Ortofotomapa (GUGiK, kopia lokalna)",
            "podklad_orto", "_orto", " – ortofotomapa", "Ortofotomapa © GUGiK", "orto", 1.3229),
    Podklad("bdot", "GUGiK – BDOT10k (tylko arkusze w skali do 1:47 000)", "BDOT10k (GUGiK)",
            "podklad_bdot10k", "_bdot10k", " – BDOT10k", "Podkład BDOT10k © GUGiK", max_skala=BDOT_MAX_SKALA),
    Podklad("otm", "OpenTopoMap – poziomice, styl topograficzny (online)", "OpenTopoMap",
            "podklad_opentopomap", "_opentopomap", " – OpenTopoMap",
            "Podkład © OpenTopoMap (CC-BY-SA), dane © współtwórcy OpenStreetMap, SRTM", zasieg=SWIAT),
    Podklad("cyclosm", "CyclOSM – styl rowerowy (online)", "CyclOSM",
            "podklad_cyclosm", "_cyclosm", " – CyclOSM",
            "Podkład CyclOSM (CC-BY-SA), dane © współtwórcy OpenStreetMap", zasieg=SWIAT),
    Podklad("brak", "bez podkładu – tylko warstwy z danymi", None,
            "bez_podkladu", "_bez_podkladu", " – bez podkładu", None, zasieg=SWIAT),
]
PO_KLUCZU = {p.key: p for p in PODKLADY}
WARSTWY = {p.warstwa for p in PODKLADY if p.warstwa}
# wartości z plików zadań sprzed wielokrotnego wyboru podkładów
STARE = {"oba": ["skala", "10k"]}


def normalizuj(value):
    """Lista kluczy podkładów z listy, tekstu z przecinkami albo starej wartości („oba”)."""
    if isinstance(value, str):
        value = value.split(",")
    keys = []
    for v in value or []:
        v = str(v).strip().lower()
        if v:
            keys += STARE.get(v, [v])
    keys = list(dict.fromkeys(keys))
    zle = [k for k in keys if k not in PO_KLUCZU]
    if zle:
        raise ValueError(f"nieznany podkład: {', '.join(zle)} (dozwolone: {', '.join(PO_KLUCZU)})")
    # kolejność jak w katalogu, żeby wydruki i podsumowanie zawsze wyglądały tak samo
    return [p.key for p in PODKLADY if p.key in keys]


def pasuje(p, sheet_scale):
    return p.max_skala is None or sheet_scale <= p.max_skala
