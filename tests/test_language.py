"""ES: Cambio de idioma sin perder diseños ni alterar otras ventanas.
EN: Switch languages without losing cursor designs or affecting other windows.
"""

from unittest.mock import Mock, patch

from mira_cursor.dialog import SettingsDialog
from mira_cursor.i18n import LANGUAGE_KEY, Language
from mira_cursor.presets import GROUP, Library
from mira_cursor.qt import QDialog, QEvent, QLocale, QMessageBox, sip
from mira_cursor.settings import STYLES, Settings
from mira_cursor.transfer import BACKUP, pack
from tests import PanelTestCase, app
from tests.test_presets import Store


def visible_caption(text):
    """ES: Ignora las teclas de acceso que agrega Krita y conserva los «&&» como «&».
    EN: Ignore access keys added by Krita and preserve escaped "&&" as a literal "&".
    """
    return "&".join(part.replace("&", "") for part in text.split("&&"))


class LanguageTests(PanelTestCase):
    def test_visible_caption(self):
        """ES: Comprueba los accesos al inicio y en el medio de un texto de Qt.
        EN: Check Qt mnemonics at the start and in the middle of a caption.
        """
        self.assertEqual(visible_caption("&File"), "File")
        self.assertEqual(visible_caption("Sa&ve"), "Save")
        self.assertEqual(visible_caption("Guardar && &cerrar"), "Guardar & cerrar")
        self.assertNotEqual(visible_caption("&Archivo"), "File")

    def panel(self, language="es", storage=None):
        """ES: Crea una mira vinculada a un pincel con nombres que deben quedar intactos.
        EN: Create an assigned cursor with names that should stay untouched.
        """
        library = Library()
        number = library.create("Lápiz · Sketch", Settings(style="star", count=7))
        brush = ("Tinta fina", "ink.kpp")
        library.assign(brush, number)
        dialog = SettingsDialog(None, Settings(), None, library, brush, number, storage, language)
        self.addCleanup(sip.delete, dialog)
        return dialog

    def select(self, dialog, code):
        """ES: Cambia el idioma desde el mismo control que usa la persona que dibuja.
        EN: Change languages through the same control used by the artist.
        """
        picker = dialog.language_picker
        picker.setCurrentIndex(picker.findData(code))
        app.processEvents()
        self.assertEqual(dialog.label.mode, code)

    def test_auto_and_invalid_preference(self):
        """ES: El modo automático respeta Qt, incluso al recuperar una preferencia inválida.
        EN: Automatic mode respects Qt even when recovering from an invalid preference.
        """
        for locale, result in (("es_AR", "Guardar"), ("en_US", "Save"), ("fr_FR", "Save")):
            with self.subTest(locale=locale), patch("mira_cursor.i18n.QLocale") as source:
                source.return_value = QLocale(locale)
                source.Language = QLocale.Language
                language = Language("invalid")
                self.assertEqual(language.mode, "auto")
                self.assertEqual(language("Guardar", "Save"), result)

    def test_saved_separately_from_backup(self):
        """ES: Guarda sólo el idioma local y conserva la copia de las miras byte por byte.
        EN: Save only the local language and keep the cursor backup byte-for-byte identical.
        """
        host = Store()
        storage = Mock(blocked=False, recovered=False)
        dialog = self.panel(storage=storage)
        before = pack(BACKUP, *dialog.presets.snapshot())
        self.select(dialog, "en")
        self.assertTrue(dialog.dirty())
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertTrue(dialog.language_only)
        storage.save.assert_not_called()
        dialog.label.save(host)
        self.assertEqual(host.data, {(GROUP, LANGUAGE_KEY): "en"})
        self.assertEqual(Language.load(host).mode, "en")
        self.assertEqual(pack(BACKUP, *dialog.presets.snapshot()), before)

    def test_live_translation_preserves_draft(self):
        """ES: Mantiene los cambios, el nombre, el acceso y el pincel al traducir el panel.
        EN: Keep edits, name, slot and brush when translating the dialog.
        """
        dialog = self.panel()
        dialog.resize(950, 700)
        dialog.show()
        dialog.code.setText("#112233")
        dialog.numbers["size"][0].setValue(63)
        original = dialog.presets.snapshot()
        self.select(dialog, "en")
        self.assertEqual(visible_caption(dialog.save_button.text()), "Save")
        self.assertEqual(visible_caption(dialog.group.button(STYLES.index("star")).text()), "Star")
        self.assertEqual(dialog.design_picker.currentText(), "Star")
        self.assertEqual(dialog.rows["count"][1].text(), "Points")
        self.assertEqual(dialog.numbers["size"][1].accessibleName(), "Size")
        self.assertEqual(dialog.numbers["border"][0].accessibleName(), "Outline")
        self.assertEqual(dialog.preview.accessibleName(), "Preview")
        self.assertEqual(dialog.presets.slot_picker.currentText(), "Slot 1")
        self.assertEqual(dialog.presets.brush_label.text(), "Current brush")
        self.assertIn("Lápiz · Sketch", dialog.presets.link_picker.currentText())
        self.assertIn("Always use", dialog.presets.link_picker.currentText())
        self.assertEqual(visible_caption(dialog.files.import_action.text()), "Import file…")
        backup = dialog.files.menu().actions()[-1]
        self.assertEqual(visible_caption(backup.text()), "Create backup…")
        self.assertEqual(visible_caption(dialog.presets.more.menu().actions()[0].text()), "Rename…")
        self.select(dialog, "es")
        self.assertEqual(dialog.presets.snapshot(), original)
        self.assertEqual(visible_caption(dialog.save_button.text()), "Guardar")
        self.assertEqual(dialog.rows["count"][1].text(), "Puntas")
        self.assertEqual(dialog.presets.slot_picker.currentText(), "Acceso 1")
        self.assertEqual(visible_caption(dialog.files.import_action.text()), "Importar archivo…")
        self.assertTrue(dialog.dirty())

    def test_cancel_and_isolation(self):
        """ES: Cancelar descarta el idioma elegido y respeta el idioma de otra ventana.
        EN: Cancel discards the language choice and respects the other window's language.
        """
        dialog, other = self.panel(), self.panel()
        dialog.show()
        self.select(dialog, "en")
        self.assertEqual(visible_caption(other.save_button.text()), "Guardar")
        self.assertFalse(other.dirty())
        self.select(dialog, "es")
        self.assertFalse(dialog.dirty())
        self.select(dialog, "en")
        with patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard
        ) as ask:
            dialog.reject()
        self.assertIn("Discard unsaved changes", ask.call_args.args[2])
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)

    def test_invalid_color_and_failed_save(self):
        """ES: Traduce errores existentes y evita guardar una edición inválida o incompleta.
        EN: Translate existing errors and prevent saving an invalid or incomplete edit.
        """
        storage = Mock(blocked=False, recovered=False)
        dialog = self.panel(storage=storage)
        dialog.code.setText("#XX")
        self.select(dialog, "en")
        self.assertEqual(dialog.code.text(), "#XX")
        self.assertIn("Use #FF4080", dialog.error.text())
        self.assertFalse(dialog.save_button.isEnabled())
        dialog.accept()
        storage.save.assert_not_called()
        dialog.code.setText("#FF4080")
        storage.save.side_effect = OSError("busy")
        with patch.object(QMessageBox, "warning") as warning:
            dialog.accept()
        self.assertIn("Another window", warning.call_args.args[2])
        self.assertNotEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertFalse(dialog.language_only)
        self.assertEqual(dialog.label.mode, "en")
        self.assertTrue(dialog.dirty())

    def test_compact_and_wheel(self):
        """ES: Comprueba los textos abreviados y evita cambiar el idioma al desplazar el panel.
        EN: Check compact labels and prevent language switches while scrolling.
        """
        d = self.panel()
        d.resize(360, 500)
        d.show()
        for mode, file_text, title in (("en", "File", "Copy…"), ("es", "Archivo", "Duplicar…")):
            self.select(d, mode)
            self.assertEqual(visible_caption(d.files.text()), file_text)
            self.assertEqual(visible_caption(d.presets.create_button.text()), title)
            self.assertEqual(d.scroll.horizontalScrollBar().maximum(), 0)
            self.assertTrue(d.language_picker.isVisible())
            d.code.setFocus()
            self.assertTrue(d.eventFilter(d.language_picker, QEvent(QEvent.Type.Wheel)))

    def test_all_design_names(self):
        """ES: Comprueba que los doce diseños coincidan en el selector y la grilla.
        EN: Check that all twelve designs match in the dropdown and grid.
        """
        d = self.panel()
        previous = [visible_caption(d.group.button(i).text()) for i in range(len(STYLES))]
        self.select(d, "en")
        for i, original in enumerate(previous):
            current = visible_caption(d.group.button(i).text())
            self.assertNotEqual(current, original)
            self.assertEqual(current, d.design_picker.itemText(i))
