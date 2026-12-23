"""ES: Control del cursor limitado al lienzo que recibe los eventos.
EN: Limit cursor control to the canvas receiving events.
"""

from .qt import (
    QApplication,
    QCursor,
    QEvent,
    QMdiArea,
    QObject,
    Qt,
    QTimer,
    QToolButton,
    QWidget,
    pyqtSignal,
    sip,
)

CANVAS_CLASSES = ("KisOpenGLCanvas2", "KisQPainterCanvas")
BRUSH_TOOLS = (
    "KritaShape/KisToolBrush",
    "KritaShape/KisToolMultiBrush",
    "KritaShape/KisToolDyna",
)
TEMP_KEYS = (
    Qt.Key.Key_Space,
    Qt.Key.Key_Control,
    Qt.Key.Key_Alt,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Meta,
)
BUSY = (
    Qt.CursorShape.OpenHandCursor,
    Qt.CursorShape.ClosedHandCursor,
    Qt.CursorShape.WaitCursor,
    Qt.CursorShape.BusyCursor,
    Qt.CursorShape.ForbiddenCursor,
    Qt.CursorShape.SizeAllCursor,
)
MODIFIERS = (
    Qt.KeyboardModifier.ControlModifier
    | Qt.KeyboardModifier.AltModifier
    | Qt.KeyboardModifier.ShiftModifier
    | Qt.KeyboardModifier.MetaModifier
)
EVENT = QEvent.Type
TABLET_MOVE = EVENT.TabletMove
TRACKED_EVENTS = frozenset(
    (
        EVENT.ChildAdded,
        EVENT.ChildRemoved,
        EVENT.ShortcutOverride,
        EVENT.KeyPress,
        EVENT.KeyRelease,
        EVENT.WindowDeactivate,
        EVENT.WindowActivate,
        EVENT.Enter,
        EVENT.TabletPress,
        TABLET_MOVE,
        EVENT.Leave,
        EVENT.Hide,
        EVENT.CursorChange,
        EVENT.MouseButtonPress,
        EVENT.MouseButtonRelease,
    )
)


def alive(obj):
    """ES: Comprueba que el objeto de Qt siga existiendo aunque Python conserve la referencia.
    EN: Check that the Qt object still exists even if Python retains a reference.
    """
    return obj is not None and not sip.isdeleted(obj)


