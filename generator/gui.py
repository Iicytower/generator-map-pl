"""Okno programu. Zbiera parametry, zapisuje plik zadania i uruchamia mapa.py jako osobny proces.

Generowanie działa w osobnym procesie: renderowanie QGIS nie blokuje okna i da się je przerwać.
"""
import codecs
import json
import os
import re
import sys

from qgis.PyQt.QtCore import Qt, QProcess, QProcessEnvironment, QThread, QUrl, pyqtSignal
from qgis.PyQt.QtGui import QDesktopServices, QFontDatabase, QTextCursor
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QProgressDialog, QPushButton,
    QScrollArea,
    QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

import aktualizacje as akt
import geo
import magazyn
import podklady as pk
import profile_ustawien as pu
import zadanie as zd
from warstwy import OPCJE, normalizuj

ZASIEG_INFO = "[Polska] – dane dostępne tylko w Polsce, [świat] – na całym świecie"

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKED, UNCHECKED = Qt.CheckState.Checked, Qt.CheckState.Unchecked
ROLE = Qt.ItemDataRole.UserRole


def fmt_point(p):
    return f"{p[0]:.6f}, {p[1]:.6f}"


class Watek(QThread):
    """Funkcja w tle (sprawdzanie i pobieranie aktualizacji); wynik wraca sygnałem do wątku okna."""
    gotowe = pyqtSignal(object)
    blad = pyqtSignal(str)
    postep = pyqtSignal(int, int)

    def __init__(self, parent, fn):
        super().__init__(parent)
        self.fn = fn
        self.przerwano = False

    def _postep(self, done, total):
        if self.przerwano:
            raise OSError("przerwano")
        self.postep.emit(done, total)

    def run(self):
        try:
            self.gotowe.emit(self.fn(self._postep))
        except (OSError, ValueError, KeyError) as e:
            if not self.przerwano:
                self.blad.emit(str(e))


