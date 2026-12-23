"""ES: Comprueba la adaptación del panel y el manejo de cambios pendientes en Qt.
EN: Check responsive layout and pending edits in Qt.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mira_cursor.dialog import SettingsDialog
from mira_cursor.presets import Library
from mira_cursor.qt import QDialog, QEvent, QMessageBox, sip
from mira_cursor.settings import STYLES, Settings
from mira_cursor.storage import Storage
from tests import PanelTestCase, app


class ResponsiveTests(PanelTestCase):
    def setUp(self):
        """ES: Abre la configuración de un pincel con un nombre largo y dos variantes de la cruz.
        EN: Open settings for a brush with a long name and two cross variants.
        """
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Storage(Path(folder.name))
        self.lib = Library()
        self.first = self.lib.create("Boceto", Settings(size=31))
        self.second = self.lib.create("Tinta", Settings(size=55))
        self.brush = ("Prueba con un pincel de nombre largo " * 5, "lapiz.kpp")
        self.lib.assign(self.brush, self.first)
        self.store.load(Settings(), self.lib)
        self.d = SettingsDialog(
            None, Settings(), None, self.lib, self.brush, self.first, self.store
        )
        self.addCleanup(sip.delete, self.d)
        self.p = self.d.presets
        self.d.show()
        app.processEvents()

    def resize_panel(self, width, height):
        """ES: Espera a que Qt termine de acomodar el contenido y las barras de desplazamiento.
        EN: Wait for Qt to finish laying out content and scrollbars.
        """
        self.d.resize(width, height)
        for _ in range(3):
            app.processEvents()

    def test_width_changes_preserve_draft(self):
        """ES: Pasa de grilla a lista manteniendo los cambios, los accesos y el pincel.
        EN: Switch from grid to list while preserving edits, slots and the brush.
        """
        self.assertFalse(self.d.dirty())
        self.d.code.setText("#123456")
        for width in (360, 620, 1200, 360):
            with self.subTest(width=width):
                self.resize_panel(width, 480)
                self.assertEqual(self.d.scroll.horizontalScrollBar().maximum(), 0)
                self.assertTrue(self.d.preview.isVisible())
                self.assertTrue(self.d.save_button.isVisible())
                self.assertEqual(self.p.more.isVisible(), width < 800)
                self.assertEqual(self.d.design_picker.isVisible(), width < 800)
                self.assertEqual(self.p.picker.currentData(), self.first)
                self.assertEqual(self.p.slot_picker.currentData(), 1)
                self.assertEqual(self.p.link_picker.currentData(), self.first)
                self.assertEqual(self.d.values().color, "#123456")
                self.assertTrue(self.d.isWindowModified())
                self.assertTrue(self.d.pending.isVisible())

    def test_larger_font(self):
        """ES: Verifica que los controles sigan accesibles al ampliar el texto.
        EN: Check that controls remain accessible with larger text.
        """
        font = self.d.font()
        font.setPixelSize(20)
        self.d.setFont(font)
        self.resize_panel(420, 510)
        self.assertEqual(self.d.scroll.horizontalScrollBar().maximum(), 0)
        self.assertGreater(self.d.scroll.verticalScrollBar().maximum(), 0)
        self.assertIn(self.brush[0], self.p.title.toolTip())
        self.assertLess(len(self.p.title.text()), len(self.brush[0]))

    def test_compact_design_selection_and_cancel_png(self):
        """ES: Conserva el diseño en ambos selectores si se cancela la carga de un PNG.
        EN: Keep the design in both selectors when PNG loading is canceled.
        """
        self.resize_panel(390, 530)
        self.d.pick_design(STYLES.index("star"))
        self.d.numbers["count"][0].setValue(8)
        with patch.object(self.d, "pick_image", return_value=False):
            self.d.pick_design(STYLES.index("png"))
        self.resize_panel(1200, 760)
        self.assertEqual(self.d.group.checkedId(), STYLES.index("star"))
        self.assertEqual(self.d.design_picker.currentIndex(), STYLES.index("star"))
        self.assertEqual(self.d.values().count, 8)

    def test_unfocused_wheel(self):
        """ES: Una rueda sobre otro control no cambia de pincel ni de acceso al recorrer el panel.
        EN: Ensure scrolling over another control changes neither brush nor slot.
        """
        self.d.code.setFocus()
        for obj in (self.p.picker, self.p.link_picker, self.p.slot_picker, *self.d.numbers["size"]):
            event = QEvent(QEvent.Type.Wheel)
            self.assertTrue(self.d.eventFilter(obj, event))
            self.assertFalse(event.isAccepted())

    def test_close_cancel_and_discard(self):
        """ES: Al cancelar el cierre se conserva el borrador y al descartar no se escribe en disco.
        EN: Keep the draft when closing is canceled and avoid disk writes on discard.
        """
        self.p.link_picker.setCurrentIndex(2)
        self.d.numbers["size"][0].setValue(71)
        with patch(
            "mira_cursor.dialog.QMessageBox.question",
            side_effect=[QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Discard],
        ) as question:
            self.d.close()
            self.assertTrue(self.d.isVisible())
            self.assertEqual(self.d.values().size, 71)
            self.d.reject()
            self.assertEqual(question.call_count, 2)
        self.assertFalse(self.d.isVisible())
        self.assertEqual(self.lib.resolve(self.brush), self.first)
        self.assertFalse(self.store.main.exists())

    def test_failed_save_and_retry(self):
        """ES: Un error de disco permite reintentar y guarda ajustes y vínculos al mismo tiempo.
        EN: Allow retrying after a disk error and save settings and assignments together.
        """
        self.p.link_picker.setCurrentIndex(2)
        self.d.code.setText("#112233")
        with (
            patch.object(self.store, "save", side_effect=OSError("commit")),
            patch("mira_cursor.dialog.QMessageBox.warning") as warning,
        ):
            self.d.accept()
            warning.assert_called_once()
        self.assertTrue(self.d.isVisible())
        self.assertTrue(self.d.dirty())
        self.assertEqual(self.lib.resolve(self.brush), self.first)
        self.d.accept()
        self.assertEqual(self.d.result(), QDialog.DialogCode.Accepted)
        _, lib = Storage(self.store.directory).load(Settings(), Library())
        self.assertEqual(lib.resolve(self.brush), self.second)
        self.assertEqual(lib.items[self.second].settings.color, "#112233")
        self.assertEqual(lib.items[self.first], self.lib.items[self.first])

    def test_invalid_input_cannot_switch_or_save(self):
        """ES: Una edición incompleta no pasa a otra configuración ni reemplaza el último color.
        EN: Keep incomplete input from switching configurations or replacing the last color.
        """
        self.d.code.setText("#XX")
        self.d.accept()
        self.assertTrue(self.d.isVisible())
        self.assertFalse(self.p.picker.isEnabled())
        self.assertFalse(self.store.main.exists())
        self.d.code.setText("rgb(5, 100, 0)")
        self.assertTrue(self.p.picker.isEnabled())
        self.p.picker.setCurrentIndex(2)
        self.assertEqual(self.p.library.items[self.first].settings.color, "#056400")

    def test_name_retry(self):
        """ES: Un nombre repetido se puede corregir sin perder la configuración que se quiere copiar.
        EN: Allow correcting a duplicate name without losing the configuration being copied.
        """
        with (
            patch(
                "mira_cursor.preset_panel.QInputDialog.getText",
                side_effect=[("tinta", True), ("Tinta fina", True)],
            ),
            patch("mira_cursor.preset_panel.QMessageBox.warning") as warning,
        ):
            self.p.create_button.click()
            warning.assert_called_once()
        self.assertEqual(self.p.library.items[self.p.selected].name, "Tinta fina")
        self.assertEqual(self.p.library.items[self.p.selected].settings.size, 31)
        self.assertEqual(self.p.library.resolve(self.brush), self.first)

    def test_blocked_storage_disables_save(self):
        """ES: Informa el modo de lectura al abrir y no permite guardar ni con un color válido.
        EN: Show read-only mode on opening and prevent saving even with a valid color.
        """
        self.store.blocked = True
        d = SettingsDialog(None, Settings(), None, self.lib, self.brush, self.first, self.store)
        self.addCleanup(sip.delete, d)
        self.assertFalse(d.save_button.isEnabled())
        self.assertFalse(d.dirty())
        d.code.setText("#00BBDD")
        self.assertFalse(d.save_button.isEnabled())
        with patch.object(self.store, "save") as save:
            d.accept()
            save.assert_not_called()

    def test_brush_tooltip_is_escaped(self):
        """ES: El nombre del pincel se muestra como texto incluso si incluye etiquetas HTML.
        EN: Display a brush name as text even if it includes HTML tags.
        """
        from mira_cursor.preset_panel import BrushTitle

        title = BrushTitle(("<img src='prueba.png'>", "nombre.kpp"))
        self.addCleanup(sip.delete, title)
        self.assertNotIn("<img", title.toolTip())
        self.assertIn("&lt;img", title.toolTip())
