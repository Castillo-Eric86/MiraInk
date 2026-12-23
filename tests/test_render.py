import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from mira_cursor.images import MAX_BYTES, SIGNATURE, decode, import_png, restore_image
from mira_cursor.qt import QColor, QImage, QPoint, Qt
from mira_cursor.render import CursorCache, make_cursor, render
from mira_cursor.settings import STYLES, Settings


def chunk(tag, data):
    """ES: Arma un bloque PNG con un control de integridad válido para las pruebas.
    EN: Build a PNG chunk with a valid checksum for testing.
    """
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


def alpha(image):
    """ES: Extrae el canal de transparencia de la imagen resultante.
    EN: Extract the alpha channel of the resulting image.
    """
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    return rgba.constBits().asstring(rgba.sizeInBytes())[3::4]


class RenderTests(unittest.TestCase):
    def test_cache_limit_and_reuse(self):
        """ES: Conserva las miras de uso reciente y renueva el cursor si se editó el diseño.
        EN: Keep frequently used cursors and rebuild a cursor after a design edit.
        """
        cache = CursorCache()
        cfg = Settings()
        first = cache.get(1, cfg)
        self.assertIsNotNone(first)
        for number in range(2, 3 * cache.LIMIT):
            cache.get(number, cfg)
            self.assertIs(cache.get(1, cfg), first)
        self.assertEqual(len(cache.entries), cache.LIMIT)
        self.assertNotIn(2, cache.entries)
        self.assertIsNot(cache.get(1, Settings(color="#001122")), first)

    def test_renderer_failure_releases_painter_and_retries(self):
        """ES: Un fallo libera el pintor, devuelve el control a Krita y permite reintentar.
        EN: A failure ends painting, returns control to Krita and allows a retry.
        """
        cache = CursorCache()
        with patch("mira_cursor.render._reticle", side_effect=RuntimeError("paint")) as draw:
            self.assertIsNone(cache.get(1, Settings()))
            self.assertFalse(draw.call_args.args[0].isActive())
        self.assertIsNotNone(cache.get(1, Settings()))

    def test_extremes_are_visible_and_centered(self):
        """ES: Prueba cada forma con combinaciones de tamaño, grosor y abertura extremos.
        EN: Test each shape with extreme combinations of size, thickness and gap.
        """
        for style in STYLES[:-1]:
            for size, width, gap in ((17, 7, 18), (40, 3, 5), (95, 1, 0)):
                cfg = Settings(style=style, size=size, width=width, gap=gap)
                image, tip = render(cfg)
                self.assertGreater(max(alpha(image)), 150)
                self.assertEqual(tip, QPoint(size // 2, size // 2))
                self.assertEqual(image.width(), size | 1)
                self.assertEqual(make_cursor((image, tip)).hotSpot(), tip)

    def test_center_and_opacity(self):
        """ES: Verifica que la cruz deje libre el centro y que el punto respete la opacidad.
        EN: Verify that the cross leaves its center clear and the dot respects opacity.
        """
        image, tip = render(Settings())
        self.assertEqual(image.pixelColor(tip).alpha(), 0)
        image, tip = render(Settings(dot=True, opacity=50))
        self.assertIn(image.pixelColor(tip).alpha(), (127, 128))
        self.assertLessEqual(max(alpha(image)), 128)

    def test_rectangular_image_tip_never_lands_in_padding(self):
        """ES: Comprueba que la punta se calcule dentro de la imagen aunque tenga márgenes.
        EN: Check that the hotspot stays inside the image even with margins.
        """
        src = QImage(40, 20, QImage.Format.Format_ARGB32)
        src.fill(Qt.GlobalColor.red)
        cfg = Settings(style="png", hot_x=100, hot_y=0)
        image, tip = render(cfg, src)
        self.assertEqual(tip, QPoint(40, 10))
        self.assertEqual(image.pixelColor(tip), QColor(Qt.GlobalColor.red))
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)

    def test_missing_or_vanishing_picture_gets_cross(self):
        """ES: Revisa que una imagen sin contenido visible active la cruz de respaldo.
        EN: Check that an image with no visible content triggers the fallback cross.
        """
        empty = QImage(128, 128, QImage.Format.Format_ARGB32)
        empty.fill(Qt.GlobalColor.transparent)
        for src in (None, QImage(), empty):
            self.assertEqual(render(Settings(style="png"), src), render(Settings()))


class ImageTests(unittest.TestCase):
    def setUp(self):
        """ES: Crea un PNG temporal de proporciones conocidas para probar la importación.
        EN: Create a temporary PNG with known proportions for import testing.
        """
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "punta.png"
        self.src = QImage(512, 256, QImage.Format.Format_ARGB32)
        self.src.fill(Qt.GlobalColor.magenta)
        self.assertTrue(self.src.save(str(self.path)))
        self.raw = self.path.read_bytes()

    def test_thumbnail_is_independent_of_the_source_file(self):
        """ES: Comprueba que la miniatura siga disponible después de borrar el archivo original.
        EN: Keep the thumbnail available after deleting the original file.
        """
        encoded, pic = import_png(self.path)
        self.path.unlink()
        cfg, restored = restore_image(Settings(style="png", png=encoded))
        self.assertEqual((pic.width(), pic.height()), (128, 64))
        self.assertEqual(restored, pic)
        self.assertEqual(cfg.style, "png")

    def test_rejects_non_png_truncation_crc_animation_and_oversized_data(self):
        """ES: Ensaya archivos incompletos, corruptos, animados o demasiado grandes.
        EN: Test incomplete, corrupt, animated and oversized files.
        """
        header = chunk(b"IHDR", struct.pack(">IIBBBBB", 1025, 1, 8, 6, 0, 0, 0))
        for data in (
            b"GIF89a",
            b"<svg/>",
            self.raw[:-1],
            self.raw + b"extra",
            self.raw[:-3] + b"123",
            SIGNATURE + header + self.raw[33:],
            self.raw[:33] + chunk(b"acTL", b"0" * 8) + self.raw[33:],
            SIGNATURE + b"0" * MAX_BYTES,
        ):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                decode(data)

    def test_no_compressed_metadata_reaches_decoder(self):
        """ES: Verifica que se descarte el texto comprimido antes de decodificar los píxeles.
        EN: Check that compressed text is discarded before decoding pixels.
        """
        raw = self.raw[:33] + chunk(b"zTXt", b"tag\0\0broken") + self.raw[33:]
        self.assertEqual(decode(self.raw), decode(raw))

    def test_invisible_is_rejected(self):
        """ES: Descarta un PNG totalmente transparente.
        EN: Reject a fully transparent PNG.
        """
        self.src.fill(Qt.GlobalColor.transparent)
        self.src.save(str(self.path))
        with self.assertRaises(ValueError):
            import_png(self.path)
