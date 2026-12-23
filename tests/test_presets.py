"""ES: Pruebas de configuraciones, acciones directas y seguimiento del pincel.
EN: Test configurations, direct actions and brush tracking.
"""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from mira_cursor.brushes import BrushWatcher
from mira_cursor.canvas import CanvasBinding
from mira_cursor.dialog import SettingsDialog
from mira_cursor.images import import_png, restore_image
from mira_cursor.presets import GROUP, INDEX, Library, brush_key, clean_name
from mira_cursor.qt import QDialog, QMessageBox, QObject, pyqtSignal, sip
from mira_cursor.settings import Settings
from mira_cursor.storage import Storage
from mira_cursor.transfer import BACKUP, SHARE, pack, unpack
from tests import PanelTestCase, app
from tests.test_canvas import Window

PEN = ("Tinta", "ink.kpp")
PENCIL = ("Lápiz", "graphite.kpp")


class Store:
    """ES: Reproduce el almacenamiento de Krita sin acceder a preferencias personales.
    EN: Simulate Krita storage without accessing personal preferences.
    """

    def __init__(self):
        """ES: Prepara un registro en memoria.
        EN: Set up an in-memory record.
        """
        self.data = {}

    def readSetting(self, group, key, default):
        """ES: Devuelve el valor guardado o el que corresponde a la primera ejecución.
        EN: Return the stored value or its first-run default.
        """
        return self.data.get((group, key), default)

    def writeSetting(self, group, key, value):
        """ES: Guarda los datos tal como los recibe la interfaz de Krita.
        EN: Store data exactly as received by Krita's interface.
        """
        self.data[group, key] = value


