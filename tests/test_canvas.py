import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from mira_cursor import qt
from mira_cursor.canvas import BRUSH_TOOLS, CanvasBinding
from mira_cursor.dialog import SettingsDialog
from mira_cursor.qt import (
    QEnterEvent,
    QEvent,
    QKeyEvent,
    QMainWindow,
    QMdiArea,
    QObject,
    QPointF,
    Qt,
    QToolButton,
    QWidget,
    sip,
)
from mira_cursor.render import make_cursor, render
from mira_cursor.settings import STYLES, Settings
from tests import app


class QtTests(unittest.TestCase):
    def test_native_binding(self):
        """ES: Comprueba que el trabajo use la versión de Qt solicitada y una sola biblioteca.
        EN: Check the job uses the requested Qt version and only one binding.
        """
        binding = "PyQt" + qt.QtCore.qVersion()[0]
        self.assertEqual(os.environ.get("MIRA_EXPECT_QT", binding), binding)
        self.assertEqual(qt._binding(), binding)
        self.assertIsInstance(app, qt.QApplication)
        for module in (qt.QtCore, qt.QtGui, qt.QtWidgets, qt.sip):
            self.assertEqual(module.__name__.split(".")[0], binding)

    def test_conflicting_bindings(self):
        """ES: Simula dos versiones ya cargadas sin importar la segunda biblioteca nativa.
        EN: Simulate both versions being loaded without importing a second native library.
        """
        with (
            patch.dict(sys.modules, {"PyQt5.QtCore": object(), "PyQt6.QtCore": object()}),
            self.assertRaises(ImportError),
        ):
            qt._binding()


class KisOpenGLCanvas2(QWidget):
    pass


class KisQPainterCanvas(QWidget):
    pass


class Window(QObject):
    def __init__(self):
        """ES: Simula una ventana de Krita con dos tipos de lienzo y una herramienta de pincel.
        EN: Simulate a Krita window with two canvas types and a brush tool.
        """
        super().__init__()
        self.main = QMainWindow()
        self.brush = QToolButton(self.main)
        self.brush.setObjectName(BRUSH_TOOLS[0])
        self.brush.setCheckable(True)
        self.brush.setChecked(True)
        self.mdi = QMdiArea(self.main)
        self.paint = KisQPainterCanvas(self.mdi.viewport())
        self.gl = KisOpenGLCanvas2(self.mdi.viewport())
        self.other = QWidget(self.main)

    def qwindow(self):
        """ES: Devuelve la ventana que espera el controlador de lienzos.
        EN: Return the window expected by the canvas controller.
        """
        return self.main


