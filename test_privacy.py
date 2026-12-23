from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from PySide6.QtWidgets import QApplication
from privacy import Preview, redact, write_copy


class PrivacyTests(unittest.TestCase):
    def test_patterns(self):
        text = ("Contact a.b+test@example.org 06 00 00 00 00 +33 6.00.00.00.00\n"
                "FR76 0000 0000 0000 0000 0000 000\nTotal 24,50 €")
        result, counts = redact(text)
        self.assertEqual(counts, {"COURRIEL": 1, "IBAN": 1, "TÉLÉPHONE": 2})
        self.assertNotIn("000", result)
        self.assertIn("24,50 €", result)
        self.assertEqual(redact(result)[0], result)

    def test_original_protected(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "original.txt"
            target.write_text("original")
            with self.assertRaises(FileExistsError):
                write_copy(target, "remplacement")
            self.assertEqual(target.read_text(), "original")
            write_copy(target.parent / "nouveau", "copie")
            self.assertEqual(target.with_name("nouveau.txt").read_text(), "copie")

    def test_review_required_after_edit(self):
        app = QApplication.instance() or QApplication([])
        dialog = Preview("Mme Exemple")
        dialog.checked.setChecked(True)
        self.assertTrue(dialog.export.isEnabled())
        dialog.editor.selectAll()
        dialog.mask()
        self.assertEqual(dialog.editor.toPlainText(), "[MASQUÉ]")
        self.assertFalse(dialog.export.isEnabled())
        dialog.close()
