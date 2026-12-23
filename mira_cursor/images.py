"""ES: Importación de imágenes PNG estáticas sin guardar rutas en las preferencias.
EN: Import static PNG images without storing file paths in preferences.
"""

import base64
import struct
import zlib
from dataclasses import replace

from .qt import QBuffer, QImage, QIODevice, Qt

MAX_BYTES = 2 * 1024 * 1024
MAX_SIDE = 1024
THUMB = 128
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _pixels_only(raw):
    # ES: Comprobamos el tamaño antes de reservar memoria y conservamos la transparencia.
    # EN: Check size before allocating memory and preserve transparency.
    """ES: Valida la estructura y los controles de integridad del PNG antes de pasarlo a Qt.
    EN: Validate the PNG structure and integrity checks before passing it to Qt.
    """
    if len(raw) > MAX_BYTES or not raw.startswith(SIGNATURE):
        raise ValueError("PNG")
    clean = bytearray(SIGNATURE)
    offset = len(SIGNATURE)
    seen_data = False
    for index in range(4096):
        if offset + 12 > len(raw):
            break
        length, tag = struct.unpack_from(">I4s", raw, offset)
        end = offset + 12 + length
        if end > len(raw):
            break
        crc = struct.unpack_from(">I", raw, end - 4)[0]
        if crc != zlib.crc32(raw[offset + 4 : end - 4]):
            raise ValueError("CRC")
        if index == 0:
            if tag != b"IHDR" or length != 13:
                raise ValueError("IHDR")
            w, h = struct.unpack_from(">II", raw, offset + 8)
            if not (1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE):
                raise ValueError("size")
        elif tag in (b"IHDR", b"acTL", b"fcTL", b"fdAT"):
            raise ValueError("static PNG required")
        if tag in (b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"):
            clean.extend(raw[offset:end])
        elif not tag[0] & 32:
            raise ValueError("unknown critical chunk")
        if tag == b"IDAT":
            seen_data = True
        if tag == b"IEND" and not length and end == len(raw) and seen_data:
            return bytes(clean)
        offset = end
    raise ValueError("incomplete PNG")


def decode(raw):
    """ES: Reduce la imagen y descarta los archivos que no dejan píxeles visibles.
    EN: Scale down the image and reject files with no visible pixels left.
    """
    image = QImage.fromData(_pixels_only(raw), "PNG")
    if image.isNull():
        raise ValueError("decode")
    if max(image.width(), image.height()) > THUMB:
        image = image.scaled(
            THUMB,
            THUMB,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    if max(image.constBits().asstring(image.sizeInBytes())[3::4], default=0) < 64:
        raise ValueError("transparent")
    return image


def import_png(path):
    """ES: Lee un archivo con límite de tamaño y prepara una copia para las preferencias.
    EN: Read a file within the size limit and prepare a copy for preferences.
    """
    with open(path, "rb") as stream:
        image = decode(stream.read(MAX_BYTES + 1))
    buffer = QBuffer()
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, "PNG"):
        raise ValueError("encode")
    return base64.b64encode(bytes(buffer.data())).decode("ascii"), image


def restore_image(settings):
    """ES: Recupera el PNG guardado o la cruz personalizada si la miniatura se dañó.
    EN: Restore the saved PNG or the custom cross if the thumbnail is damaged.
    """
    if settings.png:
        try:
            return settings, decode(base64.b64decode(settings.png, validate=True))
        except ValueError:
            pass
    if settings.style == "png":
        settings = settings.reset_style().switch("cross")
    return replace(settings, png=""), None