class LibraryTests(unittest.TestCase):
    def setUp(self):
        """ES: Crea dos cruces independientes que comparten la misma forma.
        EN: Create two independent cursors with the same cross shape.
        """
        self.lib = Library()
        self.small = self.lib.create("Tinta fina", Settings(size=21, color="#FF479B"))
        self.big = self.lib.create("Boceto", Settings(size=61, color="#03FFAA"))

    def test_name_validation(self):
        """ES: Rechaza nombres vacíos, repetidos o reservados y normaliza espacios.
        EN: Reject empty, duplicate or reserved names and normalize whitespace.
        """
        for name in (" ", "\n", " GENERAL ", "General", "Tinta   FINA", "a" * 61, None, "a\x00b"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.lib.create(name, Settings())
        self.assertEqual(clean_name("  Diseño  3  "), "Diseño 3")
        self.lib.rename(self.small, "Lápiz")
        with self.assertRaises(ValueError):
            self.lib.rename(self.big, "La\u0301piz")

    def test_round_trip(self):
        """ES: Conserva datos, accesos, tildes y pinceles después de guardar y volver a leer.
        EN: Preserve settings, slots, accents and brushes across a save and reload.
        """
        self.lib.assign(PEN, self.small)
        self.lib.assign(PENCIL, self.big)
        self.lib.rename(self.small, 'Tinta "azul" · 日本')
        self.lib.set_slot(self.big, 7)
        db = Store()
        self.lib.save(db, Library())
        restored = Library.load(db)
        self.assertEqual(self.lib, restored)
        self.assertEqual(restored.items[restored.resolve(PEN)].settings.size, 21)
        self.assertEqual(restored.items[restored.resolve(PENCIL)].settings.size, 61)
        self.assertGreater(restored.create("Nueva", Settings()), self.big)

    def test_shared_and_independent_links(self):
        """ES: Permite compartir una configuración y desvincular un solo pincel.
        EN: Share a configuration across brushes and unlink just one brush.
        """
        self.lib.assign(PEN, self.big)
        self.lib.assign(PENCIL, self.big)
        self.lib.assign(PEN, 0)
        self.assertEqual(self.lib.resolve(PEN), 0)
        self.assertEqual(self.lib.resolve(PENCIL), self.big)
        self.assertEqual(self.lib.resolve(None), 0)

    def test_temporal_override(self):
        """ES: Una elección manual o General no modifican la asignación guardada.
        EN: Check that manual selections and General leave saved assignments unchanged.
        """
        self.lib.assign(PEN, self.small)
        self.assertEqual(self.lib.resolve(PEN, self.big), self.big)
        self.assertEqual(self.lib.resolve(PEN, 0), 0)
        self.assertEqual(self.lib.resolve(PEN, 9999), self.small)
        self.assertEqual(self.lib.resolve(PEN), self.small)

    def test_slots_swap_and_empty(self):
        """ES: Intercambia dos accesos ocupados y luego libera uno de ellos.
        EN: Swap two occupied slots and then free one of them.
        """
        self.lib.set_slot(self.big, 1)
        self.assertEqual(self.lib.slots, {1: self.big, 2: self.small})
        self.lib.set_slot(self.big, 0)
        self.assertEqual(self.lib.slots, {2: self.small})
        with self.assertRaises(ValueError):
            self.lib.set_slot(self.big, 11)

    def test_delete_and_create_preserves_other_ids(self):
        """ES: Evita reutilizar un identificador que otra ventana puede tener activo.
        EN: Avoid reusing an identifier that another window may still have active.
        """
        self.lib.assign(PEN, self.big)
        self.lib.delete(self.big)
        new = self.lib.create("Otra", Settings())
        self.assertNotEqual(new, self.big)
        self.assertEqual(self.lib.resolve(PEN, self.big), 0)
        self.assertEqual(self.lib.slot_for(new), 2)
        self.assertEqual(self.lib.slot_for(self.small), 1)

    def test_more_than_ten(self):
        """ES: Los atajos de recorrido incluyen las configuraciones sin acceso numerado.
        EN: Include configurations without numbered slots when cycling by keyboard.
        """
        for i in range(13):
            last = self.lib.create(f"Variante {i}", Settings())
        self.assertEqual(len(self.lib.slots), 10)
        self.assertEqual(self.lib.slot_for(last), 0)
        self.assertEqual(self.lib.adjacent(last, 1), self.small)
        self.assertEqual(self.lib.adjacent(self.small, -1), last)
        self.assertEqual(self.lib.adjacent(0, -1), last)
        self.assertEqual(self.lib.adjacent(0, 1), self.small)
        self.assertIsNone(Library().adjacent(0, 1))
        self.lib.set_slot(last, 1)
        self.assertEqual(self.lib.slot_for(last), 1)
        self.assertEqual(self.lib.slot_for(self.small), 0)

    def test_png_snapshots(self):
        """ES: Conserva dos imágenes independientes y elimina sólo el registro correspondiente.
        EN: Keep two independent images and delete only the requested record.
        """
        db = Store()
        ids = []
        images = []
        for name in ("Pixel", "Aurora"):
            png, image = import_png(
                Path(__file__).resolve().parents[1] / "mira_cursor" / "examples" / (name + ".png")
            )
            images.append(image)
            ids.append(self.lib.create(name, Settings(style="png", png=png, hot_x=20)))
        non_image = self.lib.create("Cruz", Settings(png=png))
        self.assertFalse(self.lib.items[non_image].settings.png)
        self.lib.save(db, Library())
        restored = Library.load(db)
        for i, image in zip(ids, images):
            self.assertEqual(restore_image(restored.items[i].settings)[1], image)
        restored.delete(ids[0])
        restored.save(db, self.lib)
        self.assertEqual(db.data[GROUP, f"preset_{ids[0]}"], "")
        self.assertEqual(Library.load(db), restored)

    def test_corrupt_index(self):
        """ES: Descarta registros ilegibles sin borrar las demás configuraciones.
        EN: Discard unreadable records while preserving other configurations.
        """
        db = Store()
        for raw in ["", None, "null", "[]", "{}", "{", '{"items":1}']:
            db.data[GROUP, INDEX] = raw
            self.assertEqual(Library.load(db), Library())
        db.data[GROUP, INDEX] = json.dumps(
            {
                "items": [
                    None,
                    [],
                    [1, "Uno", 1],
                    [True, "Dos", 2],
                    [2, "UNO", 3],
                    [3, "Tres", 1],
                    [5, "No existe", 4],
                ],
                "links": [None, [1, "x", 1], ["a", "b", 5], ["a", "b", True], ["x", "y", 3]],
            }
        )
        for i in (1, 2, 3):
            db.data[GROUP, f"preset_{i}"] = Settings().dump()
        restored = Library.load(db)
        self.assertEqual(list(restored.items), [1, 3])
        self.assertEqual(restored.slots, {1: 1})
        self.assertEqual(restored.links, {("x", "y"): 3})

    def test_brush_identity(self):
        """ES: Separa pinceles homónimos sin guardar rutas absolutas y admite recursos sin archivo.
        EN: Distinguish brushes with matching names without saving paths and allow fileless resources.
        """
        resource = Mock()
        resource.name.return_value = PEN[0]
        resource.filename.return_value = r"C:\Prueba\ink.kpp"
        self.assertEqual(brush_key(resource), PEN)
        resource.filename.return_value = "otro.kpp"
        self.assertNotEqual(brush_key(resource), PEN)
        resource.filename.return_value = ""
        self.assertEqual(brush_key(resource), (PEN[0], ""))
        self.assertIsNone(brush_key(None))


class PanelTests(unittest.TestCase):
    def setUp(self):
        """ES: Abre una copia editable con una configuración ya vinculada.
        EN: Open an editable copy with an existing brush assignment.
        """
        self.lib = Library()
        self.one = self.lib.create("Tinta", Settings(size=21))
        self.lib.assign(PEN, self.one)
        self.general = Settings(color="#CAFFEE")
        self.d = SettingsDialog(None, self.general, None, self.lib, PEN, self.one)
        self.addCleanup(sip.delete, self.d)
        self.p = self.d.presets

    def test_save_as(self):
        """ES: Guardar como crea otra cruz sin modificar la asignada al pincel.
        EN: Check that Save as creates a new cross without changing the assigned one.
        """
        self.d.set_color("#ff0077")
        with patch.object(self.p, "ask_name", return_value="Tinta rosa"):
            self.p.create_button.click()
        self.d.accept()
        self.assertEqual(self.p.library.items[self.one].settings, Settings(size=21))
        self.assertEqual(self.p.library.items[self.p.selected].settings.color, "#FF0077")
        self.assertEqual(self.p.library.resolve(PEN), self.one)
        self.assertEqual(self.p.general, self.general)

    def test_edit_then_switch(self):
        """ES: Las ediciones quedan en el borrador correcto al pasar a General y volver.
        EN: Keep edits in the right draft when switching to General and back.
        """
        self.d.numbers["size"][0].setValue(75)
        self.p.picker.setCurrentIndex(0)
        self.assertEqual(self.d.values(), self.general)
        self.p.picker.setCurrentIndex(1)
        self.assertEqual(self.d.values().size, 75)
        self.d.reject()
        self.assertEqual(self.lib.items[self.one].settings.size, 21)

    def test_link_and_unlink(self):
        """ES: El selector de asignación abre la mira que corresponde al pincel.
        EN: Open the matching brush cursor from the assignment selector.
        """
        self.p.link_picker.setCurrentIndex(0)
        self.assertEqual(self.p.selected, 0)
        self.assertEqual(self.d.values(), self.general)
        self.p.link_picker.setCurrentIndex(1)
        self.assertEqual(self.p.library.resolve(PEN), self.one)
        self.assertEqual(self.d.values().size, 21)

    def test_rename_keeps_slot_and_link(self):
        """ES: Cambiar el nombre conserva el número de acceso y el pincel asignado.
        EN: Preserve the slot number and assigned brush when renaming.
        """
        with patch.object(self.p, "ask_name", return_value="Otro nombre"):
            self.p.rename_button.click()
        self.assertEqual(self.p.library.items[self.one].name, "Otro nombre")
        self.assertEqual(self.p.library.resolve(PEN), self.one)
        self.assertEqual(self.p.slot_picker.currentData(), 1)
        self.assertEqual(self.lib.items[self.one].name, "Tinta")

    def test_cancel_then_confirm_delete(self):
        """ES: Comprueba las dos respuestas posibles al eliminar una mira vinculada.
        EN: Check both responses to deleting an assigned cursor.
        """
        with patch(
            "mira_cursor.preset_panel.QMessageBox.question",
            side_effect=[QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes],
        ):
            self.p.delete_button.click()
            self.assertEqual(self.p.selected, self.one)
            self.p.delete_button.click()
        self.assertEqual(self.p.selected, 0)
        self.assertEqual(self.p.library, Library())
        self.assertEqual(self.lib.resolve(PEN), self.one)

    def test_no_document(self):
        """ES: Permite crear configuraciones sin un dibujo abierto.
        EN: Allow creating configurations without an open document.
        """
        d = SettingsDialog(None, self.general, None)
        self.addCleanup(sip.delete, d)
        with patch.object(d.presets, "ask_name", return_value="Nuevo"):
            d.presets.create()
        self.assertEqual(len(d.presets.library.items), 1)
        self.assertFalse(d.presets.library.links)


class PictureTests(PanelTestCase):
    """ES: Agrega imágenes una por una y vuelve a abrir las miras que ya se guardaron.
    EN: Add images one at a time and reopen previously saved cursors.
    """

    def setUp(self):
        """ES: Usa los ejemplos incluidos y escribe sólo en una carpeta temporal.
        EN: Use bundled examples and write only to a temporary folder.
        """
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.examples = Path(__file__).resolve().parents[1] / "mira_cursor" / "examples"
        self.general = Settings(style="ring", size=55, enabled=False)
        self.open_panel()

    def open_panel(self):
        """ES: Carga desde el disco como en una nueva sesión de Krita.
        EN: Load from disk as in a new Krita session.
        """
        store = Storage(self.directory)
        general, library = store.load(self.general, Library())
        self.d = SettingsDialog(
            None, general, None, library, PEN, library.resolve(PEN), store, "es"
        )
        self.addCleanup(sip.delete, self.d)
        self.p = self.d.presets

    def add(self, filename, name):
        """ES: Sustituye sólo los diálogos del sistema y pulsa el botón real del panel.
        EN: Stub only the system dialogs and click the actual panel button.
        """
        with (
            patch(
                "mira_cursor.dialog.QFileDialog.getOpenFileName",
                return_value=(str(self.examples / filename), ""),
            ),
            patch(
                "mira_cursor.preset_panel.QInputDialog.getText", return_value=(name, bool(name))
            ) as prompt,
        ):
            self.p.add_button.click()
            return prompt.call_args.kwargs["text"]

    def test_save_reopen_add_and_assign(self):
        """ES: Guarda una mira y después otra sin cambiar la primera ni su pincel.
        EN: Save one cursor then another without changing the first or its brush.
        """
        self.assertEqual(self.add("Aurora.png", "Mira 1"), "Mira 1")
        self.d.numbers["hot_x"][0].setValue(14)
        self.d.numbers["size"][0].setValue(69)
        self.p.link_picker.setCurrentIndex(1)
        first = self.p.library.items[1]
        self.d.accept()
        self.assertEqual(self.d.result(), QDialog.DialogCode.Accepted)
        self.open_panel()
        self.assertEqual(self.p.selected, 1)
        self.assertEqual(self.add("Pixel.png", "Trazo"), "Mira 2")
        self.assertEqual(self.p.selected, 2)
        self.assertFalse(self.d.values().enabled)
        self.assertEqual(self.d.values().hot_x, 50)
        self.assertEqual(self.d.values().size, Settings().size)
        self.d.numbers["hot_y"][0].setValue(85)
        self.d.accept()
        self.open_panel()
        self.assertFalse(self.d.dirty())
        self.assertEqual(self.p.general, self.general)
        self.assertEqual(self.p.library.items[1], first)
        self.assertEqual(self.p.library.slots, {1: 1, 2: 2})
        self.assertEqual(self.p.library.links, {PEN: 1})
        self.assertEqual(self.d.values().hot_x, 14)
        self.p.picker.setCurrentIndex(2)
        self.assertEqual(self.d.values().hot_y, 85)
        self.assertNotEqual(self.d.values().png, first.settings.png)
        for combo in (self.p.picker, self.p.link_picker):
            self.assertTrue(combo.itemIcon(0).isNull())
            self.assertFalse(combo.itemIcon(1).isNull())
            self.assertFalse(combo.itemIcon(2).isNull())
        for kind in (BACKUP, SHARE):
            raw = pack(kind, *self.p.snapshot())
            self.assertNotIn(b"Aurora.png", raw)
            self.assertNotIn(b"Pixel.png", raw)
            self.assertEqual(unpack(raw)[2].items, self.p.library.items)

    def test_pending_changes_and_discard(self):
        """ES: Guarda el borrador de cada imagen y permite descartar toda la edición.
        EN: Keep a draft for each image and allow discarding the entire edit.
        """
        self.d.numbers["size"][0].setValue(65)
        self.add("Pixel.png", "Punta")
        self.d.numbers["hot_x"][0].setValue(21)
        self.add("Aurora.png", "Luz")
        self.p.picker.setCurrentIndex(1)
        self.assertEqual(self.d.values().hot_x, 21)
        self.p.picker.setCurrentIndex(0)
        self.assertEqual(self.d.values().size, 65)
        self.d.reject()
        self.open_panel()
        self.assertEqual(self.d.values(), self.general)
        self.assertEqual(self.p.picker.count(), 1)

    def test_cancel_or_invalid_file(self):
        """ES: Cancelar cualquiera de los pasos o leer un archivo dañado no modifica la mira.
        EN: Canceling either step or reading a damaged file leaves the cursor alone.
        """
        self.add("Pixel.png", "Lápiz")
        self.d.numbers["opacity"][0].setValue(60)
        before = self.p.snapshot()
        self.add("Aurora.png", "")
        broken = self.directory / "broken.png"
        broken.write_bytes(b"invalid")
        with (
            patch(
                "mira_cursor.dialog.QFileDialog.getOpenFileName",
                side_effect=[("", ""), (str(broken), "")],
            ),
            patch("mira_cursor.preset_panel.QInputDialog.getText") as prompt,
            patch.object(QMessageBox, "warning") as warning,
        ):
            self.p.add_button.click()
            self.p.add_button.click()
            prompt.assert_not_called()
            warning.assert_called_once()
        self.assertEqual(self.p.snapshot(), before)
        self.assertEqual(self.p.selected, 1)
        self.assertEqual(self.p.library.last_id, 1)

    def test_duplicate_name_and_live_thumbnail(self):
        """ES: Corrige un nombre repetido y actualiza sólo el ícono de la mira editada.
        EN: Correct a duplicate name and update only the edited cursor's icon.
        """
        self.add("Pixel.png", "Tinta")
        with (
            patch(
                "mira_cursor.dialog.QFileDialog.getOpenFileName",
                return_value=(str(self.examples / "Aurora.png"), ""),
            ),
            patch(
                "mira_cursor.preset_panel.QInputDialog.getText",
                side_effect=[("tinta", True), ("Boceto", True)],
            ),
            patch.object(QMessageBox, "warning") as warning,
        ):
            self.p.add_button.click()
            warning.assert_called_once()
        self.assertEqual(self.p.picker.count(), 3)
        self.assertEqual(self.p.library.items[2].name, "Boceto")
        previous = self.p.picker.itemIcon(1).cacheKey()
        self.assertNotEqual(previous, self.p.picker.itemIcon(2).cacheKey())
        with patch(
            "mira_cursor.dialog.QFileDialog.getOpenFileName",
            return_value=(str(self.examples / "Pixel.png"), ""),
        ):
            self.d.pick_image()
        self.assertEqual(previous, self.p.picker.itemIcon(2).cacheKey())
        self.d.remove_image()
        self.assertTrue(self.p.picker.itemIcon(2).isNull())
        self.assertEqual(previous, self.p.picker.itemIcon(1).cacheKey())
        self.assertEqual(self.p.selected, 2)

    def test_compact_and_language(self):
        """ES: Permite agregar otra imagen en ambos idiomas y al achicar el panel.
        EN: Add another image in either language and in a narrow panel.
        """
        self.add("Pixel.png", "Tinta")
        self.d.show()
        for code, width, expected in (
            ("en", 1000, "New from PNG"),
            ("en", 360, "+ PNG"),
            ("es", 360, "+ PNG"),
            ("es", 900, "Nueva con PNG"),
        ):
            with self.subTest(language=code, width=width):
                self.d.language_picker.setCurrentIndex(self.d.language_picker.findData(code))
                self.d.resize(width, 500)
                for _ in range(3):
                    app.processEvents()
                self.assertTrue(self.p.add_button.isVisible())
                self.assertIn(expected, self.p.add_button.text().replace("&", ""))
                self.assertEqual(self.d.scroll.horizontalScrollBar().maximum(), 0)
                self.assertFalse(self.p.picker.itemIcon(1).isNull())
                self.assertEqual(self.p.selected, 1)

    def test_narrow_png_with_large_heading(self):
        """ES: Un título ancho deja espacio para elegir otra mira sin desplazar el panel.
        EN: A wide heading leaves room to select another cursor without scrolling sideways.
        """
        self.add("Pixel.png", "Tinta")
        font = self.p.heading.font()
        font.setPixelSize(26)
        self.p.heading.setFont(font)
        self.d.resize(360, 500)
        self.d.show()
        for _ in range(3):
            app.processEvents()
        self.assertEqual(self.d.scroll.horizontalScrollBar().maximum(), 0)
        self.assertGreaterEqual(self.p.picker.width(), self.p.picker.minimumSizeHint().width())
        self.assertFalse(self.p.picker.geometry().intersects(self.p.add_button.geometry()))
        self.assertEqual(self.p.picker.currentData(), 1)

    def test_wide_actions_wrap_and_return(self):
        """ES: Al variar el ancho, los botones anchos cambian de fila sin perder la mira.
        EN: Wide buttons move between rows on resize while preserving the selected cursor.
        """
        self.add("Pixel.png", "Tinta")
        self.p.rename_button.setMinimumWidth(630)
        self.d.show()
        for width, stacked in ((1100, True), (1700, False), (1100, True)):
            with self.subTest(width=width):
                self.d.resize(width, 500)
                for _ in range(3):
                    app.processEvents()
                self.assertTrue(self.p.rename_button.isVisible())
                self.assertEqual(self.d.scroll.horizontalScrollBar().maximum(), 0)
                self.assertEqual(self.p.actions.y() > self.p.picker.geometry().bottom(), stacked)
                self.assertEqual(self.p.picker.currentData(), 1)


class FakeView(QObject):
    """ES: Representa las señales de una vista con un pincel disponible.
    EN: Represent signals from a view with an available brush.
    """

    currentBrushPresetChanged = pyqtSignal()

    def __init__(self, key):
        """ES: Prepara un recurso de prueba con nombre y archivo.
        EN: Prepare a test resource with a name and filename.
        """
        super().__init__()
        self.resource = Mock()
        self.resource.name.return_value, self.resource.filename.return_value = key

    def currentBrushPreset(self):
        """ES: Devuelve el pincel que usa la vista simulada.
        EN: Return the brush used by the simulated view.
        """
        return self.resource


class FakeWindow(QObject):
    """ES: Reproduce la ventana persistente que devuelve la API de Krita.
    EN: Simulate the persistent window returned by the Krita API.
    """

    activeViewChanged = pyqtSignal()


class WatcherTests(unittest.TestCase):
    def setUp(self):
        """ES: Conecta una ventana y una vista simuladas al controlador de lienzo real.
        EN: Connect a simulated window and view to the real canvas controller.
        """
        self.win = Window()
        self.addCleanup(sip.delete, self.win.main)
        self.view = FakeView(PEN)
        self.window = FakeWindow()
        self.window.qwindow = self.win.qwindow
        self.window.activeView = Mock(return_value=self.view)
        api = Mock()
        api.windows.return_value = [self.window]
        self.watcher = BrushWatcher(api, CanvasBinding(self.win))
        # ES: Primero se detecta el lienzo y en el ciclo siguiente se conecta la vista.
        # EN: Detect the canvas first and connect the view on the next event loop iteration.
        app.processEvents()
        app.processEvents()

    def test_same_brush_and_real_change(self):
        """ES: Sólo un cambio de pincel real descarta la mira elegida por teclado.
        EN: Clear the keyboard selection only when the brush actually changes.
        """
        self.assertEqual(self.watcher.key, PEN)
        self.watcher.manual = 2
        self.view.currentBrushPresetChanged.emit()
        self.assertEqual(self.watcher.manual, 2)
        self.view.resource.name.return_value, self.view.resource.filename.return_value = PENCIL
        self.view.currentBrushPresetChanged.emit()
        self.assertIsNone(self.watcher.manual)
        self.assertEqual(self.watcher.key, PENCIL)

    def test_tab_and_close(self):
        """ES: Desconecta la pestaña anterior y vuelve a General al cerrar la última vista.
        EN: Disconnect the previous tab and return to General when the last view closes.
        """
        new = FakeView(PENCIL)
        self.window.activeView.return_value = new
        self.window.activeViewChanged.emit()
        app.processEvents()
        self.assertEqual(self.watcher.key, PENCIL)
        self.assertEqual(self.view.receivers(self.view.currentBrushPresetChanged), 0)
        self.window.activeView.return_value = None
        self.window.activeViewChanged.emit()
        app.processEvents()
        self.assertIsNone(self.watcher.key)

    def test_view_destroyed_before_queued_change(self):
        """ES: Tolera que Qt destruya la vista antes de entregar el cambio de pestaña.
        EN: Handle Qt destroying a view before delivering the tab change.
        """
        self.watcher.manual = 1
        self.window.activeViewChanged.emit()
        sip.delete(self.view)
        self.window.activeView.return_value = None
        app.processEvents()
        self.assertIsNone(self.watcher.key)
        self.assertIsNone(self.watcher.manual)
        self.window.activeView.return_value = FakeView(PENCIL)
        self.window.activeViewChanged.emit()
        app.processEvents()
        self.assertEqual(self.watcher.key, PENCIL)

    def test_closed_window_wrapper_and_recovery(self):
        """ES: Recupera la asignación si la ventana se cierra durante la consulta de la vista.
        EN: Recover the assignment after the window closes during a view lookup.
        """
        self.window.activeView.side_effect = RuntimeError("window closed")
        self.watcher.connect_view()
        self.assertIsNone(self.watcher.key)
        self.assertEqual(self.view.receivers(self.view.currentBrushPresetChanged), 0)
        self.window.activeView.side_effect = None
        self.watcher.connect_view()
        self.assertEqual(self.watcher.key, PEN)
        sip.delete(self.window)
        self.watcher.connect_view()
        self.assertIsNone(self.watcher.key)
