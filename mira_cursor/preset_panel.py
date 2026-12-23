"""ES: Edición local de las configuraciones con nombre y de los vínculos a pinceles.
EN: Edit named configurations and brush assignments locally.
"""

from dataclasses import replace
from functools import lru_cache, partial
from html import escape

from .images import restore_image
from .presets import SLOTS
from .qt import (
    QAbstractListModel,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QIcon,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPixmap,
    QPushButton,
    QSize,
    QSizePolicy,
    Qt,
    QToolButton,
    QWidget,
)
from .settings import Settings


def thumbnail(png):
    """ES: Prepara un ícono chico para la lista sin abrir el archivo original.
    EN: Make a small list icon without opening the original file.
    """
    _, image = restore_image(Settings(png=png))
    if image is None:
        return QIcon()
    small = image.scaled(
        48, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    return QIcon(QPixmap.fromImage(small))


class PresetList(QAbstractListModel):
    """ES: Prepara las miniaturas a medida que Qt muestra las opciones del selector.
    EN: Prepare thumbnails as Qt displays the choices in the dropdown.
    """

    def __init__(self, parent, icon_for):
        """ES: Comparte el caché del panel entre los dos selectores.
        EN: Share the panel's cache between the two dropdowns.
        """
        super().__init__(parent)
        self.rows = []
        self.icon_for = icon_for

    def rowCount(self, parent=None):
        """ES: Las configuraciones forman una lista sin elementos anidados.
        EN: Configurations form a flat list with no nested entries.
        """
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        """ES: Mantiene el identificador separado del nombre y de la vista previa.
        EN: Keep the identifier separate from the name and preview.
        """
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        number, text, png = self.rows[index.row()]
        if role == Qt.ItemDataRole.UserRole:
            return number
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return text
        if role == Qt.ItemDataRole.DecorationRole and png:
            # ES: Si Qt no puede crear la miniatura, igual se puede elegir la mira por nombre.
            # EN: If Qt cannot create a thumbnail, the cursor is still selectable by name.
            try:
                return self.icon_for(png)
            except (ValueError, RuntimeError, MemoryError):
                return None
        return None

    def populate(self, rows):
        """ES: Reemplaza la lista de una sola vez, incluso al restaurar una copia.
        EN: Replace the list in one step, including when restoring a backup.
        """
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def update_picture(self, row, png):
        """ES: Actualiza sólo la miniatura que cambió durante la edición.
        EN: Refresh only the thumbnail that changed during editing.
        """
        number, text, previous = self.rows[row]
        if previous != png:
            self.rows[row] = (number, text, png)
            index = self.index(row, 0)
            self.dataChanged.emit(index, index, [Qt.ItemDataRole.DecorationRole])


class BrushTitle(QLabel):
    """ES: Abrevia el nombre si la ventana es angosta y conserva el texto completo en la ayuda.
    EN: Shorten the name in narrow windows and keep the complete text in the tooltip.
    """

    def __init__(self, brush):
        """ES: Usa texto plano incluso cuando un pincel tiene signos de marcado en el nombre.
        EN: Use plain text even when the brush name contains markup.
        """
        super().__init__()
        self.name = brush[0] or brush[1]
        self.setTextFormat(Qt.TextFormat.PlainText)
        detail = " · ".join(part for part in brush if part)
        self.setToolTip("<qt>" + escape(detail) + "</qt>")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(self.name)

    def resizeEvent(self, event):
        """ES: Recalcula la abreviatura con el ancho real del control y la fuente del sistema.
        EN: Recalculate the shortened label using the actual control width and system font.
        """
        super().resizeEvent(event)
        self.setText(
            self.fontMetrics().elidedText(self.name, Qt.TextElideMode.ElideRight, self.width())
        )


class PresetPanel(QWidget):
    """ES: Mantiene una copia de trabajo hasta que se confirma el diálogo completo.
    EN: Keep a working copy until the entire dialog is confirmed.
    """

    def __init__(self, editor, library, general, brush, selected, label):
        """ES: Construye los selectores y oculta la asignación cuando no hay pincel activo.
        EN: Build the selectors and hide assignments when no brush is active.
        """
        super().__init__(editor)
        self.editor = editor
        self.library = library.draft()
        self.general = general
        self.brush = brush
        self.selected = selected
        self.restored = False
        self.label = label
        self.syncing = False
        self.compact = None
        self.arrangement = None
        grid = QGridLayout(self)
        self.grid = grid
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setColumnStretch(1, 1)
        self.picker = QComboBox()
        label.bind(self.picker.setAccessibleName, "Configuración", "Configuration")
        self.heading = label.widget(QLabel, "<b>Configuración</b>", "<b>Configuration</b>")
        self.add_button = QPushButton()
        self.add_button.setAutoDefault(False)
        self.add_button.setEnabled(not editor.read_only)
        self.add_button.clicked.connect(editor.add_image)
        label.bind(self.add_button.setAccessibleName, "Nueva mira con PNG", "New cursor from PNG")
        label.bind(
            self.add_button.setToolTip,
            "Agregá otra imagen como una mira con nombre. La anterior se conserva.",
            "Add another image as a named cursor. Your previous one is kept.",
        )
        self.actions = QWidget()
        buttons = QHBoxLayout(self.actions)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(6)
        self.create_button = QPushButton()
        self.rename_button = label.widget(QPushButton, "Renombrar…", "Rename…")
        self.delete_button = label.widget(QPushButton, "Eliminar", "Delete")
        for button, slot in (
            (self.create_button, self.create),
            (self.rename_button, self.rename),
            (self.delete_button, self.delete),
        ):
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        self.more = QToolButton()
        label.bind(self.more.setText, "Más", "More")
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.more)
        rename = menu.addAction(self.rename_button.text(), self.rename)
        label.bind(rename.setText, "Renombrar…", "Rename…")
        delete = menu.addAction(self.delete_button.text(), self.delete)
        label.bind(delete.setText, "Eliminar", "Delete")
        self.more.setMenu(menu)
        buttons.addWidget(self.more)
        self.slot_picker = QComboBox()
        label.bind(self.slot_picker.setAccessibleName, "Acceso directo", "Shortcut slot")
        self.slot_picker.addItem("", 0)
        label.bind(partial(self.slot_picker.setItemText, 0), "Sin acceso", "No slot")
        for number in SLOTS:
            self.slot_picker.addItem("", number)
            label.bind(
                partial(self.slot_picker.setItemText, number), f"Acceso {number}", f"Slot {number}"
            )
        label.bind(
            self.slot_picker.setToolTip,
            "Buscá MiraInk en los atajos de teclado de Krita para asignar una tecla a cada acceso.",
            "Search for MiraInk in Krita's keyboard shortcuts to bind a key to each slot.",
        )
        buttons.addWidget(self.slot_picker)
        self.link_picker = QComboBox()
        icon_for = lru_cache(maxsize=64)(thumbnail)
        for combo in (self.picker, self.link_picker):
            combo.setModel(PresetList(combo, icon_for))
            combo.setIconSize(QSize(24, 24))
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(5)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if brush:
            self.brush_label = label.widget(QLabel, "Pincel actual", "Current brush")
            self.title = BrushTitle(brush)
            label.bind(self.link_picker.setAccessibleName, "Mira del pincel", "Brush cursor")
        else:
            hint = label.widget(
                QLabel,
                "Abrí un dibujo para asignarle una mira al pincel activo.",
                "Open a document to assign a cursor to the current brush.",
            )
            self.hint = hint
            hint.setWordWrap(True)
        self.picker.currentIndexChanged.connect(self.select)
        self.slot_picker.currentIndexChanged.connect(self.set_slot)
        self.link_picker.currentIndexChanged.connect(self.assign)
        self.sync()
        self.reflow(False)

    def update_actions(self, compact, narrow):
        """ES: Ajusta los textos y el menú antes de medir los botones en el idioma elegido.
        EN: Update labels and the menu before measuring buttons in the selected language.
        """
        if (compact, narrow) == self.compact:
            return
        self.compact = (compact, narrow)
        self.add_button.setText(
            "+ PNG…" if narrow else self.label("Nueva con PNG…", "New from PNG…")
        )
        self.create_button.setText(
            self.label("Duplicar…", "Copy…") if narrow else self.label("Guardar como…", "Save as…")
        )
        self.create_button.setToolTip(
            self.label("Guardar una copia con otro nombre", "Save a copy with a new name")
        )
        self.rename_button.setVisible(not compact)
        self.delete_button.setVisible(not compact)
        self.more.setVisible(compact)

    def inline_width(self):
        """ES: Mide las cuatro columnas con la fuente y el estilo que usa Krita.
        EN: Measure all four columns with Krita's current font and style.
        """
        first = self.heading.minimumSizeHint().width()
        last = self.actions.minimumSizeHint().width()
        if self.brush:
            first = max(first, self.brush_label.minimumSizeHint().width())
            last = max(last, self.link_picker.minimumSizeHint().width())
        return (
            first
            + self.picker.minimumSizeHint().width()
            + self.add_button.minimumSizeHint().width()
            + last
            + 3 * self.grid.horizontalSpacing()
        )

    def reflow(self, compact, narrow=False, available=None):
        """ES: Apila los controles si no entran sin cambiar la selección o los vínculos.
        EN: Stack controls when needed without changing the selection or assignments.
        """
        self.update_actions(compact, narrow)
        stacked = compact or (available is not None and available < self.inline_width())
        if (stacked, narrow) == self.arrangement:
            return
        self.arrangement = (stacked, narrow)
        # ES: Con poco ancho, dejá una fila para la miniatura, el nombre y el botón de PNG.
        # EN: In narrow windows, reserve a row for the thumbnail, name and PNG button.
        picker_row = 1 if narrow else 0
        self.grid.addWidget(self.heading, 0, 0, 1, 3 if narrow else 1)
        self.grid.addWidget(self.picker, picker_row, 0 if narrow else 1, 1, 2 if narrow else 1)
        self.grid.addWidget(self.add_button, picker_row, 2)
        if stacked:
            self.grid.addWidget(self.actions, picker_row + 1, 0, 1, 3)
        else:
            self.grid.addWidget(self.actions, 0, 3)
        row = picker_row + 2 if stacked else 1
        if self.brush:
            self.grid.addWidget(self.brush_label, row, 0)
            self.grid.addWidget(self.title, row, 1, 1, 2)
            if stacked:
                self.grid.addWidget(self.link_picker, row + 1, 0, 1, 3)
            else:
                self.grid.addWidget(self.link_picker, row, 3)
        else:
            self.grid.addWidget(self.hint, row, 0, 1, 3 if stacked else 4)

    def sync(self):
        """ES: Refleja en los controles los nombres, el acceso elegido y la asignación permanente.
        EN: Show names, the selected slot and the permanent assignment in the controls.
        """
        self.syncing = True
        general_png = self.general.png if self.general.style == "png" else ""
        choices = [(0, "General", general_png)]
        unassigned = self.label("Sin asignar · usar General", "Unassigned · use General")
        links = [(0, unassigned, general_png)]
        for number, preset in self.library.items.items():
            slot = self.library.slot_for(number)
            text = f"{slot}  ·  {preset.name}" if slot else preset.name
            png = preset.settings.png if preset.settings.style == "png" else ""
            choices.append((number, text, png))
            links.append((number, self.label("Usar siempre  ·  ", "Always use  ·  ") + text, png))
        self.picker.model().populate(choices)
        self.link_picker.model().populate(links)
        self.picker.setCurrentIndex(self.picker.findData(self.selected))
        self.link_picker.setCurrentIndex(
            self.link_picker.findData(self.library.links.get(self.brush, 0))
        )
        self.slot_picker.setCurrentIndex(self.library.slot_for(self.selected))
        for widget in (self.rename_button, self.delete_button, self.slot_picker, self.more):
            widget.setEnabled(bool(self.selected))
        self.syncing = False
        if self.editor.ready:
            self.update_picture(self.editor.values())
            self.editor.update_dirty()

    def update_picture(self, cfg):
        """ES: Muestra la imagen en edición en ambos selectores sin modificar la biblioteca.
        EN: Show the image being edited in both dropdowns without changing the library.
        """
        if self.syncing or self.picker.currentData() != self.selected:
            return
        row = self.picker.currentIndex()
        png = cfg.png if cfg.style == "png" else ""
        for combo in (self.picker, self.link_picker):
            combo.model().update_picture(row, png)

    def stash(self):
        """ES: Conserva las ediciones pendientes al cambiar de configuración en el panel.
        EN: Keep pending edits when switching configurations in the panel.
        """
        cfg = self.editor.values()
        if self.selected:
            self.library.update(self.selected, cfg)
        else:
            self.general = cfg
        self.general = replace(self.general, enabled=cfg.enabled)

    def snapshot(self):
        """ES: Incluye la edición en pantalla sin modificar el borrador ni su configuración de origen.
        EN: Include the current edit without modifying the draft or the source configuration.
        """
        library = self.library.draft()
        cfg = self.editor.values()
        if self.selected:
            library.update(self.selected, cfg)
            cfg = replace(self.general, enabled=cfg.enabled)
        return cfg, library

    def apply_import(self, general, library, number, restore):
        """ES: Muestra la importación en el panel y espera la confirmación final de Guardar.
        EN: Display imported data in the panel and wait for the user to click Save.
        """
        self.general, self.library, self.selected = general, library, number
        self.restored |= restore
        cfg = library.items[number].settings if number else general
        self.editor.load_configuration(replace(cfg, enabled=general.enabled))
        self.sync()

    def load(self, number):
        """ES: Carga la configuración elegida y recupera su miniatura de forma independiente.
        EN: Load the selected configuration and retrieve its own thumbnail.
        """
        self.selected = number
        cfg = self.library.items[number].settings if number else self.general
        self.editor.load_configuration(replace(cfg, enabled=self.editor.enabled.isChecked()))
        self.sync()

    def select(self):
        """ES: Cambia de configuración sin alterar la asociación permanente del pincel.
        EN: Switch configurations without changing the permanent brush assignment.
        """
        if not self.syncing and self.picker.currentData() is not None:
            self.stash()
            self.load(self.picker.currentData())

    def assign(self):
        """ES: Vincula el pincel actual y abre el diseño asignado para poder probarlo.
        EN: Link the current brush and open its assigned design for testing.
        """
        if not self.syncing and self.brush and self.link_picker.currentData() is not None:
            self.stash()
            number = self.link_picker.currentData()
            self.library.assign(self.brush, number)
            self.load(number)

    def set_slot(self):
        """ES: Pide confirmación antes de cambiar un acceso ocupado por otra configuración.
        EN: Ask before changing a slot used by another configuration.
        """
        if self.syncing or not self.selected:
            return
        slot = self.slot_picker.currentData()
        if slot in self.library.slots:
            message = self.label(
                "Ese acceso ya está ocupado. ¿Querés intercambiar los accesos?",
                "That slot is in use. Swap shortcut slots?",
            )
            if (
                QMessageBox.question(
                    self,
                    "MiraInk",
                    message,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                != QMessageBox.StandardButton.Yes
            ):
                self.sync()
                return
        self.library.set_slot(self.selected, slot)
        self.sync()

    def ask_name(self, previous="", *, suggestion=""):
        """ES: Solicita un nombre único y deja corregirlo si ya se está usando.
        EN: Request a unique name and allow corrections if it is already in use.
        """
        text = previous or suggestion
        while True:
            text, ok = QInputDialog.getText(
                self,
                "MiraInk",
                self.label("Nombre de la nueva mira", "New cursor name")
                if suggestion
                else self.label("Nombre de la configuración", "Configuration name"),
                text=text,
            )
            if not ok:
                return None
            try:
                return self.library.unique(text, self.selected if previous else None)
            except ValueError:
                QMessageBox.warning(
                    self,
                    "MiraInk",
                    self.label(
                        "Elegí un nombre único de 1 a 60 caracteres. General está reservado.",
                        "Use a unique name with 1 to 60 characters. General is reserved.",
                    ),
                )

    def add_picture(self, settings):
        """ES: Agrega un PNG con nombre propio sin copiar rutas, vínculos ni ajustes anteriores.
        EN: Add a named PNG without copying paths, assignments or previous settings.
        """
        names = {p.name.casefold() for p in self.library.items.values()}
        title = self.label("Mira", "Cursor")
        index = 1
        while f"{title} {index}".casefold() in names:
            index += 1
        name = self.ask_name(suggestion=f"{title} {index}")
        if name:
            self.stash()
            self.load(self.library.create(name, settings))

    def create(self):
        """ES: Guarda una variante del diseño en pantalla sin sobrescribir la de origen.
        EN: Save a variation of the displayed design without overwriting its source.
        """
        name = self.ask_name()
        if name:
            number = self.library.create(name, self.editor.values())
            self.load(number)

    def rename(self):
        """ES: Cambia el nombre sin perder el acceso ni los pinceles vinculados.
        EN: Rename the cursor while keeping its slot and assigned brushes.
        """
        name = self.ask_name(self.library.items[self.selected].name)
        if name:
            self.library.rename(self.selected, name)
            self.sync()

    def delete(self):
        """ES: Informa cuántos pinceles se desvincularán y pide confirmación antes de borrar.
        EN: Report how many brushes will be unlinked and confirm before deletion.
        """
        count = list(self.library.links.values()).count(self.selected)
        message = self.label(
            f"¿Eliminar esta configuración? Los pinceles vinculados ({count}) volverán a General.",
            f"Delete this configuration? Linked brushes ({count}) will return to General.",
        )
        if (
            QMessageBox.question(
                self,
                "MiraInk",
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.library.delete(self.selected)
            self.load(self.library.resolve(self.brush))
