"""ES: Guardado local de todas las preferencias en una sola operación reemplazable.
EN: Save all local preferences in a single atomic replacement.
"""

import hashlib
import json
import time
from pathlib import Path

from .presets import Library
from .qt import QIODevice, QLockFile, QSaveFile
from .settings import Settings

MAX_BYTES = 32 * 1024 * 1024


class PreferenceError(OSError):
    """ES: Informa un problema de almacenamiento sin cerrar el panel de edición.
    EN: Report a storage problem without closing the editor.
    """


class NewerFormat(ValueError):
    """ES: Las preferencias más nuevas se conservan en modo de sólo lectura.
    EN: Preserve newer preferences in read-only mode.
    """


class _Records:
    """ES: Agrupa los registros de Krita en memoria para validarlos antes de escribirlos.
    EN: Collect Krita records in memory to validate them before writing.
    """

    def __init__(self, data):
        """ES: Conserva los datos del grupo exclusivo de MiraInk.
        EN: Keep the data for MiraInk's own group.
        """
        self.data = data

    def readSetting(self, group, key, default):
        """ES: Devuelve un registro con la misma interfaz que usa la migración desde Krita.
        EN: Return a record using the same interface as migration from Krita.
        """
        return self.data.get(key, default)

    def writeSetting(self, group, key, value):
        """ES: Modifica el borrador en memoria sin tocar la configuración de Krita.
        EN: Modify the in-memory draft without touching Krita's settings.
        """
        self.data[key] = value


def _payload(general, library):
    """ES: Reúne la configuración general, los diseños y los vínculos sin duplicar imágenes.
    EN: Combine general settings, designs and links without duplicating images.
    """
    data = {"general": general.dump()}
    library.save(_Records(data), Library())
    return data


def _checksum(data):
    """ES: Calcula una suma para detectar escrituras parciales y cambios accidentales.
    EN: Compute a checksum to detect partial writes and accidental changes.
    """
    raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def encode(general, library):
    """ES: Crea un archivo autocontenido y rechaza datos que no se podrían volver a leer.
    EN: Create a self-contained file and reject data that cannot be read back.
    """
    data = _payload(general, library)
    document = {"version": 1, "data": data, "sha256": _checksum(data)}
    raw = json.dumps(document, indent=2).encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise PreferenceError("size")
    return raw


def unique_fields(pairs):
    """ES: Rechaza campos repetidos para que la lectura de un archivo sea inequívoca.
    EN: Reject duplicate fields to ensure unambiguous file parsing.
    """
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def decode(raw):
    """ES: Comprueba la integridad del conjunto antes de aplicar cualquier configuración.
    EN: Verify the collection's integrity before applying any configuration.
    """
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(doc, dict) or type(doc.get("version")) is not int:
        raise ValueError("version")
    if doc["version"] > 1:
        raise NewerFormat("version")
    if doc["version"] != 1:
        raise ValueError("version")
    data = doc.get("data")
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError("records")
    if doc.get("sha256") != _checksum(data):
        raise ValueError("checksum")
    return restore_payload(data)


def restore_payload(data):
    """ES: Reconstruye todos los datos y rechaza cambios silenciosos de la validación.
    EN: Reconstruct all data and reject silent changes made during validation.
    """
    general = Settings.load(data.get("general"))
    library = Library.load(_Records(data))
    if _payload(general, library) != data:
        raise ValueError("incomplete")
    return general, library


def _read(path):
    """ES: Distingue un archivo inexistente de uno inaccesible o demasiado grande.
    EN: Distinguish a missing file from one that is inaccessible or too large.
    """
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(data) > MAX_BYTES:
        raise PreferenceError("size")
    return data


def _write(path, data):
    """ES: Reemplaza el archivo sólo cuando Qt pudo escribir el contenido completo.
    EN: Replace the file only after Qt has written its entire contents.
    """
    output = QSaveFile(str(path))
    output.setDirectWriteFallback(False)
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise PreferenceError("open")
    if output.write(data) != len(data):
        output.cancelWriting()
        raise PreferenceError("write")
    if not output.commit():
        raise PreferenceError("commit")


