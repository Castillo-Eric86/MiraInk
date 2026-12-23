"""ES: Seguimiento del pincel activo de cada ventana mediante señales de Krita.
EN: Track each window's active brush through Krita signals.
"""

from .canvas import alive
from .presets import brush_key
from .qt import QObject, QTimer, pyqtSignal


class BrushWatcher(QObject):
    """ES: Vincula la mira al pincel de la vista activa sin consultar cada movimiento del lápiz.
    EN: Link the cursor to the active view's brush without polling on every pen movement.
    """

    changed = pyqtSignal()

    def __init__(self, app, binding):
        """ES: Espera a que Krita complete la ventana antes de consultar su primera vista.
        EN: Wait for Krita to finish building the window before requesting its first view.
        """
        super().__init__(binding)
        self.app = app
        self.binding = binding
        self.window = None
        self.view = None
        self.key = None
        self.manual = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.connect_view)
        binding.views_changed.connect(self.schedule)
        binding.canvas_entered.connect(self.read_brush)
        self.schedule()

    def schedule(self):
        """ES: Agrupa cambios de pestaña que ocurren durante el mismo ciclo de eventos.
        EN: Group tab changes that occur during the same event loop iteration.
        """
        if alive(self.timer) and not self.timer.isActive():
            self.timer.start(0)

    def connect_view(self):
        """ES: Conserva la vista de la ventana correcta y desconecta la de la pestaña anterior.
        EN: Keep the correct window's view and disconnect the previous tab.
        """
        if not alive(self.binding) or not alive(self.binding.main):
            return
        try:
            if not alive(self.window):
                self.window = next(
                    (
                        w
                        for w in self.app.windows()
                        if alive(w) and w.qwindow() is self.binding.main
                    ),
                    None,
                )
                if self.window is not None:
                    self.window.activeViewChanged.connect(self.schedule)
            view = self.window.activeView() if self.window is not None else None
        except RuntimeError:
            # ES: Krita puede cerrar la vista mientras Qt entrega la señal pendiente.
            # EN: Krita may close the view while Qt delivers the queued signal.
            view = None
        if alive(self.view) and self.view == view:
            self.read_brush()
            return
        if alive(self.view):
            signal = getattr(self.view, "currentBrushPresetChanged", None)
            if signal is not None:
                try:
                    signal.disconnect(self.read_brush)
                except (RuntimeError, TypeError):
                    # ES: Qt puede haber desconectado la señal al cerrar el documento.
                    # EN: Qt may already have disconnected this signal when the document closed.
                    pass
        self.view = view
        if alive(view):
            signal = getattr(view, "currentBrushPresetChanged", None)
            if signal is not None:
                try:
                    signal.connect(self.read_brush)
                except RuntimeError:
                    self.view = None
        self.read_brush()

    def read_brush(self):
        """ES: Mantiene la elección manual hasta que el usuario cambia realmente de pincel.
        EN: Keep the manual choice until the user actually changes brushes.
        """
        try:
            resource = self.view.currentBrushPreset() if alive(self.view) else None
            key = brush_key(resource)
        except RuntimeError:
            # ES: Una pestaña puede cerrarse entre la consulta de la vista y la del recurso.
            # EN: A tab may close between checking the view and requesting its resource.
            key = None
        if key != self.key:
            self.key = key
            self.manual = None
            self.changed.emit()
