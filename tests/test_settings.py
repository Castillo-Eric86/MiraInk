import json
import unittest
from dataclasses import replace

from mira_cursor.images import restore_image
from mira_cursor.settings import STYLES, Settings


class SettingsTests(unittest.TestCase):
    def test_round_trip(self):
        """ES: Comprueba que guardar y volver a leer los ajustes no altere sus valores.
        EN: Check that saving and reloading settings leaves their values unchanged.
        """
        cfg = Settings(enabled=False, style="diamond", gap=17, color="#0c00FF", dot=True)
        self.assertEqual(cfg, Settings.load(cfg.dump()))

    def test_malformed(self):
        """ES: Verifica que las preferencias ilegibles no impidan iniciar el complemento.
        EN: Verify that unreadable preferences do not prevent plugin startup.
        """
        for raw in (None, "", "{", "null", "[]", "[" * 1500, "x" * 110001):
            with self.subTest(raw=str(raw)[:15]):
                self.assertEqual(Settings.load(raw), Settings())

    def test_repair_fields_independently(self):
        """ES: Revisa que se conserven los campos sanos al corregir datos inválidos.
        EN: Keep valid fields when correcting invalid data.
        """
        malformed = dict(
            size=1000,
            width=True,
            color="#000",
            opacity=-2,
            enabled="false",
            style=[],
            png={"path": "img.png"},
            dot=True,
            gap=0,
            other=42,
        )
        self.assertEqual(
            Settings.load(json.dumps(malformed)), Settings(size=95, opacity=25, gap=0, dot=True)
        )

    def test_broken_image_does_not_block_startup(self):
        """ES: Simula miniaturas dañadas en las preferencias de arranque.
        EN: Simulate damaged thumbnails in startup preferences.
        """
        for png in ("", "☃", "bad!", "YmFk"):
            cfg, image = restore_image(Settings(style="png", png=png, enabled=False))
            self.assertIsNone(image)
            self.assertEqual(cfg, Settings(enabled=False))

    def test_cycle_only_available_styles(self):
        """ES: Recorre los diseños y verifica que Imagen se omita si no hay un archivo cargado.
        EN: Cycle through designs and skip Image when no file is loaded.
        """
        for png, choices in (("", STYLES[:-1]), ("data", STYLES)):
            start = Settings(png=png)
            cfg = start
            for choice in choices:
                self.assertEqual(cfg, replace(start, style=choice))
                cfg = cfg.next_style()
            self.assertEqual(cfg, start)
