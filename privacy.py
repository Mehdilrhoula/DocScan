"""Préparer une copie texte sans modifier la bibliothèque."""
import re
from collections import Counter
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QLabel, QMessageBox, QPlainTextEdit,
    QPushButton, QVBoxLayout,
)


PATTERNS = {
    "IBAN": r"\bFR\d{2}(?:[ \u00a0\u202f-]?[A-Z0-9]){23}\b",
    "COURRIEL": r"(?<![\w.+%-])[\w.+%-]{1,128}@[\w.-]{1,190}\.[a-z]{2,63}\b",
    "TÉLÉPHONE": r"(?<!\w)(?:0|\+33[ .-]?(?:\(0\))?)[1-9](?:[ .\u00a0\u202f-]?\d{2}){4}\b",
}


def redact(text):
    counts = Counter()
    for name, pattern in PATTERNS.items():
        text, number = re.subn(pattern, f"[{name}]", text, flags=re.IGNORECASE)
        if number:
            counts[name] = number
    return text, counts


def write_copy(path, text):
    if not text.strip():
        raise ValueError("Aucun texte à enregistrer.")
    target = Path(path)
    if target.suffix.lower() != ".txt":
        target = Path(str(target) + ".txt")
    with target.open("x", encoding="utf8") as file:
        file.write(text)


class Preview(QDialog):
    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DocScan · Copie à partager")
        self.resize(760, 550)
        layout = QVBoxLayout(self)
        heading = QLabel("Relire la copie avant export")
        heading.setObjectName("title")
        layout.addWidget(heading)
        text, counts = redact(source)
        summary = "     /     ".join(f"{key}   {n}" for key, n in counts.items())
        info = QLabel(summary or "Aucun motif reconnu")
        info.setObjectName("summary")
        layout.addWidget(info)
        note = QLabel("Détection partielle des courriels, téléphones français et IBAN français. "
                      "Vérifiez aussi les noms, adresses, références et erreurs de lecture.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.editor = QPlainTextEdit(text)
        layout.addWidget(self.editor)
        mask = QPushButton("Masquer la sélection")
        mask.clicked.connect(self.mask)
        layout.addWidget(mask)
        self.checked = QCheckBox("J’ai vérifié le contenu de cette copie texte.")
        layout.addWidget(self.checked)
        self.export = QPushButton("Créer une nouvelle copie TXT")
        self.export.setObjectName("primary")
        self.export.setEnabled(False)
        self.checked.toggled.connect(self.export.setEnabled)
        self.editor.textChanged.connect(lambda: self.checked.setChecked(False))
        self.export.clicked.connect(self.save)
        layout.addWidget(self.export)

    def mask(self):
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            cursor.insertText("[MASQUÉ]")

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, "Nouvelle copie", "copie.txt", "Texte (*.txt)", options=QFileDialog.DontConfirmOverwrite)
        if path:
            try:
                write_copy(path, self.editor.toPlainText())
            except FileExistsError:
                QMessageBox.warning(self, "Fichier existant", "Choisissez un nouveau nom.")
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Export impossible", str(error))
            else:
                self.accept()
