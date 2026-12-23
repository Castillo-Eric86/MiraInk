"""ES: Ensayos de recuperación, escrituras interrumpidas y cambios entre instancias.
EN: Test recovery, interrupted writes and changes across instances.
"""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from mira_cursor import storage
from mira_cursor.images import import_png
from mira_cursor.presets import Library
from mira_cursor.qt import QLockFile
from mira_cursor.settings import Settings
from mira_cursor.storage import PreferenceError, Storage, decode, encode


class StorageTests(unittest.TestCase):
    def setUp(self):
        """ES: Prepara una carpeta aislada y dos generaciones distintas de preferencias.
        EN: Prepare an isolated folder and two different generations of preferences.
        """
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "Prueba con tildes áé"
        self.initial = Settings(size=21, width=1, color="#FF479B", gap=4)
        self.edited = replace(self.initial, size=31)
        self.library = Library()
        first = self.library.create("Lápiz fino", self.initial)
        self.library.assign(("Básico", "basic.kpp"), first)
        self.store = Storage(self.folder)
        self.store.load(self.initial, Library())

    def reopen(self):
        """ES: Reabre los archivos sin reutilizar ninguna referencia de la sesión anterior.
        EN: Reopen files without reusing references from the previous session.
        """
        return Storage(self.folder).load(Settings(), Library())

    def test_legacy_fallback_no_write_on_open(self):
        """ES: La migración conserva las preferencias previas y no escribe al iniciar.
        EN: Preserve previous preferences during migration and avoid writing at startup.
        """
        self.assertEqual(self.store.load(self.initial, Library()), (self.initial, Library()))
        self.assertFalse(self.folder.exists())

    def test_full_roundtrip(self):
        """ES: Recupera perfiles en distinto orden, una imagen, nombres, accesos y vínculos.
        EN: Recover profiles in different orders, an image, names, slots and assignments.
        """
        cfg = replace(self.initial.switch("star"), count=9).switch("ring")
        cfg = replace(cfg, segments=7).switch("diamond")
        png, _ = import_png(Path(__file__).resolve().parents[1] / "mira_cursor/examples/Pixel.png")
        second = self.library.create("Imagen", Settings(style="png", png=png, hot_x=25))
        self.library.set_slot(second, 10)
        self.store.save(cfg, self.library)
        self.assertEqual(self.reopen(), (cfg, self.library))
        self.assertEqual(decode(self.store.backup.read_bytes()), (self.initial, Library()))

    def test_no_change_preserves_history(self):
        """ES: Guardar dos veces sin editar no reemplaza la copia anterior.
        EN: Keep the previous backup when saving twice without editing.
        """
        self.store.save(self.edited, self.library)
        previous = self.store.backup.read_bytes()
        self.store.save(self.edited, self.library)
        self.assertEqual(self.store.backup.read_bytes(), previous)

    def test_restore_and_keep_corrupt_file(self):
        """ES: El respaldo válido permite volver a guardar sin eliminar el archivo dañado.
        EN: Use a valid backup to save again without deleting the damaged file.
        """
        self.store.save(self.edited, self.library)
        self.store.save(Settings(size=83), Library())
        self.store.main.write_bytes(b'{"truncado":')
        recovery = Storage(self.folder)
        self.assertEqual(recovery.load(Settings(), Library()), (self.edited, self.library))
        self.assertTrue(recovery.recovered)
        recovery.save(self.edited, self.library)
        self.assertEqual(
            next(self.folder.glob("config.damaged-*.json")).read_bytes(), b'{"truncado":'
        )
        self.assertEqual(self.reopen(), (self.edited, self.library))

    def test_deleted_main_recovers(self):
        """ES: Si desaparece el archivo principal, se carga el anterior.
        EN: Load the previous file if the main one disappears.
        """
        self.store.save(self.edited, self.library)
        self.store.main.unlink()
        self.assertEqual(self.reopen(), (self.initial, Library()))

    def test_two_damaged_files_are_protected(self):
        """ES: No permite sobrescribir archivos si ninguna de las copias se puede interpretar.
        EN: Prevent overwriting files when neither copy can be read.
        """
        self.store.save(self.edited, self.library)
        self.store.main.write_bytes(b"bad")
        self.store.backup.write_bytes(b"also bad")
        self.store.load(self.initial, Library())
        with self.assertRaisesRegex(PreferenceError, "blocked"):
            self.store.save(self.edited, self.library)
        self.assertEqual(self.store.main.read_bytes(), b"bad")
        self.assertEqual(self.store.backup.read_bytes(), b"also bad")

    def test_checksum_detects_modified_payload(self):
        """ES: Detecta una modificación que sigue siendo JSON sintácticamente válido.
        EN: Detect a change that still produces syntactically valid JSON.
        """
        data = json.loads(encode(self.initial, Library()))
        data["data"]["general"] = self.edited.dump()
        with self.assertRaisesRegex(ValueError, "checksum"):
            decode(json.dumps(data).encode())

    def test_unreadable_peer_does_not_hide_valid_copy(self):
        """ES: Si una copia es inaccesible, permite usar la otra sin sobrescribir ninguna.
        EN: Use the accessible copy without overwriting either file if the other is inaccessible.
        """
        self.store.save(self.edited, self.library)
        for invalid, expected in (
            (self.store.backup, (self.edited, self.library)),
            (self.store.main, (self.initial, Library())),
        ):
            with self.subTest(invalid=invalid):
                valid = self.store.main if invalid == self.store.backup else self.store.backup
                reads = [valid.read_bytes(), PermissionError()]
                if invalid == self.store.main:
                    reads.reverse()
                with patch.object(storage, "_read", side_effect=reads):
                    restored = self.store.load(Settings(), Library())
                self.assertEqual(restored, expected)
                self.assertTrue(self.store.blocked)
                with self.assertRaisesRegex(PreferenceError, "blocked"):
                    self.store.save(Settings(), Library())
                self.assertEqual(self.reopen(), (self.edited, self.library))

    def test_unreadable_only_file_does_not_start_migration(self):
        """ES: Una denegación de acceso no se interpreta como una primera instalación.
        EN: Distinguish denied access from a first installation.
        """
        with patch.object(storage, "_read", side_effect=[PermissionError(), None]):
            self.store.load(self.initial, Library())
        self.assertTrue(self.store.blocked)
        with self.assertRaisesRegex(PreferenceError, "blocked"):
            self.store.save(Settings(), Library())
        self.assertFalse(self.folder.exists())

    def test_truncated_files_never_apply_partial_changes(self):
        """ES: Recorta el archivo en distintos puntos y comprueba la recuperación del conjunto.
        EN: Truncate the file at different offsets and check recovery of the whole collection.
        """
        self.store.save(self.edited, self.library)
        raw = self.store.main.read_bytes()
        for size in range(0, len(raw), max(1, len(raw) // 40)):
            with self.subTest(size=size):
                self.store.main.write_bytes(raw[:size])
                self.assertEqual(self.reopen(), (self.initial, Library()))

    def test_corrupt_data(self):
        """ES: Prueba entradas vacías, versiones incompatibles y estructuras corruptas.
        EN: Test empty input, incompatible versions and corrupt structures.
        """
        for raw in [
            b"",
            b"[]",
            b"null",
            b"\xff",
            b'{"version": 2}',
            b'{"version":1,"data":[]}',
            b'{"version":1,"data":{"general":7}}',
        ]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                decode(raw)

    def test_ambiguous_data(self):
        """ES: Impide que una versión booleana o duplicada pase como versión uno.
        EN: Reject boolean or duplicate version fields masquerading as version one.
        """
        raw = encode(self.initial, self.library)
        for version in (b"true", b'2, "version": 1'):
            changed = raw.replace(b'"version": 1', b'"version": ' + version)
            with self.assertRaises(ValueError):
                decode(changed)

    def test_newer_main_prevents_rollback(self):
        """ES: Un respaldo legible no autoriza reemplazar datos de una versión futura.
        EN: A readable backup does not allow replacing data from a future version.
        """
        self.store.save(self.edited, self.library)
        newer = b'{"version": 2, "data": {}}'
        self.store.main.write_bytes(newer)
        self.assertEqual(self.store.load(Settings(), Library()), (self.initial, Library()))
        self.assertTrue(self.store.blocked)
        with self.assertRaisesRegex(PreferenceError, "blocked"):
            self.store.save(self.initial, Library())
        self.assertEqual(self.store.main.read_bytes(), newer)

    def test_first_save_interrupted(self):
        """ES: Una falla en la primera escritura nunca activa el borrador sin confirmar.
        EN: Ensure a failed first write never activates an unconfirmed draft.
        """
        real = storage._write

        def interrupt(path, data):
            """ES: Permite el respaldo y simula un disco lleno al escribir el archivo principal.
            EN: Allow the backup and simulate a full disk when writing the main file.
            """
            if path == self.store.main:
                raise OSError("full")
            real(path, data)

        with patch.object(storage, "_write", side_effect=interrupt), self.assertRaises(OSError):
            self.store.save(self.edited, self.library)
        self.assertEqual(self.reopen(), (self.initial, Library()))
        self.store.save(self.edited, self.library)
        self.assertEqual(self.reopen(), (self.edited, self.library))

    def test_interrupted_update_can_retry(self):
        """ES: El archivo confirmado sigue intacto si falla la siguiente actualización.
        EN: Keep the committed file intact if the next update fails.
        """
        self.store.save(self.edited, self.library)
        original = self.store.main.read_bytes()
        real = storage._write

        def interrupt(path, data):
            """ES: Interrumpe la escritura después de actualizar el respaldo.
            EN: Interrupt writing after updating the backup.
            """
            if path == self.store.main:
                raise OSError("full")
            real(path, data)

        with patch.object(storage, "_write", side_effect=interrupt), self.assertRaises(OSError):
            self.store.save(Settings(), Library())
        self.assertEqual(self.store.main.read_bytes(), original)
        self.assertEqual(self.reopen(), (self.edited, self.library))
        self.store.save(Settings(), Library())
        self.assertEqual(self.reopen(), (Settings(), Library()))

    def test_short_write_cancels_commit(self):
        """ES: Cancela la operación de Qt si se escriben menos bytes de los solicitados.
        EN: Cancel the Qt operation when fewer bytes than requested are written.
        """
        with patch.object(storage, "QSaveFile") as writer:
            output = writer.return_value
            output.write.return_value = 2
            with self.assertRaisesRegex(PreferenceError, "write"):
                storage._write(self.store.main, b"partial")
            output.cancelWriting.assert_called_once()
            output.commit.assert_not_called()
            output.setDirectWriteFallback.assert_called_once_with(False)

    def test_concurrent_changes(self):
        """ES: Una segunda instancia con datos viejos no puede pisar los cambios de la primera.
        EN: Prevent a second instance with stale data from overwriting the first instance's changes.
        """
        second = Storage(self.folder)
        second.load(Settings(), Library())
        self.store.save(self.edited, self.library)
        with self.assertRaisesRegex(PreferenceError, "changed"):
            second.save(Settings(), Library())
        self.assertEqual(self.reopen(), (self.edited, self.library))

    def test_busy_directory(self):
        """ES: No bloquea la interfaz cuando otra instancia está escribiendo.
        EN: Keep the interface responsive while another instance writes.
        """
        self.store.save(self.edited, self.library)
        lock = QLockFile(str(self.folder / "config.lock"))
        self.assertTrue(lock.tryLock(0))
        try:
            with self.assertRaisesRegex(PreferenceError, "busy"):
                self.store.save(Settings(), Library())
        finally:
            lock.unlock()
        self.assertEqual(self.reopen(), (self.edited, self.library))

    def test_invalid_and_excessive_sizes(self):
        """ES: Rechaza un tamaño inválido o una colección demasiado grande sin tocar los archivos.
        EN: Reject invalid sizes or an oversized collection without touching the files.
        """
        self.store.save(self.edited, self.library)
        with self.assertRaisesRegex(PreferenceError, "invalid"):
            self.store.save(Settings(size=987), self.library)
        with (
            patch.object(storage, "MAX_BYTES", 100),
            self.assertRaisesRegex(PreferenceError, "size"),
        ):
            self.store.save(self.initial, Library())
        self.assertEqual(self.reopen(), (self.edited, self.library))
