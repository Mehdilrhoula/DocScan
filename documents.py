"""Extraction locale, classement assisté et journal d’import."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import subprocess
import unicodedata

MODELS = Path(__file__).resolve().parent / "models"
SAMPLES = {
    "Facture": "facture net à payer montant ttc échéance tva",
    "Logement": "quittance loyer locataire bail appartement charges",
    "Travail": "contrat travail salarié bulletin salaire paie employeur",
    "Assurance": "attestation assurance sinistre assuré cotisation garanties",
    "Fiscalité": "impôts avis imposition revenus fiscal taxe foncière",
}


def run(args, data):
    try:
        return subprocess.run(args, input=data, capture_output=True, timeout=20,
                              check=True).stdout
    except FileNotFoundError as error:
        raise ValueError(f"Outil manquant : {args[0]}") from error
    except subprocess.SubprocessError as error:
        raise ValueError(f"Lecture impossible avec {args[0]}. Vérifiez la source.") from error


def recognize(data):
    return run(["tesseract", "stdin", "stdout", "--tessdata-dir", str(MODELS),
                "-l", "fra", "--psm", "6"], data).decode("utf8").strip()


def pdf(data):
    info = run(["pdfinfo", "-"], data)
    match = re.search(rb"Pages:\s+(\d+)", info)
    if not match or not 1 <= int(match[1]) <= 12:
        raise ValueError("PDF limité à 12 pages lisibles.")
    pages = []
    for page in range(1, int(match[1])+1):
        bounds = ["-f", str(page), "-l", str(page)]
        text = run(["pdftotext", *bounds, "-enc", "UTF-8", "-", "-"], data).decode().strip()
        if len(text) < 30:
            image = run(["pdftoppm", *bounds, "-singlefile", "-scale-to", "2200", "-png", "-"], data)
            text = recognize(image) or text
        if not text:
            raise ValueError(f"Page {page} sans texte exploitable.")
        pages.append(text)
    return "\n\n".join(pages)


def normalized(text):
    return unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()


def classify(text, examples=()):
    """Plus proche voisin par cosinus sur vocabulaire binaire."""
    def tokens(value):
        return set(re.findall("[a-z]{3,}", normalized(value)))
    query = tokens(text)
    scores = {}
    for category, source in [*SAMPLES.items(), *examples]:
        terms = tokens(source)
        overlap = len(query & terms)
        if overlap >= 2:
            scores[category] = max(scores.get(category, 0), overlap/(len(query)*len(terms))**.5)
    ranked = sorted(scores, key=scores.get, reverse=True)
    if not ranked or (len(ranked) > 1 and scores[ranked[1]] >= .9*scores[ranked[0]]):
        return "Autre"
    return ranked[0]


@dataclass
class Result:
    path: str
    digest: str = ""
    text: str = ""
    error: str = ""


def extract(filename):
    path = Path(filename)
    try:
        with path.open("rb") as stream:
            data = stream.read(10_000_001)
        if len(data) > 10_000_000:
            raise ValueError("Fichier supérieur à 10 Mo.")
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            text = pdf(data)
        elif suffix in {".jpg", ".jpeg", ".png"}:
            text = recognize(data)
        elif suffix == ".txt":
            text = data.decode("utf-8-sig").strip()
        else:
            raise ValueError("Format non pris en charge.")
        if not text or len(text) > 150000 or "\x00" in text:
            raise ValueError("Texte vide, invalide ou trop long.")
        return Result(str(path), sha256(data).hexdigest(), text)
    except (OSError, ValueError) as error:
        return Result(str(path), error=str(error))


class Library:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS docs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT, digest TEXT UNIQUE,
            text TEXT, category TEXT, status TEXT, detail TEXT)""")

    def clear(self):
        with self.db:
            self.db.execute("PRAGMA secure_delete=ON")
            self.db.execute("DELETE FROM docs")

    def rows(self):
        return self.db.execute("SELECT * FROM docs ORDER BY id DESC").fetchall()

    def store(self, result, retry=None):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if retry is not None:
                deleted = self.db.execute("DELETE FROM docs WHERE id=? AND status='Échec'", (retry,))
                if not deleted.rowcount:
                    raise ValueError("Seuls les échecs peuvent être relancés.")
            digest, body = result.digest or None, result.text
            found = self.db.execute("SELECT id FROM docs WHERE digest=?", (digest,)).fetchone()
            status, detail, category = "Échec", result.error, ""
            if found:
                status, detail = "Doublon", f"Identique au document n° {found[0]}"
                digest, body = None, ""
            elif not result.error:
                training = self.db.execute("""SELECT category,substr(text,1,4000) FROM docs
                    WHERE status='Validé' ORDER BY id DESC LIMIT 100""")
                category = classify(body, training)
                status, detail = "À vérifier", "Suggestion locale à vérifier sur l’original."
            return self.db.execute("INSERT INTO docs VALUES(NULL,?,?,?,?,?,?)",
                                   (result.path, digest, body, category, status, detail)).lastrowid

    def approve(self, key, category, text):
        if category not in [*SAMPLES, "Autre"] or not text.strip() or len(text)>150000:
            raise ValueError("Vérifiez la catégorie et le texte.")
        with self.db:
            if not self.db.execute("""UPDATE docs SET category=?,text=?,status='Validé',detail=''
                WHERE id=? AND digest IS NOT NULL""", (category, text.strip(), key)).rowcount:
                raise ValueError("Document indisponible.")
