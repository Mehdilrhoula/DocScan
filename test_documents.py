import tempfile
from pathlib import Path
import unittest
from documents import Library, Result, classify, extract


class Tests(unittest.TestCase):
    def setUp(self):
        self.lib = Library()
        self.addCleanup(self.lib.db.close)

    def test_duplicates(self):
        self.lib.store(Result("a", "123", "net à payer"))
        self.lib.store(Result("b", "123", "net à payer"))
        self.assertEqual(self.lib.rows()[0]["status"], "Doublon")
        with self.assertRaises(ValueError):
            self.lib.approve(2, "Autre", "test")

    def test_learning(self):
        text = "Garantie multirisque habitation"
        self.assertEqual(classify(text), "Autre")
        self.lib.store(Result("a", "1", text))
        self.lib.approve(1, "Assurance", text)
        self.lib.store(Result("b", "2", text+" nouvelle"))
        self.assertEqual(self.lib.rows()[0]["category"], "Assurance")

    def test_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"test.txt"
            path.touch()
            key = self.lib.store(extract(path))
            self.assertEqual(self.lib.rows()[0]["status"], "Échec")
            path.write_text("Facture TTC", encoding="utf8")
            self.lib.store(extract(path), key)
            self.assertEqual(len(self.lib.rows()), 1)
            self.assertEqual(self.lib.rows()[0]["category"], "Facture")

    def test_protect_success(self):
        key = self.lib.store(Result("ok", "1", "Texte"))
        with self.assertRaises(ValueError):
            self.lib.store(Result("bad", error="Erreur"), key)

    def test_clear_preserves_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"original.txt"
            path.write_text("Contrat de travail", encoding="utf8")
            self.lib.store(extract(path))
            self.lib.clear()
            self.assertEqual(self.lib.rows(), [])
            self.assertTrue(path.exists())
