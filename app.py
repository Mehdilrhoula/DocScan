"""DocScan, bibliothèque locale de textes extraits."""
from pathlib import Path
from datetime import date, timedelta
from deadlines import Reminder, detect
import sqlite3
import sys
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
    QVBoxLayout, QWidget,
)
from privacy import Preview, write_copy
from documents import Library, Result, SAMPLES, extract, normalized


class Worker(QThread):
    ready = Signal(object, object)

    def __init__(self, jobs):
        super().__init__()
        self.jobs = jobs

    def run(self):
        for path, key in self.jobs:
            self.ready.emit(extract(path), key)


def label(text, style=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(style)
    widget.setWordWrap(True)
    return widget


def button(text, action, style=""):
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.clicked.connect(action)
    return widget


def sample():
    lib = Library()
    lib.store(Result("contrat.txt", "a", "Contrat de travail salarié"))
    lib.approve(1, "Travail", "Contrat de travail salarié")
    lib.store(Result("justificatif.png", error="Image illisible. Remplacez le fichier et relancez."))
    lib.store(Result("copie.txt", "a", "Contrat de travail salarié"))
    lib.store(Result("loyer.pdf", "b", "Quittance de loyer\nLocataire fictif"))
    lib.store(Result("abonnement.png", "c", "OPALE · SERVICES\n\nFacture n° F-032 · Exemple fictif\n"
                     "Période du 1 au 30 novembre 2026\n\nInternet fibre     29,90 €\n"
                     "Location box       5,00 €\n\nTotal TTC        34,90 €\n"
                     f"Échéance le {date.today()+timedelta(days=15):%d/%m/%Y}"))
    return lib


class Window(QWidget):
    def __init__(self, library, preview=False):
        super().__init__()
        self.library = library
        self.worker = None
        self.current = None
        self.setWindowTitle("DocScan")
        self.resize(1060, 690)
        self.setStyleSheet(Path(__file__).with_name("style.qss").read_text(encoding="utf8"))
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(14)
        top = QHBoxLayout()
        top.addWidget(label("DocScan", "brand"))
        top.addWidget(label("Exemples fictifs" if preview else "Bibliothèque locale", "tag"))
        top.addStretch()
        top.addWidget(button("Vider l’index", self.clear_index))
        self.load = button("+ Importer un lot", self.pick, "primary")
        top.addWidget(self.load)
        root.addLayout(top)
        self.summary = label("", "summary")
        root.addWidget(self.summary)
        body = QHBoxLayout()
        body.setSpacing(22)
        root.addLayout(body)
        left, right = QVBoxLayout(), QVBoxLayout()
        body.addLayout(left, 4)
        body.addLayout(right, 6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher dans les textes et fichiers")
        self.filter = QComboBox()
        self.filter.addItems(["Tous les états", "À vérifier", "Échec", "Doublon", "Validé"])
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self.select)
        left.addWidget(self.search)
        left.addWidget(self.filter)
        left.addWidget(self.list)
        self.heading = label("", "title")
        self.detail = label("", "detail")
        self.category = QComboBox()
        self.category.addItems([*SAMPLES, "Autre"])
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Le texte extrait apparaîtra ici.")
        self.text.setAccessibleName("Texte à vérifier")
        self.retry = button("Relancer cette lecture", self.repeat)
        self.confirm = button("Valider le texte et la catégorie", self.approve, "primary")
        self.export = button("Exporter le texte", self.save)
        self.reminder = button("Échéances", self.prepare_reminder, "action")
        self.private = button("Masquer les données sensibles", self.prepare_copy)
        for widget in [self.heading, self.detail, self.category, self.text,
                       self.retry, self.confirm]:
            right.addWidget(widget)
        actions = QHBoxLayout()
        for widget in (self.export, self.private, self.reminder):
            actions.addWidget(widget)
        right.addLayout(actions)
        self.text.textChanged.connect(self.count_dates)
        self.notice = label("PDF, JPG, PNG ou TXT   ·   Analyse sur cet ordinateur   ·   Originaux inchangés")
        root.addWidget(self.notice)
        self.search.textChanged.connect(self.refresh)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.list.clear()
        rows = self.library.rows()
        self.summary.setText("      /      ".join(
            f"{sum(row['status']==s for row in rows)}   {s}"
            for s in ["À vérifier", "Validé", "Doublon", "Échec"]))
        query = normalized(self.search.text())
        for doc in rows:
            if self.filter.currentIndex() and doc["status"] != self.filter.currentText():
                continue
            name = Path(doc["path"]).name
            if query not in normalized(name+" "+doc["text"]+" "+doc["category"]):
                continue
            item = QListWidgetItem(f"{doc['id']:02}    {name}\n        {doc['status']}    {doc['category']}")
            item.setData(Qt.UserRole, doc["id"])
            self.list.addItem(item)
        self.list.setCurrentRow(0)
        self.select()

    def select(self):
        item = self.list.currentItem()
        doc = self.library.db.execute("SELECT * FROM docs WHERE id=?",
                                      (item.data(Qt.UserRole),)).fetchone() if item else None
        self.current = doc
        self.heading.setText(Path(doc["path"]).name if doc else "Aucun document")
        self.detail.setText(doc["detail"] or "Classement validé" if doc else "Importez ou modifiez vos filtres.")
        self.text.setPlainText(doc["text"] if doc else "")
        self.category.setCurrentText(doc["category"] if doc and doc["category"] else "Autre")
        for control in [self.text, self.category, self.confirm, self.export, self.private, self.reminder]:
            control.setEnabled(bool(doc and doc["digest"]))
        self.retry.setVisible(bool(doc and doc["status"] == "Échec"))

    def clear_index(self):
        if QMessageBox.question(self, "Effacer tous les textes et classements ?",
                                "Cette action est irréversible. Les fichiers d’origine restent intacts.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            try:
                self.library.clear()
                self.refresh()
                self.notice.setText("Index vidé. Les originaux restent sur votre ordinateur.")
            except sqlite3.Error as error:
                QMessageBox.warning(self, "Effacement impossible", str(error))

    def pick(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Documents de confiance", "",
                                                 "Documents (*.pdf *.png *.jpg *.jpeg *.txt)")
        if files:
            self.start([(path, None) for path in files])

    def repeat(self):
        self.start([(self.current["path"], self.current["id"])])

    def start(self, jobs):
        self.remaining = len(jobs)
        self.notice.setText(f"Lecture en cours · {self.remaining} fichier(s)")
        self.setEnabled(False)
        self.worker = Worker(jobs)
        self.worker.ready.connect(self.store)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def store(self, result, key):
        try:
            self.library.store(result, key)
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.warning(self, "Écriture impossible", str(error))
        self.remaining -= 1
        self.notice.setText(f"{self.remaining} fichier(s) restant(s)")

    def finished(self):
        self.setEnabled(True)
        self.search.clear()
        self.filter.setCurrentIndex(0)
        self.refresh()
        self.notice.setText("Lecture terminée. Vérifiez les résultats avant validation.")

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.notice.setText("Attendez la fin du lot pour fermer la bibliothèque.")
            event.ignore()
        else:
            event.accept()

    def approve(self):
        try:
            self.library.approve(self.current["id"], self.category.currentText(), self.text.toPlainText())
            self.refresh()
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, "Validation", str(error))

    def count_dates(self):
        count = len(detect(self.text.toPlainText()))
        self.reminder.setText(f"Échéances ({count})" if count else "Rappel manuel")

    def prepare_reminder(self):
        Reminder(self.text.toPlainText(), self).exec()

    def prepare_copy(self):
        Preview(self.text.toPlainText(), self).exec()

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", "extrait.txt", "Texte (*.txt)", options=QFileDialog.DontConfirmOverwrite)
        if path:
            try:
                write_copy(path, self.text.toPlainText())
            except FileExistsError:
                QMessageBox.warning(self, "Fichier existant", "Choisissez un nouveau nom.")
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Export", str(error))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    preview = "--demo" in sys.argv
    library = sample() if preview else Library(Path.home() / "DocScan.sqlite")
    window = Window(library, preview)
    window.show()
    app.exec()
    library.db.close()
