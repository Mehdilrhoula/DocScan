import os
from pathlib import Path
import tempfile
import unittest
import shutil

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QFont, QImage, QPainter, QPdfWriter
from PySide6.QtTest import QTest
from app import QApplication, Library, Window, sample
from documents import extract


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_filter(self):
        book = sample()
        self.addCleanup(book.db.close)
        window = Window(book)
        window.search.setText("echeance")
        self.assertEqual(window.list.count(), 1)
        window.category.setCurrentText("Autre")
        window.approve()
        self.assertEqual(book.rows()[0]["category"], "Autre")
        window.close()

    def test_batch(self):
        path = self.folder/"test.txt"
        path.write_text("Facture TTC", encoding="utf8")
        db = self.folder/"db.sqlite"
        book = Library(db)
        window = Window(book)
        window.start([(str(path), None), (str(path), None), (str(self.folder/"absent.txt"), None)])
        for _ in range(100):
            QTest.qWait(20)
            if window.isEnabled():
                break
        self.assertEqual(window.list.count(), 3)
        window.close()
        book.db.close()
        reopened = Library(db)
        self.assertEqual([r["status"] for r in reopened.rows()], ["Échec", "Doublon", "À vérifier"])
        reopened.db.close()

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract requis")
    def test_real_ocr(self):
        image = QImage(1300, 330, QImage.Format_RGB32)
        image.fill(0xffffffff)
        painter = QPainter(image)
        painter.setFont(QFont("DejaVu Sans", 40))
        painter.drawText(50, 130, "Facture de novembre")
        painter.drawText(50, 230, "Total TTC 120 euros")
        painter.end()
        png = self.folder/"scan.png"
        image.save(str(png))
        self.assertIn("Facture", extract(png).text)
        if not all(shutil.which(tool) for tool in ("pdfinfo", "pdftotext", "pdftoppm")):
            self.skipTest("Poppler requis")
        path = self.folder/"scan.pdf"
        writer = QPdfWriter(str(path))
        writer.setResolution(200)
        painter = QPainter(writer)
        painter.drawImage(100, 100, image)
        painter.end()
        del writer
        result = extract(path)
        self.assertIn("120", result.text, result.error)

    def test_deadline_detection(self):
        from datetime import date
        from deadlines import detect
        text = ("Émis le 01/01/2028\nÉchéance le 29/02/2028\nExpiration 31/02/2028\n"
                "Valable jusqu’au 1-2-2028\nDate limite : 21.12.2028")
        self.assertEqual(detect(text), [(date(2028, 2, 1), 4), (date(2028, 2, 29), 2),
                                       (date(2028, 12, 21), 5)])

    def test_private_export(self):
        from datetime import date, timedelta
        from unittest.mock import patch
        from deadlines import Reminder, QFileDialog
        due = date.today() + timedelta(days=3)
        dialog = Reminder(f"Secret 400 €\nÉchéance le {due:%d/%m/%Y}")
        self.assertFalse(dialog.save.isEnabled())
        dialog.checked.setChecked(True)
        dialog.lead.setValue(5)
        self.assertFalse(dialog.checked.isChecked())
        dialog.checked.setChecked(True)
        target = self.folder / "alerte.ics"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            dialog.save.click()
        payload = target.read_bytes()
        self.assertIn(f"DTSTART;VALUE=DATE:{date.today():%Y%m%d}".encode(), payload)
        self.assertNotIn(b"Secret", payload)
        self.assertIn(b"CLASS:PRIVATE\r\n", payload)
        dialog.close()

    def test_expired(self):
        from deadlines import Reminder
        dialog = Reminder("Date limite 01/01/2000")
        self.assertFalse(dialog.checked.isEnabled())
        self.assertIn("dépassée", dialog.summary.text())
        dialog.close()
