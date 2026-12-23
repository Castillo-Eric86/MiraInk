"""ES: Pruebas de colores, edición de diseños, almacenamiento y dibujo.
EN: Tests for colors, design editing, storage and rendering.
"""

import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from mira_cursor.dialog import SettingsDialog
from mira_cursor.images import restore_image
from mira_cursor.qt import QColor, QDialog, QMessageBox, QPoint, sip
from mira_cursor.render import render
from mira_cursor.settings import PALETTE, STYLES, Settings, parse_color
from tests import app
from tests.test_render import alpha


class ColorTests(unittest.TestCase):
    def test_hex(self):
        """ES: Admite códigos con o sin numeral y las dos longitudes habituales.
        EN: Accept both common code lengths with or without a leading hash.
        """
        for source, expected in [
            ("fff", "#FFFFFF"),
            (" #0cF ", "#00CCFF"),
            ("abcDEF", "#ABCDEF"),
            ("#FF479B", "#FF479B"),
        ]:
            with self.subTest(source=source):
                self.assertEqual(parse_color(source), expected)

    def test_rgb(self):
        """ES: Valida los extremos de RGB y los espacios al copiar colores de otra aplicación.
        EN: Check RGB limits and whitespace when copying colors from another application.
        """
        for source, expected in [
            ("0,0,0", "#000000"),
            ("RGB(255, 71, 155)", "#FF479B"),
            ("  005, 0 ,255  ", "#0500FF"),
            ("rgb( 255, 255, 255 )", "#FFFFFF"),
        ]:
            with self.subTest(source=source):
                self.assertEqual(parse_color(source), expected)

    def test_bad_input(self):
        """ES: Rechaza códigos ambiguos, incompletos y valores fuera de los canales RGB.
        EN: Reject ambiguous or incomplete codes and out-of-range RGB channels.
        """
        for source in (
            None,
            {},
            1,
            "",
            "#",
            "##123",
            "#1D3A",
            "#0022FF00",
            "red",
            "#XYZ",
            "0xff22cc",
            "rgb(255,1,1",
            "rgb(50%,0,0)",
            "0,0,0,1",
            "1,2,-3",
            "256,0,0",
            "F" * 65,
        ):
            with self.subTest(source=source):
                self.assertIsNone(parse_color(source))

    def test_palette(self):
        """ES: Verifica que las 36 muestras sean colores válidos y distintos.
        EN: Verify that all 36 swatches are valid and distinct colors.
        """
        self.assertEqual(len(PALETTE), 36)
        self.assertEqual(set(map(parse_color, PALETTE)), set(PALETTE))
        self.assertEqual(len(set(PALETTE)), 36)


class ProfileTests(unittest.TestCase):
    def test_previous_version(self):
        """ES: Comprueba la migración de una cruz fina creada en la versión 1.0.
        EN: Check migration of a thin cross created in version 1.0.
        """
        raw = '{"enabled":true,"style":"cross","color":"#FF479B","size":21,"width":1,"gap":4,"opacity":100,"outline":true,"dot":false,"hot_x":50,"hot_y":50,"png":""}'
        self.assertEqual(Settings.load(raw), Settings(color="#FF479B", size=21, width=1, gap=4))

    def test_preferences_across_full_cycle(self):
        """ES: Cambia color y tamaño de cada forma, reinicia y recorre todas con el atajo.
        EN: Change each shape's color and size, restart and cycle through them by shortcut.
        """
        cfg = Settings()
        for i, style in enumerate(STYLES[:-1]):
            cfg = replace(cfg.switch(style), color=PALETTE[i], size=23 + i * 2, rotation=i * 4)
        cfg = Settings.load(cfg.dump()).next_style()
        for i, style in enumerate(STYLES[:-1]):
            self.assertEqual(
                (cfg.style, cfg.color, cfg.size, cfg.rotation),
                (style, PALETTE[i], 23 + i * 2, i * 4),
            )
            cfg = cfg.next_style()

    def test_snapshot_not_mutated(self):
        """ES: Detecta cambios accidentales en los datos originales antes de guardar.
        EN: Detect accidental changes to the original data before saving.
        """
        original = Settings(size=79).switch("star")
        before = original.dump()
        changed = replace(original, count=7).switch("cross")
        self.assertEqual(original.dump(), before)
        self.assertEqual(changed.size, 79)
        self.assertEqual(changed.switch("star").count, 7)

    def test_bad_profile(self):
        """ES: Descarta claves globales y campos de otros diseños que no corresponden al perfil.
        EN: Discard global keys and unrelated design fields from a profile.
        """
        raw = json.dumps(
            {
                "profiles": {
                    "cross": {"size": 33},
                    "star": {
                        "dot": "no",
                        "count": 128,
                        "enabled": False,
                        "profiles": {},
                        "style": "png",
                        "png": "data",
                        "rotation": -800,
                    },
                    "polygon": False,
                    "alien": {"gap": 7},
                }
            }
        )
        cfg = Settings.load(raw)
        self.assertEqual(cfg.profiles, {"star": {"count": 12, "rotation": -180}})
        self.assertEqual(cfg.switch("star"), Settings(style="star", count=12, rotation=-180))

    def test_biggest_record(self):
        """ES: Comprueba que una miniatura grande y las doce configuraciones entren en el registro.
        EN: Check that a large thumbnail and all twelve configurations fit in a record.
        """
        cfg = Settings(png="A" * 100000, enabled=False)
        for style in STYLES:
            cfg = replace(
                cfg.switch(style),
                count=9,
                rounded=True,
                open_top=True,
                gap=21,
                size=95,
                aspect=39,
                ratio=28,
                dot=True,
                dot_size=12,
                border=3,
                color="#FFFFFF",
                opacity=26,
                rotation=-179,
                segments=12,
                width=7,
                outline=False,
            )
        self.assertEqual(Settings.load(cfg.dump()), cfg)
        self.assertEqual(cfg.dump().count(cfg.png), 1)

    def test_bad_png_restores_custom_cross(self):
        """ES: Si falla un PNG recupera la cruz personalizada y descarta la punta anterior.
        EN: Recover the custom cross and clear the previous hotspot if a PNG fails.
        """
        cross = Settings(size=61, color="#123456")
        cfg = replace(cross.switch("png"), png="corrupt!", hot_x=8)
        self.assertEqual(restore_image(cfg), (cross, None))

    def test_even_sizes(self):
        """ES: Normaliza las medidas pares para que la punta coincida con un píxel exacto.
        EN: Normalize even sizes so the hotspot lands on an exact pixel.
        """
        cfg = Settings.load('{"size":18,"profiles":{"ring":{"size":90}}}')
        self.assertEqual((cfg.size, cfg.switch("ring").size), (19, 91))