class Okno(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Generator map turystycznych")
        self.proc = None
        self.decoder = None
        self.metas = {}
        self.zapisane_profile = {}

        # --- profile
        self.profil = QComboBox()
        self.profil.currentTextChanged.connect(self.opisz_profil)
        self.info_profil = QLabel()
        self.info_profil.setWordWrap(True)
        row_prof = QHBoxLayout()
        row_prof.addWidget(self.profil, 1)
        for label, slot in (("Wczytaj", self.wczytaj_profil), ("Zapisz jako nowy…", self.zapisz_profil_jako),
                            ("Nadpisz", self.nadpisz_profil), ("Zmień nazwę…", self.zmien_nazwe_profilu),
                            ("Usuń…", self.usun_profil)):
            b = QPushButton(label)
            b.clicked.connect(slot)
            row_prof.addWidget(b)
        box_profil = QGroupBox("Profil – zapisane ustawienia wydruków, warstw i podkładów (bez folderu i obszaru)")
        v = QVBoxLayout(box_profil)
        v.addLayout(row_prof)
        v.addWidget(self.info_profil)
        hint = QLabel("Wczytaj ustawia formularz według profilu (poza folderem, nazwą i narożnikami). Nadpisz "
                      f"zapisuje w profilu bieżące ustawienia formularza. Profile są w pliku {pu.PLIK}.")
        hint.setWordWrap(True)
        v.addWidget(hint)

        # --- folder i obszar
        self.folder = QLineEdit(zd.ostatni_folder())
        self.folder.editingFinished.connect(self.wczytaj_liste_obszarow)
        btn_folder = QPushButton("Wybierz…")
        btn_folder.clicked.connect(self.wybierz_folder)
        row_folder = QHBoxLayout()
        row_folder.addWidget(self.folder)
        row_folder.addWidget(btn_folder)

        self.nazwa = QComboBox()
        self.nazwa.setEditable(True)
        self.nazwa.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.nazwa.lineEdit().setPlaceholderText("np. Kozienice wschód")
        self.nazwa.activated.connect(self.wczytaj_obszar)
        self.nazwa.currentTextChanged.connect(self.odswiez)
        self.rog1, self.rog2 = QLineEdit(), QLineEdit()
        self.rog1.setPlaceholderText("np. 51.70, 21.20 albo 51°42'00\"N 21°12'00\"E")
        self.rog2.setPlaceholderText("przeciwległy narożnik")
        for w in (self.rog1, self.rog2):
            w.textChanged.connect(self.odswiez)
        self.info_obszar = QLabel()
        self.info_obszar.setWordWrap(True)

        box_obszar = QGroupBox("Obszar")
        f = QFormLayout(box_obszar)
        f.addRow("Folder zapisu:", row_folder)
        f.addRow("Nazwa obszaru:", self.nazwa)
        f.addRow("Pierwszy narożnik:", self.rog1)
        f.addRow("Drugi narożnik:", self.rog2)
        f.addRow("", self.info_obszar)
        hint = QLabel("Folder obszaru (wydruki, projekt QGIS, zadanie) powstanie w folderze zapisu; pobrane dane "
                      "trafiają do magazynu danych (niżej). Współrzędne najprościej skopiować z Google Maps: prawy "
                      "przycisk myszy na mapie, kliknięcie współrzędnych.")
        hint.setWordWrap(True)
        f.addRow(hint)

        # --- pojedyncze arkusze
        self.arkusze = {p: QCheckBox(p) for p in zd.FORMATY_ARKUSZY}
        row_ark = QHBoxLayout()
        for cb in self.arkusze.values():
            cb.toggled.connect(self.odswiez)
            row_ark.addWidget(cb)
        row_ark.addStretch()
        self.info_arkusze = QLabel()
        box_ark = QGroupBox("Pojedyncze arkusze z całym obszarem (skala dobierana automatycznie)")
        v = QVBoxLayout(box_ark)
        v.addLayout(row_ark)
        v.addWidget(self.info_arkusze)

        # --- zestawy
        self.zestawy = QListWidget()
        self.zestawy.setMinimumHeight(60)
        self.zestawy.setMaximumHeight(110)
        self.skala = QLineEdit("1:25 000")
        self.format_zestawu = QComboBox()
        self.format_zestawu.addItems(["A3", "A4"])
        btn_dodaj = QPushButton("Dodaj")
        btn_dodaj.clicked.connect(self.dodaj_zestaw)
        btn_usun = QPushButton("Usuń zaznaczony")
        btn_usun.clicked.connect(self.usun_zestaw)
        row_zes = QHBoxLayout()
        row_zes.addWidget(QLabel("Skala:"))
        row_zes.addWidget(self.skala)
        row_zes.addWidget(QLabel("Format kartek:"))
        row_zes.addWidget(self.format_zestawu)
        row_zes.addWidget(btn_dodaj)
        row_zes.addWidget(btn_usun)
        box_zes = QGroupBox("Zestawy kartek do sklejenia (zakładka 1 cm)")
        v = QVBoxLayout(box_zes)
        v.addLayout(row_zes)
        v.addWidget(self.zestawy)

        # --- obrazy
        self.obrazy = QListWidget()
        self.obrazy.setMinimumHeight(50)
        self.obrazy.setMaximumHeight(90)
        self.skala_obrazu = QLineEdit("1:25 000")
        btn_dodaj = QPushButton("Dodaj")
        btn_dodaj.clicked.connect(self.dodaj_obraz)
        btn_usun = QPushButton("Usuń zaznaczony")
        btn_usun.clicked.connect(self.usun_obraz)
        row_obr = QHBoxLayout()
        row_obr.addWidget(QLabel("Skala:"))
        row_obr.addWidget(self.skala_obrazu)
        row_obr.addWidget(btn_dodaj)
        row_obr.addWidget(btn_usun)
        self.formaty_obrazu = {}
        row_fmt = QHBoxLayout()
        row_fmt.addWidget(QLabel("Format:"))
        for key, label in zd.FORMATY_OBRAZU.items():
            cb = QCheckBox(label)
            cb.setChecked(key == "png")
            cb.toggled.connect(self.odswiez)
            row_fmt.addWidget(cb)
            self.formaty_obrazu[key] = cb
        self.dpi_obrazu = QComboBox()
        for d in zd.DPI_OBRAZU:
            self.dpi_obrazu.addItem(f"{d} dpi", d)
        self.dpi_obrazu.setCurrentIndex(self.dpi_obrazu.findData(300))
        self.dpi_obrazu.currentIndexChanged.connect(self.odswiez)
        row_fmt.addWidget(QLabel("Rozdzielczość:"))
        row_fmt.addWidget(self.dpi_obrazu)
        row_fmt.addStretch()
        self.podzial_obrazu = QCheckBox(f"Dziel duże obrazy na części do {zd.tys(geo.OBRAZ_CZESC_PX)} × "
                                        f"{zd.tys(geo.OBRAZ_CZESC_PX)} px (każda z własną georeferencją)")
        self.podzial_obrazu.toggled.connect(self.odswiez)
        box_obr = QGroupBox("Obrazy z całym obszarem w podanej skali (PNG / GeoTIFF, bez strat jakości)")
        v = QVBoxLayout(box_obr)
        v.addLayout(row_obr)
        v.addWidget(self.obrazy)
        v.addLayout(row_fmt)
        v.addWidget(self.podzial_obrazu)
        hint = QLabel("Obraz ma georeferencję w PL-1992 (GeoTIFF w pliku, PNG w plikach .pgw i .aux.xml), więc "
                      "otworzy się we właściwym miejscu w QGIS i aplikacjach z mapami offline. Legenda jak na "
                      "arkuszach – w rogu obrazu albo w osobnym pliku PNG.")
        hint.setWordWrap(True)
        v.addWidget(hint)

        # --- warstwy
        self.warstwy = QTreeWidget()
        self.warstwy.setHeaderHidden(True)
        self.warstwy.setMinimumHeight(420)
        groups, items = {}, {}
        for o in OPCJE:
            if o.group not in groups:
                g = QTreeWidgetItem(self.warstwy, [o.group])
                g.setFlags(g.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
                g.setExpanded(True)
                groups[o.group] = g
            it = QTreeWidgetItem(items[o.parent] if o.parent else groups[o.group], [o.opis])
            # warstwa z częściami: zaznaczenie zaznacza wszystkie części, stan wynika z części
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
            it.setData(0, ROLE, o.key)
            it.setCheckState(0, CHECKED if o.default else UNCHECKED)
            items[o.key] = it
        self.warstwy.itemChanged.connect(self.odswiez)
        box_warstwy = QGroupBox("Warstwy")
        v = QVBoxLayout(box_warstwy)
        v.addWidget(self.warstwy)
        v.addWidget(QLabel(ZASIEG_INFO))

        # --- podkłady
        self.podklady = {}
        box_podklady = QGroupBox("Podkłady wydruków (każdy zaznaczony to osobny komplet PDF)")
        v = QVBoxLayout(box_podklady)
        for p in pk.PODKLADY:
            cb = QCheckBox(p.opis)
            cb.setChecked(p.key == "skala")
            cb.toggled.connect(self.odswiez)
            v.addWidget(cb)
            self.podklady[p.key] = cb
        v.addWidget(QLabel(ZASIEG_INFO))
        hint = QLabel(f"„Magazyn” – kafle zapisywane w magazynie danych, pobierane raz. BDOT10k: serwer GUGiK "
                      f"rysuje go tylko w skalach do {geo.fmt_scale(pk.BDOT_MAX_SKALA)} – arkusze i zestawy "
                      "w mniejszej skali nie dostają tego wariantu. OpenTopoMap i CyclOSM to darmowe serwery "
                      "społeczności OSM, pobierane tylko przy eksporcie.")
        hint.setWordWrap(True)
        v.addWidget(hint)

        # --- opcje
        self.uzyj = QCheckBox("Użyj danych z magazynu (pobierz tylko brakujące kwadraty)")
        self.uzyj.setChecked(True)
        self.dpi = QComboBox()
        self.dpi.addItem("300 dpi", 300)
        self.dpi.addItem(f"600 dpi – ostrzejszy podkład, pliki ok. {zd.SIZE_600}× większe", 600)
        self.uzyj.toggled.connect(self.odswiez)
        self.dpi.currentIndexChanged.connect(self.odswiez)
        self.czarno_biale = QCheckBox("Wydruki czarno-białe (cała mapa w skali szarości)")
        self.czarno_biale.toggled.connect(self.odswiez)
        self.legenda = QCheckBox("Legenda ze skalą – w rogu mapy albo na osobnej kartce A4 w tym samym PDF")
        self.rog_legendy = QComboBox()
        for key, label in zd.POLOZENIA_LEGENDY.items():
            self.rog_legendy.addItem(label, key)
        self.rog_legendy.setEnabled(False)
        self.legenda.toggled.connect(self.rog_legendy.setEnabled)
        self.legenda.toggled.connect(self.odswiez)
        box_opcje = QGroupBox("Opcje")
        f = QFormLayout(box_opcje)
        f.addRow(self.uzyj)
        f.addRow("Rozdzielczość:", self.dpi)
        f.addRow(self.czarno_biale)
        f.addRow(self.legenda)
        f.addRow("Położenie legendy:", self.rog_legendy)

        # --- magazyn danych
        self.magazyn = QLineEdit(zd.folder_magazynu())
        self.magazyn.editingFinished.connect(self.zmien_magazyn)
        btn_magazyn = QPushButton("Wybierz…")
        btn_magazyn.clicked.connect(self.wybierz_magazyn)
        row_mag = QHBoxLayout()
        row_mag.addWidget(self.magazyn)
        row_mag.addWidget(btn_magazyn)
        self.info_magazyn = QLabel()
        btn_czysc_obszar = QPushButton("Wyczyść dane tego obszaru…")
        btn_czysc_obszar.clicked.connect(self.wyczysc_obszar)
        btn_czysc_wszystko = QPushButton("Wyczyść cały magazyn…")
        btn_czysc_wszystko.clicked.connect(self.wyczysc_wszystko)
        row_czysc = QHBoxLayout()
        row_czysc.addWidget(self.info_magazyn)
        row_czysc.addStretch()
        row_czysc.addWidget(btn_czysc_obszar)
        row_czysc.addWidget(btn_czysc_wszystko)
        box_mag = QGroupBox("Magazyn danych (wspólny dla wszystkich obszarów)")
        f = QFormLayout(box_mag)
        f.addRow("Folder:", row_mag)
        f.addRow(row_czysc)
        hint = QLabel(f"Dane są zapisywane w kwadratach ok. {magazyn.CELL_KM:.0f} × {magazyn.CELL_KM:.0f} km; kolejne "
                      "obszary pobierają tylko brakujące. Projekty QGIS korzystają z magazynu – po wyczyszczeniu "
                      "danych otworzą się bez nich do czasu ponownego generowania. Wydruki PDF zostają.")
        hint.setWordWrap(True)
        f.addRow(hint)

        # --- program i aktualizacje
        self.auto_akt = QCheckBox("Sprawdzaj przy uruchomieniu (raz dziennie), czy jest nowa wersja")
        self.auto_akt.setChecked(akt.wlaczone())
        self.auto_akt.toggled.connect(akt.wlacz)
        btn_akt = QPushButton("Sprawdź aktualizacje")
        btn_akt.clicked.connect(lambda: self.sprawdz_aktualizacje(True))
        row_akt = QHBoxLayout()
        row_akt.addWidget(QLabel(f"Wersja: {akt.opis_wersji()}"))
        row_akt.addStretch()
        row_akt.addWidget(btn_akt)
        box_program = QGroupBox("Program")
        v = QVBoxLayout(box_program)
        v.addLayout(row_akt)
        v.addWidget(self.auto_akt)
        hint = QLabel(f"Ustawienia i profile są w folderze {zd.domyslny_magazyn()}.")
        hint.setWordWrap(True)
        v.addWidget(hint)

        self.podsumowanie = QLabel()
        self.podsumowanie.setWordWrap(True)
        self.podsumowanie.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box_pods = QGroupBox("Podsumowanie")
        QVBoxLayout(box_pods).addWidget(self.podsumowanie)

        form = QWidget()
        v = QVBoxLayout(form)
        for w in (box_profil, box_obszar, box_ark, box_zes, box_obr, box_warstwy, box_podklady, box_opcje, box_mag, box_pods,
                  box_program):
            v.addWidget(w)
        v.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(form)

        # --- dziennik
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.postep = QProgressBar()
        self.postep.setVisible(False)
        right = QWidget()
        v = QVBoxLayout(right)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(QLabel("Przebieg:"))
        v.addWidget(self.log)
        v.addWidget(self.postep)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(scroll)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        # --- przyciski
        self.btn_wczytaj = QPushButton("Wczytaj zadanie…")
        self.btn_wczytaj.clicked.connect(self.wczytaj_zadanie)
        self.btn_zapisz = QPushButton("Zapisz zadanie…")
        self.btn_zapisz.clicked.connect(self.zapisz_zadanie)
        self.btn_otworz = QPushButton("Otwórz folder obszaru")
        self.btn_otworz.clicked.connect(self.otworz_folder)
        self.btn_generuj = QPushButton("Generuj mapy…")
        self.btn_generuj.setDefault(True)
        self.btn_generuj.clicked.connect(self.generuj)
        self.btn_przerwij = QPushButton("Przerwij")
        self.btn_przerwij.setEnabled(False)
        self.btn_przerwij.clicked.connect(self.przerwij)
        buttons = QHBoxLayout()
        for b in (self.btn_wczytaj, self.btn_zapisz, self.btn_otworz):
            buttons.addWidget(b)
        buttons.addStretch()
        buttons.addWidget(self.btn_generuj)
        buttons.addWidget(self.btn_przerwij)

        # --- pasek nowej wersji
        self.wydanie = None
        self.info_akt = QLabel()
        btn_co_nowego = QPushButton("Co nowego…")
        btn_co_nowego.clicked.connect(self.pokaz_zmiany)
        self.btn_aktualizuj = QPushButton()
        self.btn_aktualizuj.clicked.connect(self.aktualizuj)
        self.pasek_akt = QWidget()
        row = QHBoxLayout(self.pasek_akt)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.info_akt, 1)
        row.addWidget(btn_co_nowego)
        row.addWidget(self.btn_aktualizuj)
        self.pasek_akt.setVisible(False)

        root = QVBoxLayout(self)
        root.addWidget(self.pasek_akt)
        root.addWidget(splitter)
        root.addLayout(buttons)
        self.form = form
        self.resize(1200, 820)
        self.wczytaj_liste_obszarow()
        self.odswiez_magazyn()
        self.odswiez_profile()
        self.odswiez()
        self.watek_akt = None
        if akt.wlaczone():
            self.sprawdz_aktualizacje(False)

    # --- formularz ------------------------------------------------------------------------------

    def slownik(self):
        keys = sorted(normalizuj(it.data(0, ROLE) for it in self.elementy_warstw() if it.checkState(0) == CHECKED))
        return {
            "folder": self.folder.text(), "nazwa": self.nazwa.currentText(),
            "rog1": self.rog1.text(), "rog2": self.rog2.text(),
            "arkusze": [p for p, cb in self.arkusze.items() if cb.isChecked()],
            "zestawy": [self.zestawy.item(i).data(ROLE) for i in range(self.zestawy.count())],
            "warstwy": keys, "podklady": [k for k, cb in self.podklady.items() if cb.isChecked()],
            "dpi": self.dpi.currentData(),
            "uzyj_pobranych": self.uzyj.isChecked(),
            "legenda": self.rog_legendy.currentData() if self.legenda.isChecked() else None,
            "czarno_biale": self.czarno_biale.isChecked(),
            "obrazy": [self.obrazy.item(i).data(ROLE) for i in range(self.obrazy.count())],
            "obraz_formaty": [k for k, cb in self.formaty_obrazu.items() if cb.isChecked()],
            "obraz_dpi": self.dpi_obrazu.currentData(),
            "obraz_podzial": self.podzial_obrazu.isChecked(),
        }

    def wypelnij(self, d):
        """Ustawia formularz według pliku zadania; pominięte pola zostają bez zmian."""
        if d.get("folder"):
            self.folder.setText(d["folder"])
            self.wczytaj_liste_obszarow()
        if d.get("nazwa"):
            self.nazwa.setCurrentText(d["nazwa"])
        for key, w in (("rog1", self.rog1), ("rog2", self.rog2)):
            if d.get(key):
                w.setText(fmt_point(d[key]) if isinstance(d[key], (list, tuple)) else str(d[key]))
        if "arkusze" in d:
            for p, cb in self.arkusze.items():
                cb.setChecked(p in [str(a).upper() for a in d["arkusze"]])
        if "zestawy" in d:
            self.zestawy.clear()
            for z in d["zestawy"]:
                self.dodaj_pozycje(int(geo.parse_scale(str(z["skala"]))), str(z.get("format") or "A3").upper())
        if "obrazy" in d:
            self.obrazy.clear()
            for scale in d["obrazy"]:
                self.dodaj_obraz_pozycje(geo.parse_scale(str(scale)))
        if d.get("obraz_formaty") is not None:
            for k, cb in self.formaty_obrazu.items():
                cb.setChecked(k in [str(f).lower() for f in d["obraz_formaty"]])
        if d.get("obraz_dpi"):
            self.dpi_obrazu.setCurrentIndex(max(0, self.dpi_obrazu.findData(int(d["obraz_dpi"]))))
        if "obraz_podzial" in d:
            self.podzial_obrazu.setChecked(bool(d["obraz_podzial"]))
        if d.get("warstwy") is not None:
            self.ustaw_warstwy(set(d["warstwy"]))
        if "uzyj_pobranych" in d:
            self.uzyj.setChecked(bool(d["uzyj_pobranych"]))
        if d.get("podklady") is not None or d.get("podklad"):
            keys = pk.normalizuj(d["podklady"] if d.get("podklady") is not None else d["podklad"])
            for k, cb in self.podklady.items():
                cb.blockSignals(True)
                cb.setChecked(k in keys)
                cb.blockSignals(False)
        if d.get("dpi"):
            self.dpi.setCurrentIndex(max(0, self.dpi.findData(int(d["dpi"]))))
        if "czarno_biale" in d:
            self.czarno_biale.setChecked(bool(d["czarno_biale"]))
        if "legenda" in d:
            self.legenda.setChecked(bool(d["legenda"]))
            if d["legenda"]:
                self.rog_legendy.setCurrentIndex(max(0, self.rog_legendy.findData(d["legenda"])))
        self.odswiez()

    def elementy_warstw(self):
        """Elementy drzewa z kluczem warstwy (bez nagłówków grup), także części warstw."""
        out, stack = [], [self.warstwy.topLevelItem(i) for i in range(self.warstwy.topLevelItemCount())]
        while stack:
            it = stack.pop()
            if it.data(0, ROLE):
                out.append(it)
            stack += [it.child(j) for j in range(it.childCount())]
        return out

    def ustaw_warstwy(self, keys):
        keys = normalizuj(keys)
        self.warstwy.blockSignals(True)
        # tylko liście: stan warstw z częściami i grup wynika z ich elementów
        for it in self.elementy_warstw():
            if not it.childCount():
                it.setCheckState(0, CHECKED if it.data(0, ROLE) in keys else UNCHECKED)
        self.warstwy.blockSignals(False)

    def wczytaj_liste_obszarow(self):
        try:
            folder = zd.sprawdz_folder(self.folder.text())
        except ValueError:
            folder = ""
        self.metas = {m["name"]: m for m in zd.zapisane_obszary(folder)} if folder else {}
        current = self.nazwa.currentText()
        self.nazwa.blockSignals(True)
        self.nazwa.clear()
        self.nazwa.addItems(sorted(self.metas))
        self.nazwa.setCurrentText(current)
        self.nazwa.blockSignals(False)
        self.odswiez()

    def wybierz_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Folder zapisu", self.folder_startowy())
        if folder:
            self.folder.setText(folder)
            self.wczytaj_liste_obszarow()

    def folder_startowy(self):
        path = self.folder.text().strip() or zd.ostatni_folder()
        while path and not os.path.isdir(path) and os.path.dirname(path) != path:
            path = os.path.dirname(path)
        return path

    def wczytaj_obszar(self, _index=None):
        meta = self.metas.get(self.nazwa.currentText())
        if not meta:
            return
        self.rog1.setText(fmt_point(meta["p1"]))
        self.rog2.setText(fmt_point(meta["p2"]))
        self.ustaw_warstwy(set(meta["layers"]))
        self.odswiez()

    def dodaj_pozycje(self, scale, paper):
        it = QListWidgetItem()
        it.setData(ROLE, {"skala": scale, "format": paper})
        self.zestawy.addItem(it)

    def dodaj_zestaw(self):
        try:
            scale = geo.parse_scale(self.skala.text())
        except ValueError as e:
            QMessageBox.warning(self, "Skala", f"Nieprawidłowa skala: {e}")
            return
        self.dodaj_pozycje(scale, self.format_zestawu.currentText())
        self.odswiez()

    def usun_zestaw(self):
        for it in self.zestawy.selectedItems():
            self.zestawy.takeItem(self.zestawy.row(it))
        self.odswiez()

    def dodaj_obraz_pozycje(self, scale):
        it = QListWidgetItem()
        it.setData(ROLE, scale)
        self.obrazy.addItem(it)

    def dodaj_obraz(self):
        try:
            scale = geo.parse_scale(self.skala_obrazu.text())
        except ValueError as e:
            QMessageBox.warning(self, "Skala", f"Nieprawidłowa skala: {e}")
            return
        if scale not in [self.obrazy.item(i).data(ROLE) for i in range(self.obrazy.count())]:
            self.dodaj_obraz_pozycje(scale)
        self.odswiez()

    def usun_obraz(self):
        for it in self.obrazy.selectedItems():
            self.obrazy.takeItem(self.obrazy.row(it))
        self.odswiez()

    def odswiez(self, *_):
        d = self.slownik()
        box = None
        if d["rog1"].strip() and d["rog2"].strip():
            try:
                p1, p2 = geo.parse_point(d["rog1"]), geo.parse_point(d["rog2"])
                w, h = zd.sprawdz_obszar(p1, p2)
                box = geo.ll_box_to_2180(p1, p2)
                self.info_obszar.setText(f"{w:.1f} × {h:.1f} km ({w * h:.0f} km²)")
            except ValueError as e:
                self.info_obszar.setText(f"! {str(e).capitalize()}")
        else:
            self.info_obszar.setText("")

        self.info_arkusze.setText("\n".join(zd.opis_arkusza(geo.plan_single(p, box)) for p in d["arkusze"])
                                  if box else "")
        for i, z in enumerate(d["zestawy"], 1):
            text = f"{geo.fmt_scale(z['skala'])}, kartki {z['format']}"
            if box:
                ts = geo.plan_tiles(z["format"], z["skala"], box, i)
                text += f": {zd.opis_zestawu(ts)}"
                if ts.rows * ts.cols > zd.DUZO_KARTEK:
                    text += " – dużo kartek"
            self.zestawy.item(i - 1).setText(text)
        for i, scale in enumerate(d["obrazy"]):
            text = geo.fmt_scale(scale)
            if box:
                o = geo.plan_image(scale, d["obraz_dpi"], box, d["obraz_podzial"])
                text += f", {zd.opis_obrazu(o, d['obraz_formaty'])}" + (" – duży obraz" if zd.duzy_obraz(o) else "")
            self.obrazy.item(i).setText(text)

        try:
            z = zd.zadanie_ze_slownika(d)
            self.podsumowanie.setText("\n".join(zd.opis(z, zd.przygotuj(z))))
        except ValueError as e:
            self.podsumowanie.setText(f"Do uzupełnienia: {e}.")

    # --- profile -------------------------------------------------------------------------------

    def profile(self):
        try:
            return pu.wczytaj()
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Profile", f"Nie udało się wczytać profili: {e}")
            return {}

    def odswiez_profile(self, wybrany=None):
        wybrany = wybrany or self.profil.currentText()
        self.profil.blockSignals(True)
        self.profil.clear()
        self.zapisane_profile = self.profile()
        self.profil.addItems(list(self.zapisane_profile))
        if wybrany:
            self.profil.setCurrentText(wybrany)
        self.profil.blockSignals(False)
        self.opisz_profil()

    def opisz_profil(self, *_):
        d = self.zapisane_profile.get(self.profil.currentText())
        self.info_profil.setText(pu.opis(d) if d else "Brak zapisanych profili.")

    def wybrany_profil(self, tytul):
        nazwa = self.profil.currentText()
        if not nazwa:
            QMessageBox.warning(self, tytul, "Nie wybrano profilu.")
        return nazwa

    def zapisz_w_profilu(self, tytul, nazwa):
        try:
            pu.zapisz(nazwa, self.slownik())
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, tytul, f"Nie udało się zapisać profilu: {e}")
            return
        self.odswiez_profile(nazwa.strip())

    def wczytaj_profil(self):
        nazwa = self.wybrany_profil("Wczytaj profil")
        if not nazwa:
            return
        try:
            self.wypelnij(pu.profil(nazwa))
        except (OSError, ValueError, KeyError, TypeError) as e:
            QMessageBox.warning(self, "Wczytaj profil", f"Nie udało się wczytać profilu „{nazwa}”: {e}")

    def zapisz_profil_jako(self):
        nazwa, ok = QInputDialog.getText(self, "Zapisz jako nowy profil",
                                         "Nazwa profilu (zapisane zostaną bieżące ustawienia bez folderu i obszaru):")
        if not ok or not nazwa.strip():
            return
        if nazwa.strip() in self.profile() and QMessageBox.question(
                self, "Zapisz jako nowy profil",
                f"Profil „{nazwa.strip()}” już istnieje. Nadpisać?") != QMessageBox.StandardButton.Yes:
            return
        self.zapisz_w_profilu("Zapisz jako nowy profil", nazwa)

    def nadpisz_profil(self):
        nazwa = self.wybrany_profil("Nadpisz profil")
        if nazwa and QMessageBox.question(
                self, "Nadpisz profil",
                f"Zapisać bieżące ustawienia w profilu „{nazwa}”? Poprzednie ustawienia profilu "
                "przepadną.") == QMessageBox.StandardButton.Yes:
            self.zapisz_w_profilu("Nadpisz profil", nazwa)

    def zmien_nazwe_profilu(self):
        stara = self.wybrany_profil("Zmień nazwę profilu")
        if not stara:
            return
        nowa, ok = QInputDialog.getText(self, "Zmień nazwę profilu", "Nowa nazwa:", text=stara)
        if not ok or nowa.strip() == stara:
            return
        try:
            pu.zmien_nazwe(stara, nowa)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Zmień nazwę profilu", f"Nie udało się zmienić nazwy: {e}")
            return
        self.odswiez_profile(nowa.strip())

    def usun_profil(self):
        nazwa = self.wybrany_profil("Usuń profil")
        if not nazwa or QMessageBox.question(
                self, "Usuń profil", f"Usunąć profil „{nazwa}”?") != QMessageBox.StandardButton.Yes:
            return
        try:
            pu.usun(nazwa)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Usuń profil", f"Nie udało się usunąć profilu: {e}")
        self.odswiez_profile()

    # --- magazyn danych -------------------------------------------------------------------------

    def zmien_magazyn(self):
        try:
            path = zd.ustaw_magazyn(self.magazyn.text())
        except ValueError as e:
            QMessageBox.warning(self, "Magazyn danych", f"{str(e).capitalize()}.")
            self.magazyn.setText(zd.folder_magazynu())
            return
        self.magazyn.setText(path)
        self.odswiez_magazyn()
        self.odswiez()

    def wybierz_magazyn(self):
        folder = QFileDialog.getExistingDirectory(self, "Magazyn danych", self.magazyn.text())
        if folder:
            self.magazyn.setText(folder)
            self.zmien_magazyn()

    def odswiez_magazyn(self):
        mag = magazyn.Magazyn(zd.folder_magazynu())
        self.info_magazyn.setText(f"Zajęte: {mag.rozmiar_mb():.0f} MB" if os.path.isdir(mag.folder) else "Pusty")

    def zasieg_formularza(self):
        try:
            return zd.przygotuj(zd.zadanie_ze_slownika(self.slownik())).data_box
        except ValueError:
            pass
        try:
            return geo.grow(geo.ll_box_to_2180(geo.parse_point(self.rog1.text()), geo.parse_point(self.rog2.text())),
                            500)
        except ValueError:
            return None

    def wyczysc_obszar(self):
        box = self.zasieg_formularza()
        if box is None:
            QMessageBox.warning(self, "Wyczyść dane obszaru", "Podaj narożniki obszaru albo wybierz zapisany obszar.")
            return
        answer = QMessageBox.question(
            self, "Wyczyść dane obszaru",
            f"Usunąć z magazynu dane pod obszarem „{self.nazwa.currentText() or 'bez nazwy'}”?\n\n"
            f"Usuwane są całe kwadraty (ok. {magazyn.CELL_KM:.0f} km) pod obszarem; obiekty wychodzące poza nie zostają. "
            "Inne obszary w tym miejscu też stracą te dane do czasu ponownego generowania. Wydruki PDF zostają.")
        if answer == QMessageBox.StandardButton.Yes:
            self.czysc(box)

    def wyczysc_wszystko(self):
        mag = magazyn.Magazyn(zd.folder_magazynu())
        answer = QMessageBox.question(
            self, "Wyczyść cały magazyn",
            f"Usunąć wszystkie pobrane dane ({mag.rozmiar_mb():.0f} MB) z {mag.folder}?\n\n"
            "Projekty QGIS wszystkich obszarów otworzą się bez nich do czasu ponownego generowania. "
            "Wydruki PDF zostają.")
        if answer == QMessageBox.StandardButton.Yes:
            self.czysc(None)

    def czysc(self, box):
        try:
            magazyn.wyczysc(magazyn.Magazyn(zd.folder_magazynu()), box)
        except (OSError, RuntimeError) as e:
            QMessageBox.warning(self, "Magazyn danych", f"Nie udało się wyczyścić magazynu: {e}")
        self.odswiez_magazyn()
        self.odswiez()

    # --- pliki zadań ----------------------------------------------------------------------------

    def zadanie(self):
        try:
            return zd.zadanie_ze_slownika(self.slownik())
        except ValueError as e:
            QMessageBox.warning(self, "Niekompletne zadanie", f"{str(e).capitalize()}.")
            return None

    def wczytaj_zadanie(self):
        path, _ = QFileDialog.getOpenFileName(self, "Wczytaj zadanie", self.folder_startowy(), "Zadanie (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                self.wypelnij(json.load(f))
        except (OSError, ValueError, KeyError, TypeError) as e:
            QMessageBox.warning(self, "Wczytaj zadanie", f"Nie udało się wczytać {path}: {e}")

    def zapisz_zadanie(self):
        z = self.zadanie()
        if not z:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Zapisz zadanie", os.path.join(self.folder_startowy(),
                                                                                   f"{z.slug}.json"),
                                              "Zadanie (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(z.do_slownika(), f, ensure_ascii=False, indent=1)

    def otworz_folder(self):
        try:
            z = zd.zadanie_ze_slownika(self.slownik())
            path = z.out_dir if os.path.isdir(z.out_dir) else z.folder
        except ValueError:
            path = self.folder_startowy()
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # --- generowanie ----------------------------------------------------------------------------

    def generuj(self):
        if not self.zadanie():
            return
        folder = QFileDialog.getExistingDirectory(
            self, "Gdzie zapisać mapy? (w tym folderze powstanie folder obszaru)", self.folder_startowy())
        if not folder:
            return
        self.folder.setText(folder)
        self.wczytaj_liste_obszarow()
        z = self.zadanie()
        if not z:
            return
        try:
            zd.ustaw_magazyn(self.magazyn.text())
        except ValueError as e:
            QMessageBox.warning(self, "Magazyn danych", f"{str(e).capitalize()}.")
            return
        # proces generowania nie ma wejścia, więc pytania zadaje okno, a proces dostaje --tak
        Yes, No = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        for text, default in zd.pytania(z, zd.przygotuj(z)):
            if QMessageBox.question(self, "Generuj mapy", text, Yes | No, Yes if default else No) != Yes:
                return
        os.makedirs(z.out_dir, exist_ok=True)
        path = os.path.join(z.out_dir, "zadanie.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(z.do_slownika(), f, ensure_ascii=False, indent=1)
        zd.zapamietaj_folder(z.folder)

        self.log.clear()
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert(akt.BEZ_SPRAWDZANIA, "1")
        if sys.platform.startswith("linux"):
            env.insert("QT_QPA_PLATFORM", "offscreen")
        self.proc.setProcessEnvironment(env)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self.czytaj)
        self.proc.finished.connect(self.koniec)
        self.proc.errorOccurred.connect(self.blad_procesu)
        self.proc.start(sys.executable, ["-u", os.path.join(HERE, "mapa.py"), "--zadanie", path, "--tak"])
        self.proc.closeWriteChannel()
        self.zajety(True)

    def zajety(self, busy):
        self.form.setEnabled(not busy)
        for b in (self.btn_wczytaj, self.btn_generuj):
            b.setEnabled(not busy)
        self.btn_przerwij.setEnabled(busy)
        self.postep.setRange(0, 0)
        self.postep.setVisible(busy)

    def dopisz(self, text):
        self.log.moveCursor(QTextCursor.MoveOperation.End)
        self.log.insertPlainText(text)
        self.log.ensureCursorVisible()

    def czytaj(self):
        text = self.decoder.decode(bytes(self.proc.readAllStandardOutput()))
        self.dopisz(text)
        steps = re.findall(r"\[(\d+)/(\d+)\]", text)
        if steps:
            i, n = map(int, steps[-1])
            self.postep.setRange(0, n)
            self.postep.setValue(i - 1)

    def koniec(self, code, status):
        self.dopisz(self.decoder.decode(b"", final=True))
        if status == QProcess.ExitStatus.CrashExit:
            self.dopisz("\n[Przerwano]\n")
        elif code:
            self.dopisz(f"\n[Zakończono z błędem, kod {code}]\n")
        self.zajety(False)
        self.odswiez_magazyn()
        self.odswiez()

    def blad_procesu(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.dopisz(f"\nNie udało się uruchomić {sys.executable}: {self.proc.errorString()}\n")
            self.zajety(False)

    def przerwij(self):
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()

    # --- aktualizacje ---------------------------------------------------------------------------

    def sprawdz_aktualizacje(self, recznie):
        if self.watek_akt and self.watek_akt.isRunning():
            return
        if recznie and not akt.numer(akt.wersja()):
            QMessageBox.information(self, "Aktualizacje", "Ta kopia programu nie ma numeru wersji – aktualizacje "
                                    "działają w paczkach i instalatorach z GitHub Releases.")
            return
        self.watek_akt = Watek(self, lambda _postep: akt.sprawdz(wymus=recznie, timeout=15 if recznie else 5))
        self.watek_akt.gotowe.connect(lambda w: self.wynik_sprawdzania(w, recznie))
        if recznie:
            self.watek_akt.blad.connect(lambda e: QMessageBox.warning(
                self, "Aktualizacje", f"Nie udało się sprawdzić, czy jest nowa wersja:\n{e}"))
        self.watek_akt.start()

    def wynik_sprawdzania(self, w, recznie):
        self.wydanie = w
        if not w:
            self.pasek_akt.setVisible(False)
            if recznie:
                QMessageBox.information(self, "Aktualizacje", f"Masz najnowszą wersję ({akt.opis_wersji()}).")
            return
        self.info_akt.setText(f"<b>Dostępna nowa wersja programu: {w.wersja}</b> (masz {akt.opis_wersji()}).")
        self.btn_aktualizuj.setText("Aktualizuj…" if akt.mozna_zainstalowac(w) else "Pobierz ze strony…")
        self.pasek_akt.setVisible(True)
        if recznie:
            self.aktualizuj()

    def pokaz_zmiany(self):
        box = QMessageBox(self)
        box.setWindowTitle(f"Co nowego w {self.wydanie.wersja}")
        box.setTextFormat(Qt.TextFormat.MarkdownText)
        box.setText(self.wydanie.opis or "Brak opisu zmian.")
        box.exec()

    def aktualizuj(self):
        w = self.wydanie
        if not akt.mozna_zainstalowac(w):
            QDesktopServices.openUrl(QUrl(akt.STRONA))
            return
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Aktualizacja", "Poczekaj na koniec generowania map albo je przerwij.")
            return
        Yes, No = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        if QMessageBox.question(
                self, "Aktualizacja", f"Zainstalować wersję {w.wersja}? Program pobierze instalator, zamknie się na "
                "czas instalacji i uruchomi ponownie. Niezapisane zmiany w formularzu przepadną – w razie potrzeby "
                "najpierw zapisz zadanie albo profil.", Yes | No, Yes) != Yes:
            return
        dlg = QProgressDialog("Pobieranie instalatora…", "Anuluj", 0, 0, self)
        dlg.canceled.connect(lambda: setattr(watek, "przerwano", True))
        dlg.setWindowTitle("Aktualizacja")
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        watek = Watek(self, lambda postep: akt.pobierz(w, postep))

        def postep(done, total):
            dlg.setMaximum(total // 1024)
            dlg.setValue(done // 1024)

        def gotowe(path):
            if watek.przerwano:
                return
            dlg.canceled.disconnect()
            dlg.close()
            watek.wait()
            try:
                akt.zainstaluj(path, okno=True)
            except OSError as e:
                QMessageBox.warning(self, "Aktualizacja", str(e))
                return
            QApplication.quit()

        def blad(e):
            dlg.close()
            QMessageBox.warning(self, "Aktualizacja", f"Nie udało się pobrać instalatora:\n{e}")

        watek.postep.connect(postep)
        watek.gotowe.connect(gotowe)
        watek.blad.connect(blad)
        watek.start()

    def closeEvent(self, event):
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            answer = QMessageBox.question(self, "Generowanie trwa", "Przerwać generowanie map i zamknąć program?")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.proc.kill()
            self.proc.waitForFinished(5000)
        # wątki w tle (sprawdzanie, pobieranie aktualizacji) muszą się skończyć przed zniszczeniem okna
        for t in self.findChildren(Watek):
            t.przerwano = True
            t.wait(20000)
        event.accept()


def main():
    zd.przenies_stare_ustawienia()
    akt.posprzataj()
    app = QApplication(sys.argv)
    app.setApplicationName("Generator map turystycznych")
    w = Okno()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