class BindingTests(unittest.TestCase):
    def setUp(self):
        """ES: Prepara los controles de Qt y programa su cierre al terminar la prueba.
        EN: Set up Qt controls and schedule their cleanup after the test.
        """
        self.win = Window()
        self.addCleanup(sip.delete, self.win.main)
        self.binding = CanvasBinding(self.win)
        self.canvas = self.win.paint
        self.cursor = make_cursor(render(Settings()))
        self.binding.set_cursor(self.cursor)
        app.processEvents()

    def enter(self, widget=None):
        """ES: Simula la entrada del puntero al control indicado.
        EN: Simulate the pointer entering the specified widget.
        """
        app.sendEvent(widget or self.canvas, QEnterEvent(QPointF(), QPointF(), QPointF()))

    def custom(self, widget=None):
        """ES: Comprueba la forma del cursor y la posición de su punta.
        EN: Check the cursor shape and hotspot position.
        """
        widget = widget or self.canvas
        self.assertEqual(widget.cursor().shape(), Qt.CursorShape.BitmapCursor)
        self.assertEqual(widget.cursor().hotSpot(), self.cursor.hotSpot())

    def test_local_cursor_and_restore(self):
        """ES: Verifica que los otros controles conserven su cursor y que se restaure al salir.
        EN: Check that other controls keep their cursors and that leaving restores the original.
        """
        self.canvas.setCursor(Qt.CursorShape.CrossCursor)
        self.enter(self.win.other)
        self.assertFalse(self.win.other.testAttribute(Qt.WidgetAttribute.WA_SetCursor))
        self.enter()
        self.custom()
        self.assertIsNone(app.overrideCursor())
        app.sendEvent(self.canvas, QEvent(QEvent.Type.Leave))
        self.assertEqual(self.canvas.cursor().shape(), Qt.CursorShape.CrossCursor)

    def test_unsets_inherited_cursor(self):
        """ES: Comprueba que se recupere la herencia del cursor del contenedor.
        EN: Check that the cursor is inherited from the parent again.
        """
        self.assertFalse(self.canvas.testAttribute(Qt.WidgetAttribute.WA_SetCursor))
        self.enter()
        self.custom()
        self.binding.set_cursor(None)
        self.assertFalse(self.canvas.testAttribute(Qt.WidgetAttribute.WA_SetCursor))

    def test_tool_switch_and_krita_refresh(self):
        """ES: Simula el paso entre herramientas y un cambio de cursor iniciado por Krita.
        EN: Simulate tool switches and a cursor change initiated by Krita.
        """
        self.win.brush.setChecked(False)
        self.canvas.setCursor(Qt.CursorShape.ArrowCursor)
        self.enter()
        self.assertEqual(self.canvas.cursor().shape(), Qt.CursorShape.ArrowCursor)
        self.win.brush.setChecked(True)
        self.custom()
        self.canvas.setCursor(Qt.CursorShape.BlankCursor)
        self.custom()
        self.win.brush.setChecked(False)
        self.assertEqual(self.canvas.cursor().shape(), Qt.CursorShape.BlankCursor)

    def test_temporary_pan_and_keys(self):
        """ES: Comprueba la pausa de la mira al desplazar el lienzo o usar teclas temporales.
        EN: Check that panning or holding temporary keys pauses the reticle.
        """
        self.enter()
        self.canvas.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.assertEqual(self.canvas.cursor().shape(), Qt.CursorShape.ClosedHandCursor)
        self.canvas.setCursor(Qt.CursorShape.CrossCursor)
        self.custom()
        for key in (Qt.Key.Key_Space, Qt.Key.Key_Control, Qt.Key.Key_Shift):
            self.binding.eventFilter(
                self.canvas, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
            )
            self.assertEqual(self.canvas.cursor().shape(), Qt.CursorShape.CrossCursor)
            self.binding.eventFilter(
                self.canvas, QKeyEvent(QEvent.Type.KeyRelease, key, Qt.KeyboardModifier.NoModifier)
            )
            app.processEvents()
            self.custom()

    def test_stroke_events_do_not_rebuild_or_write_cursor(self):
        """ES: Verifica que el movimiento continuo del lápiz y del ratón no reconstruya el cursor.
        EN: Ensure continuous pen and mouse movement does not rebuild the cursor.
        """
        self.enter()
        with patch.object(self.binding, "_write") as write:
            for _ in range(1000):
                for kind in (QEvent.Type.MouseMove, QEvent.Type.TabletMove):
                    self.assertFalse(self.binding.eventFilter(self.canvas, QEvent(kind)))
            write.assert_not_called()

    def test_stale_modifier_cache_after_shortcut(self):
        """ES: Simula una tecla que figura como presionada en la caché después de soltarla.
        EN: Simulate a released key that the cache still reports as pressed.
        """
        self.enter()
        with patch.object(
            app.__class__, "keyboardModifiers", return_value=Qt.KeyboardModifier.ControlModifier
        ):
            self.binding.eventFilter(
                self.canvas,
                QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.NoModifier),
            )
            self.binding.eventFilter(
                self.canvas,
                QKeyEvent(
                    QEvent.Type.KeyRelease, Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier
                ),
            )
            app.processEvents()
            self.custom()

    def test_deactivation_cancels_queued_resume(self):
        """ES: Una tecla liberada antes de perder el foco no reactiva la mira en segundo plano.
        EN: Releasing a key before losing focus must not resume a background cursor.
        """
        self.enter()
        self.binding.eventFilter(
            self.canvas,
            QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier),
        )
        self.binding.eventFilter(self.win.main, QEvent(QEvent.Type.WindowDeactivate))
        self.canvas.setCursor(Qt.CursorShape.CrossCursor)
        app.processEvents()
        self.assertEqual(self.canvas.cursor().shape(), Qt.CursorShape.CrossCursor)
        self.binding.eventFilter(self.win.main, QEvent(QEvent.Type.WindowActivate))
        app.processEvents()
        self.custom()

    def test_close_with_pending_scan(self):
        """ES: Cierra una ventana con temporizadores activos y verifica que las demás sigan vivas.
        EN: Close a window with active timers and verify the others remain functional.
        """
        other = Window()
        binding = CanvasBinding(other)
        binding.schedule_scan()
        sip.delete(other.main)
        app.processEvents()
        self.assertTrue(sip.isdeleted(binding))
        self.enter()
        self.custom()

    def test_scan_burst(self):
        """ES: Muchos cambios de controles en el mismo ciclo requieren una sola búsqueda.
        EN: Many widget changes in one event loop iteration require a single scan.
        """
        calls = []
        self.binding.views_changed.connect(lambda: calls.append(1))
        for _ in range(100):
            self.binding.schedule_scan()
        app.processEvents()
        self.assertEqual(calls, [1])

    def test_switch_canvases_and_close_document(self):
        """ES: Revisa que cerrar una pestaña no afecte a las demás.
        EN: Check that closing one tab leaves the others unaffected.
        """
        self.enter()
        self.enter(self.win.gl)
        self.custom(self.win.gl)
        self.assertFalse(self.canvas.testAttribute(Qt.WidgetAttribute.WA_SetCursor))
        sip.delete(self.win.gl)
        app.processEvents()
        self.assertEqual(self.binding.canvases, [self.canvas])
        self.enter()
        self.custom()

    def test_tablet_arriving_without_mouse_enter(self):
        """ES: Simula la llegada del lápiz aunque falte el evento de entrada del ratón.
        EN: Simulate pen arrival even when the mouse entry event is missing.
        """
        self.assertFalse(self.binding.eventFilter(self.canvas, QEvent(QEvent.Type.TabletMove)))
        self.custom()

    def test_multiple_windows_are_independent(self):
        """ES: Comprueba que cada ventana siga la herramienta que tiene seleccionada.
        EN: Check that each window follows its selected tool.
        """
        other = Window()
        self.addCleanup(sip.delete, other.main)
        other_binding = CanvasBinding(other)
        other_binding.set_cursor(self.cursor)
        app.processEvents()
        self.enter()
        self.enter(other.gl)
        other.brush.setChecked(False)
        self.custom()
        self.assertFalse(other.gl.testAttribute(Qt.WidgetAttribute.WA_SetCursor))


