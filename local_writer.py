"""Brouillon facultatif via Ollama local. Seules des consignes prédéfinies sortent de la fenêtre."""
import json
import re

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkRequest
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

URL = "http://127.0.0.1:11434/api/generate"
MODEL = "qwen2.5:1.5b"
LIMIT = 32768


def request_body(topic):
    return json.dumps({
        "model": MODEL, "stream": False, "keep_alive": "2m",
        "options": {"temperature": 0.25, "num_predict": 120},
        "system": ("Rédige en français une courte demande polie à la première personne, "
                   "sans chiffres, montant, date, identité, signature, lien ou promesse. "
                   "Deux phrases maximum, texte brut uniquement. Ne donne aucun conseil."),
        "prompt": topic,
    }, ensure_ascii=False).encode()


def validate(payload):
    if len(payload) > LIMIT:
        return None
    try:
        data = json.loads(payload)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("done") is not True or data.get("done_reason") == "length":
        return None
    text = data.get("response")
    if not isinstance(text, str):
        return None
    text = " ".join(text.split())
    if not 25 <= len(text) <= 460 or text[-1] not in ".?!":
        return None
    if re.search(r"[\d<>@€$\[\]{}:/\\]|www\.|mot de passe|code secret|iban|https?", text, re.I):
        return None
    return text


class Writer(QWidget):
    def __init__(self):
        super().__init__()
        self.network = QNetworkAccessManager(self)
        self.network.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
        self.pending = None
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.cancel)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        line = QHBoxLayout()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.generate = QPushButton("Reformuler avec Ollama")
        self.generate.clicked.connect(self.start)
        line.addWidget(self.status, 1)
        line.addWidget(self.generate)
        root.addLayout(line)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumHeight(100)
        root.addWidget(self.output)

    def prepare(self, topic, fallback):
        self.cancel()
        self.topic = topic
        self.output.setPlainText(fallback)
        self.status.setText("Modèle de message à relire • Aucun envoi automatique")
        self.generate.setToolTip("Seule cette consigne est transmise à Ollama local avec " + MODEL + " — " + topic)

    def start(self):
        if self.pending is not None:
            return
        req = QNetworkRequest(QUrl(URL))
        req.setHeader(QNetworkRequest.ContentTypeHeader, "application/json")
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        reply = self.network.post(req, request_body(self.topic))
        self.pending = reply
        self.generate.setEnabled(False)
        self.status.setText("Rédaction sur cet ordinateur…")
        reply.finished.connect(lambda: self.finish(reply))
        reply.readyRead.connect(lambda: self.cancel() if reply.bytesAvailable() > LIMIT else None)
        self.timeout.start(45000)

    def cancel(self):
        if self.pending is not None:
            self.pending.abort()

    def finish(self, reply):
        if self.pending is not reply:
            return
        self.timeout.stop()
        self.pending = None
        self.generate.setEnabled(True)
        text = None
        if not reply.error().value and reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) == 200:
            text = validate(bytes(reply.read(LIMIT + 1)))
        reply.deleteLater()
        if text:
            self.output.setPlainText(text)
            self.status.setText("Brouillon IA local • Vérifiez le sens avant utilisation")
        else:
            self.status.setText("Ollama indisponible ou texte rejeté • Brouillon conservé")
