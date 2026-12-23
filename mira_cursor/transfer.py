"""ES: Archivos portátiles para compartir miras y trasladar la colección completa.
EN: Portable files for sharing cursors and transferring the full collection.
"""

import base64
import json
import struct
from dataclasses import replace
from pathlib import Path

from . import storage
from .images import THUMB, decode
from .presets import Library, Preset
from .settings import Settings

SHARE = "share"
BACKUP = "backup"
FORMAT = "mira-cursor"
SCHEMA = 1


def visible(settings):
    """ES: Copia sólo el diseño elegido y excluye miniaturas y ajustes de otras formas.
    EN: Copy only the selected design and exclude other shapes' thumbnails and settings.
    """
    return replace(
        settings, enabled=True, profiles={}, png=settings.png if settings.style == "png" else ""
    )


def share_library(presets):
    """ES: Numera las miras desde uno sin transferir vínculos ni accesos personales.
    EN: Number cursors from one without transferring personal assignments or slots.
    """
    public = Library()
    for number, preset in enumerate(presets, 1):
        public.items[number] = Preset(preset.name, visible(preset.settings))
        public.last_id = number
    return public


def validate_images(general, library):
    """ES: Comprueba cada miniatura antes de aceptar el archivo, incluso si la imagen está oculta.
    EN: Check every thumbnail before accepting the file, including hidden images.
    """
    for cfg in (general, *(p.settings for p in library.items.values())):
        if not cfg.png:
            if cfg.style == "png":
                raise ValueError("missing png")
            continue
        raw = base64.b64decode(cfg.png, validate=True)
        if len(raw) < 24 or max(struct.unpack_from(">II", raw, 16)) > THUMB:
            raise ValueError("thumbnail")
        decode(raw)


def unpack(raw):
    """ES: Verifica formato, integridad, contenido y tamaño antes de devolver un borrador.
    EN: Verify format, integrity, contents and size before returning a draft.
    """
    if len(raw) > storage.MAX_BYTES:
        raise storage.PreferenceError("size")
    if not raw.lstrip().startswith(b"{"):
        raise ValueError("format")
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=storage.unique_fields)
    if not isinstance(doc, dict) or set(doc) != {"format", "version", "type", "data", "sha256"}:
        raise ValueError("format")
    kind = doc["type"]
    if doc["format"] != FORMAT or kind not in (SHARE, BACKUP):
        raise ValueError("format")
    if type(doc["version"]) is not int or doc["version"] != SCHEMA:
        raise ValueError("version")
    data = doc["data"]
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError("records")
    if doc.pop("sha256") != storage._checksum(doc):
        raise ValueError("checksum")
    general, library = storage.restore_payload(data)
    if kind == SHARE and (
        general != Settings()
        or not library.items
        or library != share_library(library.items.values())
    ):
        raise ValueError("private fields")
    if any("/" in filename or "\\" in filename for _, filename in library.links):
        raise ValueError("filename")
    validate_images(general, library)
    return kind, general, library


def pack(kind, general, library):
    """ES: Prepara un archivo autocontenido y comprueba que se pueda volver a abrir.
    EN: Prepare a self-contained file and check that it can be reopened.
    """
    if kind == SHARE:
        general = Settings()
        library = share_library(library.items.values())
    doc = {
        "format": FORMAT,
        "version": SCHEMA,
        "type": kind,
        "data": storage._payload(general, library),
    }
    doc["sha256"] = storage._checksum(doc)
    raw = json.dumps(doc, indent=2).encode("utf-8")
    unpack(raw)
    return raw


def merge(general, current, incoming):
    """ES: Agrega copias con nombres únicos y conserva los accesos y vínculos actuales.
    EN: Add uniquely named copies while keeping existing slots and assignments.
    """
    if not incoming.items:
        raise ValueError("empty")
    combined = current.draft()
    names = {item.name.casefold() for item in current.items.values()}
    first = combined.last_id + 1
    for preset in incoming.items.values():
        name = preset.name
        suffix = 2
        while name.casefold() in names:
            ending = f" ({suffix})"
            name = preset.name[: 60 - len(ending)].rstrip() + ending
            suffix += 1
        names.add(name.casefold())
        combined.last_id += 1
        combined.items[combined.last_id] = Preset(name, visible(preset.settings))
    # ES: Verificamos el tamaño final antes de reemplazar la copia de trabajo del panel.
    # EN: Check the final size before replacing the panel's working copy.
    storage.decode(storage.encode(general, combined))
    return combined, first


def read_file(path):
    """ES: Lee un archivo local con un límite de tamaño y sin extraer recursos al disco.
    EN: Read a size-limited local file without extracting resources to disk.
    """
    path = Path(path)
    if not path.is_file():
        raise OSError("file")
    raw = storage._read(path)
    if raw is None:
        raise OSError("file")
    return unpack(raw)


def export_file(path, kind, general, library):
    """ES: Escribe de forma atómica y evita reemplazar archivos con otras extensiones.
    EN: Write atomically and avoid replacing files with other extensions.
    """
    path = Path(path)
    if (
        path.suffix.lower() != ".mira"
        or path.is_symlink()
        or (path.exists() and not path.is_file())
    ):
        raise OSError("destination")
    storage._write(path, pack(kind, general, library))