class DialogTests(unittest.TestCase):
    def setUp(self):
        """ES: Prepara los controles de Qt y programa su cierre al terminar la prueba.
        EN: Set up Qt controls and schedule their cleanup after the test.
        """
        self.dialog = SettingsDialog(None, Settings(style="target"), None)
        self.addCleanup(sip.delete, self.dialog)

    def test_cancel_image_picker(self):
        """ES: Comprueba que cancelar la selección de PNG mantenga el diseño actual.
        EN: Verify that canceling PNG selection keeps the current design.
        """
        with patch("mira_cursor.dialog.QFileDialog.getOpenFileName", return_value=("", "")):
            self.dialog.group.button(STYLES.index("png")).click()
        self.assertEqual(self.dialog.values(), Settings(style="target"))

    def test_size_change_reuses_icon_and_layout(self):
        """ES: Al mover el tamaño sólo cambia la vista previa, sin regenerar todos los controles.
        EN: Resizing only changes the preview without rebuilding all controls.
        """
        with (
            patch.object(self.dialog, "show_options") as options,
            patch("mira_cursor.dialog.render", wraps=render) as draw,
        ):
            self.dialog.numbers["size"][0].setValue(65)
            options.assert_not_called()
            self.assertEqual(draw.call_count, 1)
        self.assertEqual(self.dialog.preview.frame[0].width(), 65)
        self.dialog.pick_design(-1)
        self.assertEqual(self.dialog.values().style, "target")

    def test_edit_and_reset(self):
        """ES: Verifica que el reinicio sólo cambie los ajustes de la forma activa.
        EN: Check that resetting changes only the active shape's settings.
        """
        self.dialog.group.button(1).click()
        self.dialog.numbers["size"][0].setValue(63)
        self.dialog.set_color("#123abc")
        self.assertEqual(self.dialog.values(), Settings(style="ring", size=63, color="#123ABC"))
        self.dialog.reset()
        self.assertEqual(self.dialog.values(), Settings(style="ring"))

    def test_import_examples_recenter_and_remove(self):
        """ES: Carga cada ejemplo y prueba el centrado y la eliminación de la miniatura.
        EN: Load each example and test centering and removing the thumbnail.
        """
        for name in ("Aurora.png", "Pixel.png"):
            path = Path(__file__).resolve().parents[1] / "mira_cursor" / "examples" / name
            with patch(
                "mira_cursor.dialog.QFileDialog.getOpenFileName", return_value=(str(path), "")
            ):
                self.dialog.group.button(STYLES.index("png")).click()
            self.assertEqual(self.dialog.values().style, "png")
            self.assertTrue(self.dialog.values().png)
            self.dialog.numbers["hot_x"][0].setValue(12)
            self.dialog.center()
            self.assertEqual(self.dialog.values().hot_x, 50)
            self.dialog.remove_image()
            self.assertEqual(self.dialog.values(), Settings())