class ShapeTests(unittest.TestCase):
    def test_each_shape_has_distinct_pixels(self):
        """ES: Detecta formas duplicadas o vacías aunque tengan nombres distintos.
        EN: Detect empty or duplicate shapes even when their names differ.
        """
        frames = {alpha(render(Settings(style=s, size=65))[0]) for s in STYLES[:-1]}
        self.assertEqual(len(frames), 11)
        self.assertTrue(all(max(a) > 0 for a in frames))

    def test_design_controls_change_the_result(self):
        """ES: Verifica que cada ajuste específico tenga efecto visible en su diseño.
        EN: Check that each design-specific adjustment has a visible effect.
        """
        for style, options in (
            ("cross", {"open_top": True}),
            ("ring", {"segments": 6}),
            ("target", {"ratio": 28}),
            ("diamond", {"aspect": 50}),
            ("corners", {"ratio": 30}),
            ("star", {"count": 8}),
            ("chevron", {"rotation": 90}),
            ("arrows", {"gap": 18}),
            ("rays", {"rounded": True}),
            ("polygon", {"count": 4}),
            ("orbit", {"width": 7}),
        ):
            with self.subTest(style=style):
                cfg = Settings(style=style, size=75)
                self.assertNotEqual(render(cfg)[0], render(replace(cfg, **options))[0])

    def test_point_and_border_sizes(self):
        """ES: Comprueba que el punto central y el borde cambien de tamaño por separado.
        EN: Verify that the center dot and outline sizes can change independently.
        """
        cfg = Settings(style="ring", dot=True, size=61)
        base = render(cfg)[0]
        self.assertNotEqual(base, render(replace(cfg, dot_size=9))[0])
        self.assertNotEqual(base, render(replace(cfg, border=3))[0])
        self.assertEqual(
            render(replace(cfg, outline=False, border=2)), render(replace(cfg, outline=False))
        )

    def test_small_and_large_rotated_shapes(self):
        """ES: Busca miras invisibles o descentradas al combinar extremos y rotaciones.
        EN: Look for invisible or off-center cursors at extreme values and rotations.
        """
        for style in STYLES[:-1]:
            for angle in (-180, -45, 0, 37, 90, 180):
                for size in (17, 21, 95):
                    for width in (1, 7):
                        cfg = Settings(
                            style=style,
                            size=size,
                            width=width,
                            opacity=25,
                            border=3,
                            rotation=angle,
                            gap=30,
                            count=12,
                            segments=12,
                            ratio=20,
                        )
                        image, tip = render(cfg)
                        with self.subTest(style=style, angle=angle, size=size, width=width):
                            self.assertEqual(tip, QPoint(size // 2, size // 2))
                            self.assertGreater(max(alpha(image)), 10)
                            self.assertLessEqual(max(alpha(image)), 64)


class PanelTests(unittest.TestCase):
    def setUp(self):
        """ES: Abre un panel aislado para que la prueba no cambie preferencias reales.
        EN: Open an isolated panel so the test leaves real preferences untouched.
        """
        self.d = SettingsDialog(None, Settings(), None)
        self.addCleanup(sip.delete, self.d)

    def select(self, style):
        """ES: Simula un clic por nombre de diseño sin depender de la posición del botón.
        EN: Click a design by name independently of its button position.
        """
        self.d.group.button(STYLES.index(style)).click()

    def test_invalid_codes_keep_preview(self):
        """ES: Impide guardar una entrada inválida y permite corregirla sin perder el color.
        EN: Prevent saving invalid input and allow corrections without losing the color.
        """
        self.d.code.setText("rgb(12, 200, 100)")
        old = self.d.preview.frame
        self.d.code.setText("#AA")
        self.d.accept()
        self.assertNotEqual(self.d.result(), QDialog.DialogCode.Accepted)
        self.assertFalse(self.d.save_button.isEnabled())
        self.assertEqual(self.d.preview.frame, old)
        self.assertEqual(self.d.values().color, "#0CC864")
        self.d.code.setText("0Cf")
        self.d.format_color()
        self.assertEqual(self.d.code.text(), "#00CCFF")
        self.d.accept()
        self.assertEqual(self.d.result(), QDialog.DialogCode.Accepted)

    def test_swatches(self):
        """ES: Recorre cada muestra y comprueba que el texto y la selección estén sincronizados.
        EN: Check that the text and selection stay synchronized for every swatch.
        """
        for color in PALETTE:
            self.d.swatches[color].click()
            self.assertEqual(self.d.values().color, color)
            self.assertEqual(self.d.code.text(), color)
            self.assertEqual(sum(b.isChecked() for b in self.d.swatches.values()), 1)

    def test_picker_cancel(self):
        """ES: Mantiene el código escrito si se cierra el selector de Qt sin elegir otro color.
        EN: Keep the entered code if the Qt picker closes without a new color.
        """
        self.d.code.setText("255,71,155")
        with patch("mira_cursor.dialog.QColorDialog.getColor", return_value=QColor()):
            self.d.pick_color()
        self.assertEqual(self.d.values().color, "#FF479B")

    def test_style_specific_options(self):
        """ES: Comprueba que los campos visibles correspondan al diseño que se está editando.
        EN: Check that visible fields match the design being edited.
        """
        self.select("ring")
        self.assertTrue(self.d.rows["ratio"][0].isHidden())
        self.d.numbers["segments"][0].setValue(4)
        self.assertFalse(self.d.rows["ratio"][0].isHidden())
        self.select("polygon")
        self.assertTrue(self.d.rows["segments"][0].isHidden())
        self.assertFalse(self.d.rows["count"][0].isHidden())
        self.select("cross")
        self.assertFalse(self.d.open_top.isHidden())
        self.assertTrue(self.d.rows["count"][0].isHidden())

    def test_edit_two_designs_and_reset_one(self):
        """ES: Confirma que restablecer una mira no cambie las demás ni reactive el complemento.
        EN: Ensure resetting one cursor leaves the others unchanged and the plugin disabled.
        """
        self.d.enabled.setChecked(False)
        self.d.set_color("#FF479B")
        self.select("star")
        self.d.numbers["count"][0].setValue(7)
        self.d.set_color("#000000")
        self.select("cross")
        self.assertEqual(self.d.values().color, "#FF479B")
        self.select("star")
        self.assertEqual(self.d.values().count, 7)
        self.d.reset()
        self.assertEqual(self.d.values().count, 5)
        self.select("cross")
        self.assertEqual(self.d.values(), Settings(color="#FF479B", enabled=False))

    def test_failed_import_does_not_change_style(self):
        """ES: Simula un error de lectura y verifica que se mantenga el diseño anterior.
        EN: Simulate a read error and verify that the previous design remains selected.
        """
        self.select("rays")
        self.d.numbers["count"][0].setValue(8)
        before = self.d.values()
        with (
            patch(
                "mira_cursor.dialog.QFileDialog.getOpenFileName", return_value=("missing.png", "")
            ),
            patch("mira_cursor.dialog.import_png", side_effect=OSError),
            patch("mira_cursor.dialog.QMessageBox.warning") as warn,
        ):
            self.select("png")
            warn.assert_called_once()
        self.assertEqual(self.d.values(), before)
        self.assertEqual(self.d.group.checkedId(), STYLES.index("rays"))

    def test_full_dialog_on_small_screen(self):
        """ES: Prueba el panel reducido y recorre todas las formas sin cerrar la ventana.
        EN: Test the compact panel and cycle through all shapes without closing the window.
        """
        self.d.resize(620, 480)
        self.d.show()
        for style in STYLES[:-1]:
            self.select(style)
            app.processEvents()
            self.assertEqual(self.d.values().style, style)
            self.assertTrue(self.d.preview.isVisible())
            self.assertTrue(self.d.save_button.isVisible())
        with patch(
            "mira_cursor.dialog.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Discard,
        ):
            self.d.reject()