class Storage:
    """ES: Conserva dos generaciones válidas y evita pisar cambios de otra instancia.
    EN: Keep two valid generations and avoid overwriting another instance's changes.
    """

    def __init__(self, directory):
        """ES: Separa las preferencias de la carpeta que el importador reemplaza al actualizar.
        EN: Keep preferences outside the directory replaced by the plugin importer.
        """
        self.directory = Path(directory)
        self.main = self.directory / "config.json"
        self.backup = self.directory / "config.previous.json"
        self.recovered = False
        self.blocked = True
        self.previous = None
        self.revision = None

    def _read_pair(self):
        """ES: Lee los archivos como una unidad para detectar ediciones simultáneas.
        EN: Read both files as a unit to detect concurrent edits.
        """
        return _read(self.main), _read(self.backup)

    def load(self, general, library):
        """ES: Prefiere la última versión íntegra y conserva los datos viejos si falta el archivo.
        EN: Prefer the latest intact version and keep legacy settings if the file is missing.
        """
        self.blocked = True
        self.recovered = False
        self.previous = None
        records = []
        inaccessible = False
        for path in (self.main, self.backup):
            try:
                records.append(_read(path))
            except OSError:
                # ES: Una copia puede seguir siendo útil. Si no se pudo verificar la otra,
                # queda prohibido reemplazar cualquiera de las dos en esta sesión.
                # EN: One copy may still be useful. If the other could not be verified,
                #     neither file may be replaced during this session.
                inaccessible = True
                records.append(None)
        self.revision = tuple(records)
        if self.revision == (None, None):
            if inaccessible:
                return general, library
            # ES: Antes de la primera confirmación, el respaldo debe reflejar el estado
            # importado. Una escritura fallida no puede activar el borrador al reiniciar.
            # EN: Before the first commit, the backup must reflect the imported state.
            #     A failed write must never activate the draft on restart.
            try:
                self.previous = encode(general, library)
            except (OSError, ValueError, RecursionError, TypeError):
                return general, library
            self.blocked = False
            return general, library
        for i, raw in enumerate(self.revision):
            if raw is None:
                continue
            try:
                restored = decode(raw)
            except NewerFormat:
                # ES: Aunque podamos leer el respaldo, no pisamos un formato más nuevo.
                # EN: Even with a readable backup, never overwrite a newer format.
                inaccessible = True
                continue
            except (ValueError, RecursionError, TypeError):
                continue
            self.recovered = bool(i)
            self.previous = raw
            self.blocked = inaccessible
            return restored
        # ES: Si fallan ambas copias, no se sobrescriben con los valores iniciales.
        # EN: If both copies fail, keep the originals instead of writing defaults.
        return general, library

    def save(self, general, library):
        """ES: Verifica el borrador, protege la versión anterior y confirma el archivo nuevo.
        EN: Check the draft, protect the previous version and commit the new file.
        """
        if self.blocked:
            raise PreferenceError("blocked")
        try:
            raw = encode(general, library)
            decode(raw)
        except (ValueError, RecursionError, TypeError) as exc:
            raise PreferenceError("invalid") from exc
        self.directory.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.directory / "config.lock"))
        if not lock.tryLock(0):
            raise PreferenceError("busy")
        try:
            current = self._read_pair()
            if current != self.revision:
                raise PreferenceError("changed")
            if current[0] == raw and not self.recovered:
                return
            if self.recovered and current[0] is not None:
                damaged = self.directory / f"config.damaged-{time.time_ns()}.json"
                _write(damaged, current[0])
            previous = self.previous
            if current[1] != previous:
                _write(self.backup, previous)
                # ES: La copia puede haberse actualizado aunque falle el reemplazo final.
                # EN: The backup may have changed even if final replacement failed.
                self.revision = (current[0], previous)
            _write(self.main, raw)
            self.revision = (raw, previous)
            self.previous = raw
            self.recovered = False
        finally:
            lock.unlock()