class CanvasBinding(QObject):
    """ES: Cada ventana controla un solo lienzo bajo el puntero a la vez.
    EN: Each window controls a single canvas under the pointer at a time.
    """

    views_changed = pyqtSignal()
    canvas_entered = pyqtSignal()

    def __init__(self, window):
        """ES: Prepara la detección de herramientas y lienzos de una sola ventana.
        EN: Set up tool and canvas detection for a single window.
        """
        super().__init__(window.qwindow())
        # ES: La referencia Window de Krita puede vencer al salir de createActions.
        # Conservamos los controles de Qt, que duran tanto como la ventana.
        # EN: Krita's Window reference may expire when createActions returns.
        #     Keep the Qt widgets, which live as long as the window.
        self.main = window.qwindow()
        self.mdi = None
        self.buttons = []
        self.canvases = []
        self.hover = None
        self.original = None
        self.cursor = None
        self.writing = False
        self.suspended = False
        self.held = set()
        self._scan = QTimer(self)
        self._scan.setSingleShot(True)
        self._scan.timeout.connect(self.discover)
        self._resume = QTimer(self)
        self._resume.setSingleShot(True)
        self._resume.timeout.connect(self.refresh)
        self.main.installEventFilter(self)
        self.schedule_scan()

    def schedule_scan(self):
        """ES: Espera a que Krita termine de crear los controles antes de buscar los lienzos.
        EN: Wait for Krita to create the controls before looking for canvases.
        """
        if alive(self._scan) and not self._scan.isActive():
            self._scan.start(0)

    def discover(self):
        """ES: Detecta los lienzos y botones disponibles sin repetir conexiones de señales.
        EN: Find available canvases and buttons without duplicating signal connections.
        """
        if not alive(self.main):
            return
        self.buttons = [b for b in self.buttons if alive(b)]
        for name in BRUSH_TOOLS:
            button = self.main.findChild(QToolButton, name)
            if button is not None and button not in self.buttons:
                self.buttons.append(button)
                button.toggled.connect(self.refresh)
        self.canvases = [c for c in self.canvases if alive(c)]
        if not alive(self.mdi):
            self.mdi = self.main.findChild(QMdiArea)
            if self.mdi is not None:
                self.mdi.subWindowActivated.connect(self.schedule_scan)
                self.mdi.viewport().installEventFilter(self)
        root = self.mdi or self.main
        for widget in root.findChildren(QWidget):
            if widget.metaObject().className() not in CANVAS_CLASSES:
                continue
            if widget not in self.canvases:
                self.canvases.append(widget)
                widget.installEventFilter(self)
                # ES: Krita puede reemplazar el motor de dibujo sin cambiar de pestaña.
                # EN: Krita can replace the rendering engine without switching tabs.
                if widget.parentWidget() is not None:
                    widget.parentWidget().installEventFilter(self)
            if widget.isVisible() and widget.underMouse():
                self.enter(widget)
        self.refresh()
        self.views_changed.emit()

    def set_cursor(self, cursor):
        """ES: Retira la mira anterior y aplica la nueva si el puntero sigue sobre un pincel.
        EN: Remove the old cursor and apply the new one if the brush is still active.
        """
        self.restore()
        self.cursor = cursor
        self.refresh()

    def enter(self, widget):
        """ES: Devuelve el cursor al lienzo anterior al pasar a otra vista.
        EN: Restore the previous canvas cursor when moving to another view.
        """
        if widget is not self.hover:
            self.restore()
            self.hover = widget
            self.canvas_entered.emit()
        self.refresh()

    def _write(self, cursor):
        """ES: Actualiza el cursor local sin procesar de nuevo el evento que genera el cambio.
        EN: Update the local cursor without processing the resulting event again.
        """
        self.writing = True
        try:
            if cursor is None:
                self.hover.unsetCursor()
            else:
                self.hover.setCursor(cursor)
        finally:
            self.writing = False

    def restore(self):
        """ES: Restituye el cursor original o el que el lienzo heredaba de su contenedor.
        EN: Restore the original cursor or the one inherited from the canvas parent.
        """
        saved, self.original = self.original, None
        if saved is not None and alive(self.hover):
            self._write(saved[0] if saved[1] else None)

    def refresh(self):
        """ES: Decide si corresponde mostrar la mira o cederle el cursor a una herramienta temporal.
        EN: Decide whether to show the reticle or let a temporary tool control the cursor.
        """
        if not alive(self.hover):
            self.hover = self.original = None
            return
        if (
            self.cursor is None
            or self.suspended
            or self.held
            # ES: Al soltar un atajo, Qt puede conservar el estado anterior en la caché.
            # EN: Qt may cache the previous state after a shortcut is released.
            or QApplication.queryKeyboardModifiers() & MODIFIERS
            or QApplication.mouseButtons() & Qt.MouseButton.MiddleButton
            or not any(alive(b) and b.isChecked() for b in self.buttons)
        ):
            self.restore()
        elif self.original is None and self.hover.cursor().shape() not in BUSY:
            self.original = (
                QCursor(self.hover.cursor()),
                self.hover.testAttribute(Qt.WidgetAttribute.WA_SetCursor),
            )
            self._write(self.cursor)

    def eventFilter(self, obj, event):
        """ES: Observa las entradas y salidas del lienzo sin consumir los eventos que necesita Krita.
        EN: Watch canvas entry and exit without consuming events Krita needs.
        """
        kind = event.type()
        # ES: Durante un trazo sólo llega a interesarnos el primer evento del lápiz.
        # EN: During a stroke only the first pen event on a new canvas matters.
        if (
            kind not in TRACKED_EVENTS
            or (kind == TABLET_MOVE and obj is self.hover)
            or self.writing
        ):
            return False
        if kind in (EVENT.ChildAdded, EVENT.ChildRemoved):
            if obj is not self.main and obj not in self.canvases:
                self.schedule_scan()
        elif kind in (EVENT.ShortcutOverride, EVENT.KeyPress, EVENT.KeyRelease):
            if event.key() in TEMP_KEYS and not event.isAutoRepeat():
                if kind == EVENT.KeyRelease:
                    self.held.discard(event.key())
                    self._resume.start(0)
                elif alive(self.hover):
                    self.held.add(event.key())
                    self.restore()
        elif kind == EVENT.WindowDeactivate:
            self.suspended = True
            self._resume.stop()
            self.held.clear()
            self.restore()
        elif kind == EVENT.WindowActivate:
            self.suspended = False
            self._resume.start(0)
        elif (
            kind == EVENT.Enter
            or (kind in (TABLET_MOVE, EVENT.TabletPress) and obj is not self.hover)
        ) and obj in self.canvases:
            self.enter(obj)
        elif obj is self.hover:
            if kind in (EVENT.Leave, EVENT.Hide):
                self.restore()
                self.hover = None
                self.held.clear()
            elif kind == EVENT.CursorChange:
                # ES: Si Krita cambió de cursor, el anterior ya no corresponde.
                # EN: If Krita changed the cursor, the previous one is obsolete.
                self.original = None
                self.refresh()
            elif kind == EVENT.MouseButtonPress and event.button() == Qt.MouseButton.MiddleButton:
                self.restore()
            elif kind == EVENT.MouseButtonRelease and event.button() == Qt.MouseButton.MiddleButton:
                self._resume.start(0)
        return False
