"""ES: Conexión con las acciones de Krita y sincronización de preferencias.
EN: Connect Krita actions and synchronize preferences.
"""

from dataclasses import replace
from functools import partial
from pathlib import Path

from krita import Extension, Krita

from .brushes import BrushWatcher
from .canvas import CanvasBinding, alive
from .dialog import SettingsDialog, save_error
from .i18n import Language
from .images import restore_image
from .presets import GROUP, SLOTS, Library
from .qt import QDialog, QMessageBox, QStandardPaths
from .render import CursorCache
from .settings import Settings
from .storage import Storage

KEY = "preferences_v1"


class MiraExtension(Extension):
    def __init__(self, parent):
        """ES: Prepara los ajustes generales, las configuraciones y el registro de ventanas.
        EN: Initialize general settings, named configurations and the window registry.
        """
        super().__init__(parent)
        self.bindings = []
        self.label = Language()
        self.settings = Settings()
        self.image = None
        self.cursor = None
        self.library = Library()
        self.cache = CursorCache()

    def setup(self):
        """ES: Recupera la configuración anterior y carga las miras con nombre por separado.
        EN: Recover previous settings and load named cursors separately.
        """
        app = Krita.instance()
        self.label = Language.load(app)
        directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        self.storage = Storage(Path(directory) / "mira_cursor_data")
        general, self.library = self.storage.load(
            Settings.load(app.readSetting(GROUP, KEY, "")), Library.load(app)
        )
        self.settings, self.image = restore_image(general)
        self.refresh()

    def createActions(self, window):
        """ES: Registra los comandos del menú y los accesos directos de cada ventana.
        EN: Register menu commands and shortcuts for each window.
        """
        binding = CanvasBinding(window)
        self.bindings.append(binding)
        config = window.createAction("mira_cursor_settings", "MiraInk…")
        config.triggered.connect(self.configure)
        binding.action_titles = []

        def create(name, es, en, slot=False):
            """ES: Conserva las traducciones del comando sin modificar su atajo.
            EN: Keep both command captions without changing the shortcut.
            """
            title = "MiraInk — " + self.label(es, en)
            action = (
                window.createAction(name, title, "") if slot else window.createAction(name, title)
            )
            binding.action_titles.append((action, es, en))
            return action

        toggle = create("mira_cursor_toggle", "Activar", "Enable")
        toggle.setCheckable(True)
        toggle.setChecked(self.settings.enabled)
        toggle.triggered.connect(self.toggle)
        binding.toggle = toggle
        cycle = create("mira_cursor_next", "Siguiente estilo", "Next style")
        cycle.triggered.connect(self.cycle)
        for name, es, en, callback in (
            (
                "mira_cursor_preset_next",
                "Configuración siguiente",
                "Next configuration",
                partial(self.step, 1),
            ),
            (
                "mira_cursor_preset_previous",
                "Configuración anterior",
                "Previous configuration",
                partial(self.step, -1),
            ),
            (
                "mira_cursor_preset_auto",
                "Volver a la mira del pincel",
                "Use brush assignment",
                self.automatic,
            ),
        ):
            action = create(name, es, en)
            action.triggered.connect(callback)
        for slot in SLOTS:
            action = create(f"mira_cursor_slot_{slot}", f"Acceso {slot}", f"Slot {slot}", slot=True)
            action.triggered.connect(partial(self.recall, slot))
        binding.watcher = BrushWatcher(Krita.instance(), binding)
        binding.watcher.changed.connect(self.refresh_bindings)
        binding.set_cursor(self.cursor)
        binding.destroyed.connect(self.prune)

    def change_language(self, mode):
        """ES: Actualiza los menús de todas las ventanas después de confirmar el panel.
        EN: Refresh all window menus after the dialog is accepted.
        """
        if self.label.mode == mode:
            return
        self.label.select(mode)
        self.prune()
        for binding in self.bindings:
            for action, es, en in binding.action_titles:
                if alive(action):
                    action.setText("MiraInk — " + self.label(es, en))
        try:
            self.label.save(Krita.instance())
        except (RuntimeError, OSError):
            if self.bindings:
                QMessageBox.warning(
                    self.bindings[0].main,
                    "MiraInk",
                    self.label(
                        "El idioma cambió para esta sesión, pero no se pudo guardar.",
                        "The language changed for this session, but could not be saved.",
                    ),
                )

    def prune(self):
        """ES: Quita las referencias a ventanas que ya se cerraron.
        EN: Drop references to closed windows.
        """
        self.bindings = [b for b in self.bindings if alive(b) and alive(b.main)]

    def active(self):
        """ES: Localiza la ventana que recibió el atajo y comprueba su pincel actual.
        EN: Find the window that received the shortcut and check its current brush.
        """
        window = Krita.instance().activeWindow()
        self.prune()
        if alive(window):
            for binding in self.bindings:
                if binding.main is window.qwindow():
                    binding.watcher.connect_view()
                    return binding
        return None

    def current(self, binding):
        """ES: Obtiene la configuración activa de esa ventana, incluida una selección temporal.
        EN: Get the active configuration for that window, including temporary selections.
        """
        watcher = binding.watcher
        return self.library.resolve(watcher.key, watcher.manual)

    def refresh_bindings(self):
        """ES: Actualiza sólo los lienzos cuyo cursor cambió y reutiliza las miras ya dibujadas.
        EN: Update only canvases whose cursor changed and reuse rendered cursors.
        """
        self.prune()
        for binding in self.bindings:
            if alive(binding.toggle):
                binding.toggle.setChecked(self.settings.enabled)
            cursor = self.cursor
            number = self.current(binding)
            if self.settings.enabled and number:
                cursor = self.cache.get(number, self.library.items[number].settings)
            if binding.cursor is not cursor:
                binding.set_cursor(cursor)

    def refresh(self):
        """ES: Actualiza la mira general sin descartar los diseños que no cambiaron.
        EN: Refresh General without discarding unchanged designs.
        """
        self.cursor = (
            self.cache.get(0, self.settings, self.image) if self.settings.enabled else None
        )
        self.refresh_bindings()

    def save(self, settings):
        """ES: Confirma los cambios de los atajos sólo cuando se pudieron guardar.
        EN: Apply changes made by shortcuts only after saving succeeds.
        """
        try:
            self.storage.save(settings, self.library)
        except OSError as error:
            self.refresh_bindings()
            binding = self.active()
            if binding:
                QMessageBox.warning(binding.main, "MiraInk", save_error(error, self.label))
            return False
        self.settings = settings
        self.refresh()
        return True

    def toggle(self, enabled):
        """ES: Activa o desactiva todas las miras sin alterar los vínculos.
        EN: Enable or disable all cursors while preserving assignments.
        """
        self.save(replace(self.settings, enabled=enabled))

    def cycle(self):
        """ES: Cambia el diseño general sin sobrescribir las configuraciones guardadas.
        EN: Change the general design without overwriting saved configurations.
        """
        binding = self.active()
        if self.save(self.settings.next_style()) and binding and alive(binding):
            self.choose(binding, 0)

    def choose(self, binding, number):
        """ES: Aplica la selección temporal y muestra el nombre fuera del área de dibujo.
        EN: Apply the temporary selection and show its name outside the drawing area.
        """
        binding.watcher.manual = number
        self.refresh_bindings()
        selected = self.current(binding)
        name = self.library.items[selected].name if selected else "General"
        binding.main.statusBar().showMessage(f"MiraInk · {name}", 1800)

    def step(self, direction, checked=False):
        """ES: Recorre las configuraciones por orden de creación, incluso las que no tienen acceso.
        EN: Cycle through configurations in creation order, including those without a slot.
        """
        binding = self.active()
        if binding:
            number = self.library.adjacent(self.current(binding), direction)
            if number is not None:
                self.choose(binding, number)
            else:
                binding.main.statusBar().showMessage(
                    self.label(
                        "MiraInk · Creá una configuración con Guardar como…",
                        "MiraInk · Create a configuration with Save as…",
                    ),
                    3000,
                )

    def recall(self, slot, checked=False):
        """ES: Usa la configuración del acceso elegido y omite los accesos vacíos.
        EN: Use the selected slot's configuration and skip empty slots.
        """
        binding = self.active()
        if binding and slot in self.library.slots:
            self.choose(binding, self.library.slots[slot])
        elif binding:
            binding.main.statusBar().showMessage(
                self.label(
                    f"MiraInk · El acceso {slot} está libre",
                    f"MiraInk · Slot {slot} is empty",
                ),
                2200,
            )

    def automatic(self):
        """ES: Descarta la selección temporal y recupera la mira del pincel actual.
        EN: Clear the temporary selection and restore the current brush cursor.
        """
        binding = self.active()
        if binding:
            self.choose(binding, None)

    def configure(self):
        """ES: Confirma en conjunto los cambios de diseño, nombre, acceso y asignación.
        EN: Commit design, name, slot and brush assignment changes together.
        """
        binding = self.active()
        if not binding:
            return
        dialog = SettingsDialog(
            binding.main,
            self.settings,
            self.image,
            self.library,
            binding.watcher.key,
            self.current(binding),
            storage=self.storage,
            language=self.label.mode,
        )
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and alive(dialog):
                if dialog.language_only:
                    self.change_language(dialog.label.mode)
                    return
                panel = dialog.presets
                self.cache = CursorCache()
                self.library = panel.library
                for other in self.bindings:
                    if alive(other) and (
                        panel.restored
                        or (other.watcher.manual and other.watcher.manual not in self.library.items)
                    ):
                        other.watcher.manual = None
                if alive(binding) and panel.brush == binding.watcher.key:
                    binding.watcher.manual = (
                        None
                        if panel.selected == self.library.resolve(binding.watcher.key)
                        else panel.selected
                    )
                self.settings, self.image = restore_image(panel.general)
                self.refresh()
                self.change_language(dialog.label.mode)
        finally:
            if alive(dialog):
                dialog.deleteLater()
