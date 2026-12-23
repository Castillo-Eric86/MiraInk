"""ES: Intercambio de miras, privacidad, recuperación y cancelación desde el panel.
EN: Cursor sharing, privacy, recovery and cancellation from the panel.
"""

import ast
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mira_cursor import __version__, storage
from mira_cursor.dialog import SettingsDialog
from mira_cursor.images import import_png
from mira_cursor.presets import Library
from mira_cursor.qt import QMessageBox, sip
from mira_cursor.settings import Settings
from mira_cursor.transfer import BACKUP, SHARE, export_file, merge, pack, read_file, unpack

ROOT = Path(__file__).resolve().parents[1]
BRUSH = ("Personal", "privado.kpp")


class TransferTests(unittest.TestCase):
    def setUp(self):
        """ES: Prepara una colección privada y un destino temporal independiente.
        EN: Set up a private collection and a separate temporary destination.
        """
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "Colección ñ.mira"
        self.png, _ = import_png(ROOT / "mira_cursor/examples/Pixel.png")
        self.general = Settings(enabled=False, style="star", size=77, color="#AABBCC", png=self.png)
        self.lib = Library()
        self.first = self.lib.create("Lápiz", Settings(size=29))
        self.lib.update(
            self.first, Settings(size=29, png=self.png, profiles={"ring": {"size": 73}})
        )
        self.lib.assign(BRUSH, self.first)
        self.lib.set_slot(self.first, 9)

    def test_backup_roundtrip(self):
        """ES: Traslada todos los perfiles, PNG, vínculos y accesos sin depender de rutas.
        EN: Transfer all profiles, PNGs, links and slots without depending on paths.
        """
        self.lib.create("Imagen", Settings(style="png", png=self.png, hot_y=12))
        export_file(self.path, BACKUP, self.general, self.lib)
        self.assertEqual(read_file(self.path), (BACKUP, self.general, self.lib))
        self.assertNotIn(str(ROOT).encode(), self.path.read_bytes())

    def test_existing_demo_in_miraink(self):
        """ES: Importa la colección anterior sin convertir datos ni reasignar accesos.
        EN: Import the earlier collection without converting data or reassigning shortcuts.
        """
        sample = ROOT / "docs" / "MiraInk-demo.mira"
        kind, general, library = read_file(sample)
        self.assertEqual((kind, general), (SHARE, Settings()))
        self.assertEqual(
            [c.name for c in library.items.values()], ["Kiwi", "Laguna", "Nova", "Aurora"]
        )
        self.assertTrue(library.items[4].settings.png)
        self.assertFalse(library.slots or library.links)

    def test_share_privacy(self):
        """ES: Excluye General, imágenes ocultas, nombres de pinceles y accesos al compartir.
        EN: Exclude General, hidden images, brush names and slots when sharing.
        """
        raw = pack(SHARE, self.general, self.lib)
        for value in (self.png, BRUSH[0], BRUSH[1], self.general.color):
            self.assertNotIn(value.encode(), raw)
        kind, general, shared = unpack(raw)
        self.assertEqual((kind, general), (SHARE, Settings()))
        self.assertEqual(shared.items[1].settings, Settings(size=29))
        self.assertFalse(shared.links or shared.slots)

    def test_visible_image(self):
        """ES: Mantiene la miniatura visible, incluida su punta, en el archivo compartido.
        EN: Keep the visible thumbnail and its hotspot in the shared file.
        """
        cfg = Settings(style="png", png=self.png, hot_x=13)
        self.lib.update(self.first, cfg)
        self.assertEqual(unpack(pack(SHARE, self.general, self.lib))[2].items[1].settings, cfg)

    def test_collision(self):
        """ES: Conserva los originales al importar nombres repetidos con distintas mayúsculas.
        EN: Keep originals when importing duplicate names with different capitalization.
        """
        current = self.lib.draft()
        current.create("LÁPIZ (2)", Settings())
        incoming = Library()
        incoming.create("LÁPIZ", Settings(size=61))
        long = "x" * 60
        current.create(long, Settings())
        incoming.create(long, Settings())
        combined, number = merge(self.general, current, incoming)
        self.assertEqual(combined.items[number].name, "LÁPIZ (3)")
        self.assertEqual(len(combined.items[number + 1].name), 60)
        self.assertEqual(combined.slots, current.slots)
        self.assertEqual(combined.links, current.links)
        self.assertEqual(combined.items[1], current.items[1])
        self.assertEqual(len(current.items), 3)

    def test_corrupt_or_incompatible(self):
        """ES: Rechaza archivos incompletos, versiones futuras y claves repetidas.
        EN: Reject incomplete files, future formats and duplicate keys.
        """
        raw = pack(BACKUP, self.general, self.lib)
        for bad in [
            b"",
            b"[]",
            raw[:-1],
            raw.replace(b"star", b"ring"),
            raw.replace(b'"version": 1', b'"version": 2'),
            b'{"type": "share",' + raw[1:],
            b'{"a": "\xff"}',
        ]:
            with self.assertRaises(ValueError):
                unpack(bad)

    def test_corrupt_png(self):
        """ES: Rechaza una imagen dañada incluso si la suma del archivo coincide.
        EN: Reject a corrupt image even if its file checksum matches.
        """
        for png in ("", "!!!", "AAAA", "YQ==" * 12):
            with self.assertRaises(ValueError):
                pack(BACKUP, Settings(style="png", png=png), self.lib)

    def test_false_share(self):
        """ES: Detecta una copia privada etiquetada como compartida con suma recalculada.
        EN: Detect a private backup relabeled as shared even with a new checksum.
        """
        doc = json.loads(pack(BACKUP, self.general, self.lib))
        del doc["sha256"]
        doc["type"] = SHARE
        doc["sha256"] = storage._checksum(doc)
        with self.assertRaisesRegex(ValueError, "private"):
            unpack(json.dumps(doc).encode())

    def test_size_limit(self):
        """ES: Controla el límite de lectura y de combinación sin alterar el destino.
        EN: Enforce read and merge limits while preserving the destination.
        """
        raw = pack(SHARE, self.general, self.lib)
        self.path.write_bytes(raw)
        with patch.object(storage, "MAX_BYTES", 100):
            with self.assertRaises(OSError):
                read_file(self.path)
            with self.assertRaises(OSError):
                merge(self.general, self.lib, self.lib)
            with self.assertRaises(OSError):
                export_file(self.path, BACKUP, self.general, self.lib)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_refuse_wrong_destination(self):
        """ES: Evita reemplazar documentos u otros archivos ajenos al formato.
        EN: Prevent overwriting documents or unrelated files.
        """
        path = self.path.with_suffix(".kra")
        path.write_bytes(b"original")
        with self.assertRaises(OSError):
            export_file(path, BACKUP, self.general, self.lib)
        self.assertEqual(path.read_bytes(), b"original")

    def panel(self, blocked=False):
        """ES: Construye el panel con preferencias aisladas y una mira ya asignada.
        EN: Build the panel with isolated preferences and an assigned cursor.
        """
        store = storage.Storage(self.path.parent / "prefs")
        store.load(Settings(), self.lib)
        store.blocked = blocked
        d = SettingsDialog(None, Settings(), None, self.lib, BRUSH, self.first, store)
        self.addCleanup(sip.delete, d)
        return d

    def open_in_panel(self, d, accept=True):
        """ES: Simula la selección del archivo y la respuesta a la confirmación.
        EN: Simulate file selection and the confirmation response.
        """
        with (
            patch(
                "mira_cursor.file_menu.QFileDialog.getOpenFileName",
                return_value=(str(self.path), ""),
            ),
            patch.object(d.files, "confirm", return_value=accept),
        ):
            d.files.import_action.trigger()

    def test_merge_before_save(self):
        """ES: Mantiene el cambio en pantalla al importar y permite descartar todo el borrador.
        EN: Keep the current edit on import and allow discarding the whole draft.
        """
        d = self.panel()
        d.code.setText("#114477")
        export_file(self.path, SHARE, self.general, self.lib)
        self.open_in_panel(d)
        self.assertEqual(d.presets.library.items[1].settings.color, "#114477")
        self.assertEqual(d.presets.library.items[2].name, "Lápiz (2)")
        self.assertEqual(d.presets.library.links, self.lib.links)
        self.assertEqual(d.presets.selected, 2)
        d.reject()
        self.assertFalse(d.storage.main.exists())
        self.assertEqual(len(self.lib.items), 1)

    def test_restore_empty_collection(self):
        """ES: Una copia con sólo General se confirma recién al guardar y mantiene el estado global.
        EN: Apply a General-only backup on Save and preserve the global enable state.
        """
        d = self.panel()
        export_file(self.path, BACKUP, self.general, Library())
        self.open_in_panel(d, False)
        self.assertEqual(d.presets.selected, self.first)
        self.open_in_panel(d)
        self.assertEqual(d.values(), self.general)
        self.assertTrue(d.presets.restored)
        self.assertEqual(d.presets.selected, 0)
        self.assertFalse(d.storage.main.exists())
        d.accept()
        self.assertEqual(storage.decode(d.storage.main.read_bytes()), (self.general, Library()))
        self.assertEqual(storage.decode(d.storage.backup.read_bytes()), (Settings(), self.lib))

    def test_restore_linked_and_disabled(self):
        """ES: Muestra la mira del pincel restaurado, aun con el complemento apagado.
        EN: Show the restored brush cursor even when the plugin is disabled.
        """
        d = self.panel()
        other = Library()
        other.create("Tinta", Settings())
        other.assign(BRUSH, other.create("Fina", Settings(size=23)))
        export_file(self.path, BACKUP, self.general, other)
        self.open_in_panel(d)
        self.assertEqual(d.presets.selected, 2)
        self.assertFalse(d.enabled.isChecked())
        self.assertEqual(d.values().size, 23)
        self.assertEqual(d.presets.library, other)

    def test_invalid_file_preserves_draft(self):
        """ES: Un archivo inválido no cambia el pincel ni el color pendiente.
        EN: Invalid files leave the brush and pending color unchanged.
        """
        d = self.panel()
        d.code.setText("#008899")
        self.path.write_bytes(b"invalid")
        with patch.object(QMessageBox, "warning") as warning:
            self.open_in_panel(d)
            warning.assert_called_once()
        self.assertEqual(d.values().color, "#008899")
        self.assertEqual(d.presets.library, self.lib)

    def test_export_current_and_general(self):
        """ES: Exporta la edición actual con extensión automática sin modificar el perfil local.
        EN: Export the current edit with an automatic extension and leave the local profile intact.
        """
        d = self.panel()
        for index in (1, 0):
            d.presets.picker.setCurrentIndex(index)
            d.code.setText("#003377")
            with (
                patch(
                    "mira_cursor.file_menu.QFileDialog.getSaveFileName",
                    return_value=(str(self.path.with_suffix("")), ""),
                ),
                patch.object(QMessageBox, "information"),
                patch.object(d.files, "confirm", return_value=True),
            ):
                d.files.save_file("current")
            kind, _, incoming = read_file(self.path)
            self.assertEqual(kind, SHARE)
            self.assertEqual(incoming.items[1].settings.color, "#003377")
            self.assertFalse(d.storage.main.exists())

    def test_cancel_overwrite(self):
        """ES: Cancelar un reemplazo deja intacto el archivo de destino.
        EN: Canceling an overwrite leaves the destination intact.
        """
        d = self.panel()
        self.path.write_bytes(b"original")
        with (
            patch(
                "mira_cursor.file_menu.QFileDialog.getSaveFileName",
                return_value=(str(self.path), ""),
            ),
            patch.object(d.files, "confirm", return_value=False),
        ):
            d.files.save_file(BACKUP)
        self.assertEqual(self.path.read_bytes(), b"original")

    def test_read_only(self):
        """ES: Permite rescatar miras en modo de lectura y bloquea las importaciones.
        EN: Allow rescuing cursors in read-only mode while blocking imports.
        """
        d = self.panel(True)
        self.assertFalse(d.files.import_action.isEnabled())
        d.files.refresh()
        self.assertTrue(d.files.all_action.isEnabled())
        with (
            patch(
                "mira_cursor.file_menu.QFileDialog.getSaveFileName",
                return_value=(str(self.path), ""),
            ),
            patch.object(QMessageBox, "information"),
        ):
            d.files.all_action.trigger()
        self.assertEqual(len(read_file(self.path)[2].items), 1)

    def test_bilingual_documentation(self):
        """ES: Comprueba los dos README y la documentación bilingüe de cada función.
        EN: Check both READMEs and bilingual documentation for every function.
        """
        for name in ("README.md", "README.en.md"):
            self.assertIn(__version__, (ROOT / name).read_text("utf-8"))
        for folder in ("mira_cursor", "tools", "tests"):
            for path in (ROOT / folder).glob("*.py"):
                for node in ast.walk(ast.parse(path.read_text("utf-8-sig"))):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        doc = ast.get_docstring(node) or ""
                        self.assertRegex(doc, r"^ES: .+\nEN: .+", f"{path.name} · {node.name}")
