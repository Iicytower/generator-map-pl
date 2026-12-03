"""Nowa wersja programu z GitHub Releases: sprawdzanie i aktualizacja przez instalator.

Wersja zainstalowana instalatorem (plik instalacja.json w folderze programu) aktualizuje się sama: pobiera pełny
instalator i uruchamia go w trybie bez pytań. Wersja przenośna tylko informuje o nowej wersji.
"""
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from dataclasses import dataclass

import zadanie as zd

REPO = "Iicytower/generator-map-pl"
STRONA = f"https://github.com/{REPO}/releases/latest"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
UA = "generator-map-pl"
DOBA = 24 * 3600
# wywołanie z okna programu: okno samo sprawdza aktualizacje, proces generowania nie powinien o nich pisać
BEZ_SPRAWDZANIA = "GENERATOR_MAP_BEZ_AKTUALIZACJI"
INSTALATOR = ("generator-map-pl-instalator-windows.exe" if sys.platform == "win32"
              else "generator-map-pl-instalator-linux.run")
FOLDER = os.path.join(zd.domyslny_magazyn(), "aktualizacja")
# Linux: instalator uruchamia launcher (mapa.sh, mapa-gui.sh) po zamknięciu programu, bo QGIS z Flatpaka działa
# w piaskownicy, z której nie da się zainstalować programu; format pliku czyta generator/aktualizacja.sh
OCZEKUJACA = os.path.join(FOLDER, "oczekuje")


@dataclass
class Wydanie:
    wersja: str
    opis: str
    instalator: str   # adres instalatora albo "", jeśli wydanie go nie ma


def wersja():
    """Wersja z paczki (WERSJA.txt); None w kopii z gita."""
    try:
        with open(os.path.join(zd.ROOT, "WERSJA.txt"), encoding="utf-8") as f:
            return f.readline().strip()
    except OSError:
        return None


def numer(tag):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", tag or "")
    return tuple(map(int, m.groups())) if m else None


def instalacja():
    """Zapis instalatora: {"tryb": "user"/"system", "wariant": …}; None w wersji przenośnej."""
    try:
        with open(os.path.join(zd.ROOT, "instalacja.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def wlaczone():
    return zd.ustawienie("aktualizacje", True) and not os.environ.get(BEZ_SPRAWDZANIA)


def wlacz(tak):
    zd.zapisz_ustawienie("aktualizacje", tak)


def _pobierz_informacje(timeout):
    req = urllib.request.Request(API, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    url = next((a["browser_download_url"] for a in d.get("assets", []) if a.get("name") == INSTALATOR), "")
    return {"czas": time.time(), "wersja": d["tag_name"], "opis": d.get("body") or "", "instalator": url}


def sprawdz(wymus=False, timeout=5):
    """Nowsze wydanie albo None. Bez wymus GitHub jest pytany najwyżej raz na dobę, a w międzyczasie liczy się
    zapamiętany wynik. Z wymus błąd połączenia przechodzi dalej (OSError)."""
    obecna = numer(wersja())
    if not obecna:
        return None   # kopia z gita albo paczka sprzed numeracji SemVer
    d = zd.ustawienie("aktualizacje_wynik") or {}
    if wymus or time.time() - d.get("czas", 0) > DOBA:
        try:
            d = _pobierz_informacje(timeout)
        except (OSError, ValueError, KeyError):
            if wymus:
                raise
            d["czas"] = time.time()   # bez sieci nie próbujemy przy każdym uruchomieniu
        zd.zapisz_ustawienie("aktualizacje_wynik", d)
    nowa = numer(d.get("wersja"))
    if nowa and nowa > obecna:
        return Wydanie(d["wersja"], d.get("opis", ""), d.get("instalator", ""))
    return None


def mozna_zainstalowac(w):
    return bool(instalacja() and w.instalator)


def pobierz(w, postep=None):
    """Pobiera instalator do folderu danych użytkownika (widocznego też poza piaskownicą Flatpaka)."""
    os.makedirs(FOLDER, exist_ok=True)
    path = os.path.join(FOLDER, INSTALATOR)
    req = urllib.request.Request(w.instalator, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r, open(path + ".part", "wb") as f:
        total, done = int(r.headers.get("Content-Length") or 0), 0
        while chunk := r.read(1 << 16):
            f.write(chunk)
            done += len(chunk)
            if postep:
                postep(done, total)
    os.replace(path + ".part", path)
    return path


def zainstaluj(path, okno):
    """Uruchamia instalator po zamknięciu programu; okno: po aktualizacji otworzyć wersję z oknem.
    Wywołujący kończy program zaraz potem."""
    tryb = instalacja()["tryb"]
    if sys.platform == "win32":
        import ctypes
        # ShellExecute, nie subprocess: instalacja dla wszystkich wymaga podniesienia uprawnień (UAC);
        # os.startfile z argumentami jest dopiero w Pythonie 3.10
        args = f"/SILENT /SUPPRESSMSGBOXES /NORESTART /{'ALLUSERS' if tryb == 'system' else 'CURRENTUSER'}"
        if okno:
            args += " /URUCHOM=1"
        if ctypes.windll.shell32.ShellExecuteW(None, "open", path, args, None, 1) <= 32:
            raise OSError(f"nie udało się uruchomić instalatora {path}")
        return
    with open(OCZEKUJACA, "w", encoding="utf-8") as f:
        f.write(f"{path}\n{tryb}\n{'okno' if okno else 'terminal'}\n")


def posprzataj():
    """Usuwa instalator po zakończonej aktualizacji."""
    if os.path.isdir(FOLDER) and not os.path.exists(OCZEKUJACA):
        shutil.rmtree(FOLDER, ignore_errors=True)


def opis_wersji():
    return wersja() or "z repozytorium (bez numeru wersji)"
