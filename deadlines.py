"""Repérer les échéances explicites et préparer un événement sans texte source."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import re
from uuid import uuid4

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QDialog, QFileDialog, QFormLayout, QLabel,
    QMessageBox, QPushButton, QSpinBox, QVBoxLayout,
)
from documents import normalized
from local_writer import Writer


PATTERN = re.compile(
    r"\b(?:echeance|date limite|a payer avant|a renouveler avant|expiration|valable jusqu'au)"
    r"\s*:?\s*(?:le\s+|du\s+)?(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b"
)


def detect(text):
    matches = []
    for line, content in enumerate(text.splitlines(), 1):
        for day, month, year in PATTERN.findall(normalized(content.replace("’", "'"))):
            try:
                due = date(int(year), int(month), int(day))
            except ValueError:
                continue
            if 1900 <= due.year < 9999:
                matches.append((due, line))
    return sorted(matches)


def event(due, lead, today):
    if not 0 <= lead <= 90 or due < today or due == date.max:
        raise ValueError("Vérifiez la date et le délai.")
    reminder = max(today, due - timedelta(days=lead))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//DocScan//FR", "BEGIN:VEVENT",
             f"UID:{uuid4()}@docscan.invalid", f"DTSTAMP:{stamp}",
             f"DTSTART;VALUE=DATE:{reminder:%Y%m%d}",
             f"DTEND;VALUE=DATE:{reminder+timedelta(days=1):%Y%m%d}",
             f"SUMMARY:Document à vérifier avant échéance du {due:%d/%m/%Y}",
             "CLASS:PRIVATE", "END:VEVENT", "END:VCALENDAR", ""]
    return "\r\n".join(lines).encode("utf-8")


class Reminder(QDialog):
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DocScan · Échéances")
        self.resize(740, 580)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(14)
        title = QLabel("Préparer un rappel dans mon agenda")
        title.setObjectName("title")
        root.addWidget(title)
        self.dates = detect(text)
        self.pick = QComboBox()
        for due, line in self.dates:
            self.pick.addItem(f"{due:%d/%m/%Y}   ·   ligne {line} du texte")
        if not self.dates:
            self.pick.addItem("Aucune échéance explicite détectée. Saisie manuelle.")
            self.pick.setEnabled(False)
        root.addWidget(self.pick)
        form = QFormLayout()
        self.due = QDateEdit()
        self.due.setDisplayFormat("dd/MM/yyyy")
        self.due.setCalendarPopup(True)
        self.due.setDate(QDate(self.dates[0][0]) if self.dates else QDate.currentDate())
        self.lead = QSpinBox()
        self.lead.setRange(0, 90)
        self.lead.setValue(7)
        self.lead.setSuffix(" jours")
        form.addRow("Échéance vérifiée sur l’original", self.due)
        form.addRow("Anticipation", self.lead)
        root.addLayout(form)
        self.summary = QLabel()
        self.summary.setObjectName("summary")
        root.addWidget(self.summary)
        note = QLabel("Le fichier agenda contient les dates et un titre générique. "
                      "Aucun nom, montant ou extrait du document. Importez-le dans votre agenda pour l’utiliser.")
        note.setWordWrap(True)
        root.addWidget(note)
        self.checked = QCheckBox("J’ai vérifié la date sur l’original.")
        root.addWidget(self.checked)
        self.save = QPushButton("Créer le fichier agenda (.ics)")
        self.save.setObjectName("primary")
        root.addWidget(self.save)
        self.writer = Writer()
        root.addWidget(self.writer)
        self.checked.toggled.connect(self.save.setEnabled)
        self.pick.currentIndexChanged.connect(self.choose)
        self.due.dateChanged.connect(self.refresh)
        self.lead.valueChanged.connect(self.refresh)
        self.save.clicked.connect(self.export)
        self.refresh()

    def choose(self, index):
        self.due.setDate(QDate(self.dates[index][0]))
        self.refresh()

    def refresh(self):
        day = self.due.date().toPython()
        today = date.today()
        self.checked.setChecked(False)
        self.checked.setEnabled(day >= today)
        self.save.setEnabled(False)
        if day < today:
            self.summary.setText("Date dépassée   ·   Vérifiez la situation avant de poursuivre.")
            self.writer.prepare("Demander si un dossier dont la date limite est passée peut encore être traité.",
                                "Bonjour, pourriez-vous confirmer si mon dossier peut encore être traité ?")
        else:
            reminder = max(today, day - timedelta(days=self.lead.value()))
            self.summary.setText(f"Événement le {reminder:%d/%m/%Y}   ·   Échéance le {day:%d/%m/%Y}")
            self.writer.prepare("Demander confirmation du délai et des justificatifs nécessaires.",
                                "Bonjour, pourriez-vous confirmer la date limite et les justificatifs à fournir ?")

    def export(self):
        if not self.checked.isChecked():
            return
        path, _ = QFileDialog.getSaveFileName(self, "Nouveau rappel", "rappel.ics",
                                               "Agenda (*.ics)", options=QFileDialog.DontConfirmOverwrite)
        if path:
            try:
                payload = event(self.due.date().toPython(), self.lead.value(), date.today())
                target = Path(path if path.lower().endswith(".ics") else path + ".ics")
                with target.open("xb") as file:
                    file.write(payload)
            except FileExistsError:
                QMessageBox.warning(self, "Fichier existant", "Choisissez un nouveau nom.")
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Export impossible", str(error))
            else:
                self.accept()
