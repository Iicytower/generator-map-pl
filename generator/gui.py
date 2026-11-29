"""Okno programu. Zbiera parametry, zapisuje plik zadania i uruchamia mapa.py jako osobny proces.

Generowanie działa w osobnym procesie: renderowanie QGIS nie blokuje okna i da się je przerwać.
"""
import codecs
import json
import os
import re
import sys

from qgis.PyQt.QtCore import Qt, QProcess, QProcessEnvironment, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QFontDatabase, QTextCursor
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSplitter,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

import geo
import zadanie as zd
from warstwy import OPCJE

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKED, UNCHECKED = Qt.CheckState.Checked, Qt.CheckState.Unchecked
ROLE = Qt.ItemDataRole.UserRole


def fmt_point(p):
    return f"{p[0]:.6f}, {p[1]:.6f}"


class Okno(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Generator map turystycznych")
        self.proc = None
        self.decoder = None
        self.metas = {}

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
        hint = QLabel("Folder obszaru (wydruki, podglądy, dane) powstanie w folderze zapisu. Współrzędne najprościej "
                      "skopiować z Google Maps: prawy przycisk myszy na mapie, kliknięcie współrzędnych.")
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

        # --- warstwy
        self.warstwy = QTreeWidget()
        self.warstwy.setHeaderHidden(True)
        self.warstwy.setMinimumHeight(420)
        groups = {}
        for o in OPCJE:
            if o.group not in groups:
                g = QTreeWidgetItem(self.warstwy, [o.group])
                g.setFlags(g.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
                g.setExpanded(True)
                groups[o.group] = g
            it = QTreeWidgetItem(groups[o.group], [o.label])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setData(0, ROLE, o.key)
            it.setCheckState(0, CHECKED if o.default else UNCHECKED)
        self.warstwy.itemChanged.connect(self.odswiez)
        box_warstwy = QGroupBox("Warstwy")
        QVBoxLayout(box_warstwy).addWidget(self.warstwy)

        # --- opcje
        self.uzyj = QCheckBox("Użyj wcześniej pobranych danych, jeśli obejmują obszar i wybrane warstwy")
        self.uzyj.setChecked(True)
        self.k10 = QCheckBox("Drugi wariant wydruków z podkładem 1:10 000 (wygląd jak przy dużym przybliżeniu)")
        self.dpi = QComboBox()
        self.dpi.addItem("300 dpi", 300)
        self.dpi.addItem(f"600 dpi – ostrzejszy podkład, pliki ok. {zd.SIZE_600}× większe", 600)
        for w in (self.uzyj, self.k10):
            w.toggled.connect(self.odswiez)
        self.dpi.currentIndexChanged.connect(self.odswiez)
        self.legenda = QCheckBox("Legenda na mapie, w niej skala; przy zestawach osobna kartka z legendą")
        self.rog_legendy = QComboBox()
        for key, label in zd.ROGI_LEGENDY.items():
            self.rog_legendy.addItem(label, key)
        self.rog_legendy.setEnabled(False)
        self.legenda.toggled.connect(self.rog_legendy.setEnabled)
        self.legenda.toggled.connect(self.odswiez)
        box_opcje = QGroupBox("Opcje")
        f = QFormLayout(box_opcje)
        f.addRow(self.uzyj)
        f.addRow(self.k10)
        f.addRow("Rozdzielczość:", self.dpi)
        f.addRow(self.legenda)
        f.addRow("Położenie legendy na arkuszu:", self.rog_legendy)

        self.podsumowanie = QLabel()
        self.podsumowanie.setWordWrap(True)
        self.podsumowanie.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box_pods = QGroupBox("Podsumowanie")
        QVBoxLayout(box_pods).addWidget(self.podsumowanie)

        form = QWidget()
        v = QVBoxLayout(form)
        for w in (box_obszar, box_ark, box_zes, box_warstwy, box_opcje, box_pods):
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

        root = QVBoxLayout(self)
        root.addWidget(splitter)
        root.addLayout(buttons)
        self.form = form
        self.resize(1200, 820)
        self.wczytaj_liste_obszarow()
        self.odswiez()

    # --- formularz ------------------------------------------------------------------------------

    def slownik(self):
        keys = []
        for i in range(self.warstwy.topLevelItemCount()):
            g = self.warstwy.topLevelItem(i)
            keys += [g.child(j).data(0, ROLE) for j in range(g.childCount()) if g.child(j).checkState(0) == CHECKED]
        return {
            "folder": self.folder.text(), "nazwa": self.nazwa.currentText(),
            "rog1": self.rog1.text(), "rog2": self.rog2.text(),
            "arkusze": [p for p, cb in self.arkusze.items() if cb.isChecked()],
            "zestawy": [self.zestawy.item(i).data(ROLE) for i in range(self.zestawy.count())],
            "warstwy": keys, "podklad_10k": self.k10.isChecked(), "dpi": self.dpi.currentData(),
            "uzyj_pobranych": self.uzyj.isChecked(),
            "legenda": self.rog_legendy.currentData() if self.legenda.isChecked() else None,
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
        if d.get("warstwy") is not None:
            self.ustaw_warstwy(set(d["warstwy"]))
        for key, w in (("podklad_10k", self.k10), ("uzyj_pobranych", self.uzyj)):
            if key in d:
                w.setChecked(bool(d[key]))
        if d.get("dpi"):
            self.dpi.setCurrentIndex(max(0, self.dpi.findData(int(d["dpi"]))))
        if "legenda" in d:
            self.legenda.setChecked(bool(d["legenda"]))
            if d["legenda"]:
                self.rog_legendy.setCurrentIndex(max(0, self.rog_legendy.findData(d["legenda"])))
        self.odswiez()

    def ustaw_warstwy(self, keys):
        self.warstwy.blockSignals(True)
        for i in range(self.warstwy.topLevelItemCount()):
            g = self.warstwy.topLevelItem(i)
            for j in range(g.childCount()):
                g.child(j).setCheckState(0, CHECKED if g.child(j).data(0, ROLE) in keys else UNCHECKED)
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

        try:
            z = zd.zadanie_ze_slownika(d)
            self.podsumowanie.setText("\n".join(zd.opis(z, zd.przygotuj(z))))
        except ValueError as e:
            self.podsumowanie.setText(f"Do uzupełnienia: {e}.")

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
        if sys.platform.startswith("linux"):
            env.insert("QT_QPA_PLATFORM", "offscreen")
        self.proc.setProcessEnvironment(env)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self.czytaj)
        self.proc.finished.connect(self.koniec)
        self.proc.errorOccurred.connect(self.blad_procesu)
        self.proc.start(sys.executable, ["-u", os.path.join(HERE, "mapa.py"), "--zadanie", path])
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

    def blad_procesu(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.dopisz(f"\nNie udało się uruchomić {sys.executable}: {self.proc.errorString()}\n")
            self.zajety(False)

    def przerwij(self):
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()

    def closeEvent(self, event):
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            answer = QMessageBox.question(self, "Generowanie trwa", "Przerwać generowanie map i zamknąć program?")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.proc.kill()
            self.proc.waitForFinished(5000)
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Generator map turystycznych")
    w = Okno()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
