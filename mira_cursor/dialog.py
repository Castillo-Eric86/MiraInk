"""ES: Panel de configuración con vista previa y cambios locales hasta pulsar Guardar.
EN: Settings panel with a preview and local edits until Save is pressed.
"""

from dataclasses import replace
from pathlib import Path

from .file_menu import FileMenu
from .i18n import LANGUAGES, Language
from .images import import_png, restore_image
from .preset_panel import PresetPanel
from .presets import Library
from .qt import (
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QColor,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QEvent,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QIcon,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPoint,
    QPointF,
    QPushButton,
    QRectF,
    QScrollArea,
    QSize,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStyle,
    Qt,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from .render import make_cursor, render
from .settings import LIMITS, PALETTE, STYLES, Settings, parse_color

BLOCKED_MESSAGE = (
    "Sólo lectura. No se pudieron verificar las preferencias. Consultá la sección de recuperación del manual.",
    "Read only. Preferences could not be verified. See recovery in the manual.",
)


def save_error(error, label):
    """ES: Explica la causa de un guardado fallido sin mostrar rutas ni datos personales.
    EN: Explain the save failure without revealing paths or personal data.
    """
    reason = str(error)
    if reason == "changed":
        return label(
            "Otra instancia cambió las preferencias. No se sobrescribieron. Reiniciá Krita para cargar la última versión.",
            "Another instance changed the preferences. Nothing was overwritten. Restart Krita to load the latest version.",
        )
    if reason == "busy":
        return label(
            "Otra ventana está guardando. Volvé a intentarlo en unos segundos.",
            "Another window is saving. Try again in a few seconds.",
        )
    if reason == "blocked":
        return label(*BLOCKED_MESSAGE)
    if reason == "size":
        return label(
            "La colección supera los 32 MiB. Reducí la cantidad de imágenes.",
            "The collection exceeds 32 MiB. Reduce the number of images.",
        )
    return label(
        "No se pudo guardar. Revisá el espacio libre y los permisos de la carpeta de recursos de Krita.",
        "Could not save. Check free disk space and write permissions for the Krita resource folder.",
    )


class Preview(QWidget):
    """ES: Muestra la mira sobre dos fondos y permite probar el cursor al pasar por encima.
    EN: Show the reticle on two backgrounds and let the user try it by hovering.
    """

    frame = None
    hovering = False
    show_hotspot = False

    def __init__(self, label):
        """ES: Reserva espacio para ver la mira sobre fondos claros y oscuros.
        EN: Reserve space for the cursor on light and dark backgrounds.
        """
        super().__init__()
        self.setMinimumSize(240, 100)
        label.bind(self.setAccessibleName, "Vista previa", "Preview")

    def set_frame(self, frame):
        """ES: Actualiza el cursor que se puede probar sobre el panel.
        EN: Update the cursor that users can try in the panel.
        """
        self.frame = frame
        self.setCursor(make_cursor(frame))
        self.update()

    def enterEvent(self, event):
        """ES: Oculta las dos muestras fijas para probar el cursor real.
        EN: Hide both static samples so the user can try the actual cursor.
        """
        self.hovering = True
        self.update()

    def leaveEvent(self, event):
        """ES: Vuelve a mostrar las muestras al salir de la vista previa.
        EN: Show the samples again when the pointer leaves the preview.
        """
        self.hovering = False
        self.update()

    def paintEvent(self, event):
        """ES: Dibuja dos fondos de contraste y señala la punta de los PNG con un punto blanco.
        EN: Draw contrasting backgrounds and mark the PNG hotspot with a white dot.
        """
        with QPainter(self) as p:
            self.paint_preview(p)

    def paint_preview(self, p):
        """ES: Dibuja mientras el pintor está activo y permite liberarlo aunque falle el dibujo.
        EN: Draw while the painter is active and let it close even if drawing fails.
        """
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 9, 9)
        p.setClipPath(clip)
        width, height = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#F8F5EB"))
        p.fillRect(width // 2, 0, width, height, QColor("#192034"))
        for left, ink in ((0, "#D6D3CA"), (width // 2, "#414B62")):
            p.setPen(QColor(ink))
            for x in range(left + 8, left + width // 2, 16):
                for y in range(8, height, 16):
                    p.drawPoint(x, y)
        for offset, ink, weight in ((26, "#6858D3", 23), (0, "#FF8570", 7)):
            line = QPainterPath(QPointF(-10, height + offset - 35))
            line.cubicTo(
                width * 0.25,
                height - 130 + offset,
                width * 0.69,
                height + 54 + offset,
                width + 20,
                14 + offset,
            )
            p.setPen(QPen(QColor(ink), weight))
            p.drawPath(line)
        if self.frame and not self.hovering:
            image, point = self.frame
            for x in (width // 4, width * 3 // 4):
                top = QPoint(x - image.width() // 2, (height - image.height()) // 2)
                p.drawImage(top, image)
                if self.show_hotspot:
                    p.setPen(QPen(Qt.GlobalColor.black, 1))
                    p.setBrush(Qt.GlobalColor.white)
                    p.drawEllipse(top + point, 2, 2)


class SettingsDialog(QDialog):
    """ES: Edita una copia de las preferencias y mantiene una configuración por diseño.
    EN: Edit a copy of the preferences and keep settings for each design.
    """

    def __init__(
        self,
        parent,
        settings,
        image,
        library=None,
        brush=None,
        selected=0,
        storage=None,
        language="auto",
    ):
        """ES: Organiza la vista previa y dos columnas de controles con desplazamiento vertical.
        EN: Arrange the preview and two vertically scrollable columns of controls.
        """
        super().__init__(parent)
        label = self.label = Language(language)
        self.initial_language = label.mode
        self.initial_selected = selected
        self.language_only = False
        self.setWindowTitle("MiraInk[*]")
        self.storage = storage
        self.read_only = storage is not None and storage.blocked
        self.initial_general = settings
        self.initial_library = library or Library()
        self.layout_mode = None
        self.options_state = None
        self.icon_samples = {}
        self.setSizeGripEnabled(True)
        self.cfg = settings
        self.image = image
        self.numbers = {}
        self.rows = {}
        self.ready = False
        self.color = settings.color
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)
        head = QHBoxLayout()
        self.enabled = label.widget(QCheckBox, "Activar MiraInk", "Enable MiraInk")
        head.addWidget(self.enabled)
        self.pending = QLabel()
        self.hint = label.widget(QLabel, "Probá el cursor acá ↓", "Try the cursor here ↓")
        for caption in (self.pending, self.hint):
            # ES: La ayuda secundaria no debe imponer un ancho mínimo al achicar la ventana.
            # EN: Secondary hints must not impose a minimum width when resizing.
            caption.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            caption.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            head.addWidget(caption, 1)
        self.language_picker = QComboBox()
        self.language_picker.setAccessibleName("Idioma / Language")
        self.language_picker.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.language_picker.installEventFilter(self)
        label.bind(
            self.language_picker.setToolTip,
            "Idioma / Language · Auto usa el idioma de Qt. Guardá para recordar tu elección.",
            "Language / Idioma · Auto uses Qt's language. Click Save to remember your choice.",
        )
        for code, name in LANGUAGES.items():
            self.language_picker.addItem(name, code)
        self.language_picker.setCurrentIndex(self.language_picker.findData(label.mode))
        head.addWidget(self.language_picker)
        self.files = FileMenu(self, label)
        head.addWidget(self.files)
        layout.addLayout(head)
        self.presets = PresetPanel(self, self.initial_library, settings, brush, selected, label)
        if storage is not None and (storage.blocked or storage.recovered):
            notice = QLabel()
            if storage.blocked:
                label.bind(notice.setText, *BLOCKED_MESSAGE)
            else:
                label.bind(
                    notice.setText,
                    "Se recuperó la última copia válida. Al guardar se conservará el archivo dañado.",
                    "Recovered the last valid backup. Saving will preserve the damaged file.",
                )
            notice.setWordWrap(True)
            layout.addWidget(notice)
        self.preview = Preview(label)
        self.preview.setFixedHeight(124)
        layout.addWidget(self.preview)

        scroll = self.scroll = QScrollArea()
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        body = QWidget()
        content = QVBoxLayout(body)
        content.setContentsMargins(0, 2, 4, 3)
        content.setSpacing(12)
        content.addWidget(self.presets)
        columns = self.columns = QHBoxLayout()
        columns.setSpacing(18)
        self.designs = QWidget()
        self.designs.setLayout(self.make_styles())
        self.designs.layout().setContentsMargins(0, 0, 0, 0)
        columns.addWidget(self.designs)
        self.compact_design = QWidget()
        choice = QHBoxLayout(self.compact_design)
        choice.setContentsMargins(0, 0, 0, 0)
        choice.addWidget(label.widget(QLabel, "<b>Diseño</b>", "<b>Design</b>"))
        self.design_picker = QComboBox()
        label.bind(self.design_picker.setAccessibleName, "Diseño", "Design")
        self.design_picker.setIconSize(QSize(27, 27))
        for i in range(len(STYLES)):
            self.design_picker.addItem(self.group.button(i).text())
        self.design_picker.activated[int].connect(self.pick_design)
        choice.addWidget(self.design_picker, 1)
        content.addWidget(self.compact_design)
        content.addLayout(columns, 1)
        options = QVBoxLayout()
        options.setSpacing(7)
        columns.addLayout(options, 1)
        self.colors = self.make_colors()
        options.addWidget(self.colors)
        self.picture = self.make_picture()
        options.addWidget(self.picture)
        for key, title, suffix in (
            ("size", ("Tamaño", "Size"), " px"),
            ("opacity", ("Opacidad", "Opacity"), " %"),
            ("width", ("Grosor", "Thickness"), " px"),
            ("rotation", ("Rotación", "Rotation"), "°"),
            ("gap", ("Abertura", "Gap"), " px"),
            ("segments", ("Segmentos", "Segments"), ""),
            ("count", ("Cantidad", "Count"), ""),
            ("aspect", ("Ancho", "Width"), " %"),
            ("ratio", ("Proporción", "Ratio"), " %"),
            ("hot_x", ("Punta X", "Tip X"), " %"),
            ("hot_y", ("Punta Y", "Tip Y"), " %"),
        ):
            self.add_number(options, key, title, suffix)
        self.shapes = self.make_details()
        options.addWidget(self.shapes)
        options.addStretch()
        scroll.setWidget(body)
        scroll.setMinimumSize(280, 115)
        layout.addWidget(scroll, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        reset = self.reset_button = buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults)
        reset.clicked.connect(self.reset)
        self.save_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        label.bind(self.save_button.setText, "Guardar", "Save")
        self.save_button.setDefault(True)
        cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        label.bind(cancel.setText, "Cancelar", "Cancel")
        layout.addWidget(buttons)
        self.enabled.setChecked(settings.enabled)
        self.presets.load(selected)
        self.enabled.toggled.connect(self.update_dirty)
        self.language_picker.currentIndexChanged.connect(self.change_language)
        for widget in body.findChildren((QSlider, QSpinBox, QComboBox)):
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            widget.installEventFilter(self)
        self.reflow()
        screen = self.screen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.resize(
            min(max(884, self.fontMetrics().height() * 49), area.width() - 35),
            min(710, area.height() - 65),
        )

    def change_language(self):
        """ES: Traduce los controles existentes sin recargar la mira ni perder el borrador.
        EN: Translate existing controls without reloading the cursor or losing the draft.
        """
        self.label.select(self.language_picker.currentData())
        for i in range(len(STYLES)):
            self.design_picker.setItemText(i, self.group.button(i).text())
        for box, key in ((self.outline, "border"), (self.dot, "dot_size")):
            self.numbers[key][0].setAccessibleName(box.text())
        self.presets.sync()
        self.presets.compact = None
        self.layout_mode = None
        self.show_options(self.values())
        self.reflow()

    def pick_design(self, index):
        """ES: Usa el mismo botón de diseño en ambos modos y respeta la cancelación de un PNG.
        EN: Use the same design button in both layouts and handle canceled PNG selection.
        """
        button = self.group.button(index) if 0 <= index < len(STYLES) else None
        if button is not None:
            button.click()
        self.design_picker.setCurrentIndex(self.group.checkedId())

    def eventFilter(self, obj, event):
        """ES: Permite desplazar el panel sin cambiar medidas o pinceles con la rueda por accidente.
        EN: Allow scrolling without accidentally changing measurements or brushes.
        """
        if event.type() == QEvent.Type.Wheel and isinstance(obj, (QComboBox, QSpinBox, QSlider)):
            if not obj.hasFocus():
                event.ignore()
                return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        """ES: Recalcula la distribución sin crear nuevos controles ni perder el foco.
        EN: Recalculate the layout without recreating controls or losing focus.
        """
        super().resizeEvent(event)
        if self.ready:
            self.reflow()

    def reflow(self):
        """ES: Ajusta el panel al ancho, la altura y la escala del texto de Krita.
        EN: Adapt the panel to the window dimensions and Krita's text scale.
        """
        em = self.fontMetrics().height()
        width = self.width()
        compact = width < max(805, em * 34 + 125)
        narrow = width < max(530, em * 30)
        short = self.height() < 610
        tiny = width < max(415, em * 23)
        show_hint = width >= max(720, em * 40)
        # ES: Reservá el ancho de la barra para que su aparición no alterne la distribución.
        # EN: Reserve the scrollbar width so its appearance cannot toggle the layout.
        margin = 8 if narrow else 16
        body = self.scroll.widget().layout().contentsMargins()
        bar = self.scroll.verticalScrollBar().sizeHint().width()
        available = width - 2 * margin - body.left() - body.right() - bar
        self.presets.reflow(compact, narrow, available)
        mode = (compact, narrow, short, tiny, show_hint)
        if mode == self.layout_mode:
            return
        self.layout_mode = mode
        label = self.label
        self.preview.setFixedHeight(102 if short else 124)
        self.layout().setContentsMargins(margin, 10, margin, 10)
        self.designs.setVisible(not compact)
        self.compact_design.setVisible(compact)
        self.hint.setVisible(show_hint)
        self.files.setText(
            label("Archivo", "File") if narrow else label("Importar / exportar", "Import / export")
        )
        self.pending.setToolTip(label("Cambios sin guardar", "Unsaved changes"))
        self.pending.setText(
            "●"
            if tiny
            else label("Sin guardar", "Unsaved")
            if narrow
            else label("Cambios sin guardar", "Unsaved changes")
        )
        self.reset_button.setText(
            label("Restablecer", "Reset")
            if compact
            else label("Restablecer este diseño", "Reset this design")
        )
        self.color_title.setText("<b>Color</b>" if narrow else "<b>Color</b>  HEX / RGB")
        self.palette_grid.setSpacing(4 if not narrow else 3)
        cols = 9 if narrow else 18
        for i, btn in enumerate(self.swatches.values()):
            self.palette_grid.addWidget(btn, i // cols, i % cols)
        details = self.shapes.layout()
        for idx, (box, key) in enumerate(((self.outline, "border"), (self.dot, "dot_size"))):
            row, col = (idx, 0) if narrow else (0, idx * 2)
            details.addWidget(box, row, col)
            details.addWidget(self.numbers[key][0], row, col + 1)
        details.addWidget(self.rounded, 2 if narrow else 1, 0, 1, 2)
        details.addWidget(self.open_top, 3 if narrow else 1, 0 if narrow else 2, 1, 2)
        self.picture_row.setDirection(
            QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight
        )
        self.update_dirty()

    def dirty(self):
        """ES: Incluye la elección de idioma al preguntar si se descartan los cambios.
        EN: Include the language choice when asking whether to discard changes.
        """
        return self.label.mode != self.initial_language or self.cursor_changed()

    def cursor_changed(self):
        """ES: Compara el borrador completo y la mira en edición con los datos originales.
        EN: Compare the whole draft and the current cursor with the original settings.
        """
        panel = self.presets
        if panel.general != self.initial_general or panel.library != self.initial_library:
            return True
        original = panel.library.items[panel.selected].settings if panel.selected else panel.general
        return not self.error.isHidden() or self.values() != replace(
            original, enabled=self.initial_general.enabled
        )

    def update_dirty(self):
        """ES: Marca los cambios pendientes sin interrumpir la edición del usuario.
        EN: Indicate pending changes without interrupting editing.
        """
        if self.ready:
            dirty = self.dirty()
            self.setWindowModified(dirty)
            self.pending.setVisible(dirty)

    def load_configuration(self, cfg):
        """ES: Reemplaza la vista previa y todos los iconos al cambiar de configuración.
        EN: Replace the preview and all icons when switching configurations.
        """
        cfg, self.image = restore_image(cfg)
        self.fill(cfg)
        for style in STYLES:
            if style != cfg.style:
                self.update_icon(self.cfg.switch(style))

    def make_styles(self):
        """ES: Crea los botones de selección en el mismo orden que usa el atajo de teclado.
        EN: Create the selection buttons in keyboard shortcut order.
        """
        col = QVBoxLayout()
        heading = self.label.widget(QLabel, "<b>Diseño</b>", "<b>Design</b>")
        col.addWidget(heading)
        styles = QGridLayout()
        styles.setSpacing(5)
        self.group = QButtonGroup(self)
        names = (
            ("Cruz", "Cross"),
            ("Aro", "Ring"),
            ("Mira", "Target"),
            ("Rombo", "Diamond"),
            ("Esquinas", "Corners"),
            ("Estrella", "Star"),
            ("Ángulo", "Chevron"),
            ("Flechas", "Arrows"),
            ("Rayos", "Rays"),
            ("Polígono", "Polygon"),
            ("Órbita", "Orbit"),
            ("Imagen", "Image"),
        )
        for index, name in enumerate(names):
            btn = QToolButton()
            self.label.bind(btn.setText, *name)
            btn.setCheckable(True)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setIconSize(QSize(34, 34))
            btn.setMinimumSize(80, 68)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            btn.setStyleSheet(
                "QToolButton:checked {border:2px solid palette(highlight);"
                "border-radius:5px; background:palette(base)}"
            )
            self.group.addButton(btn, index)
            styles.addWidget(btn, index // 3, index % 3)
            btn.clicked.connect(self.choose_style)
        col.addLayout(styles)
        note = self.label.widget(
            QLabel, "Cada diseño conserva sus ajustes.", "Each design keeps its settings."
        )
        note.setWordWrap(True)
        col.addWidget(note)
        col.addStretch()
        return col

    def make_colors(self):
        """ES: Ofrece 36 muestras, un campo para pegar códigos y el selector de color del sistema.
        EN: Provide 36 swatches, a field for pasting codes and a system color picker.
        """
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        line = QHBoxLayout()
        self.code = QLineEdit()
        self.code.setMaxLength(64)
        self.code.setAccessibleName("Color HEX / RGB")
        self.code.setToolTip("#9DFF27 · #0CF · rgb(255, 60, 0) · 255, 60, 0")
        self.code.setPlaceholderText("#9DFF27")
        self.code.textChanged.connect(self.edit_color)
        self.code.editingFinished.connect(self.format_color)
        self.custom = self.label.widget(QPushButton, "Elegir…", "Choose…")
        self.custom.setAutoDefault(False)
        self.custom.clicked.connect(self.pick_color)
        self.color_title = QLabel("<b>Color</b>  HEX / RGB")
        line.addWidget(self.color_title)
        line.addWidget(self.code, 1)
        line.addWidget(self.custom)
        layout.addLayout(line)
        self.error = self.label.widget(
            QLabel,
            "Usá #FF4080 o tres valores de 0 a 255 separados por comas.",
            "Use #FF4080 or three values from 0 to 255 separated by commas.",
        )
        self.error.setWordWrap(True)
        self.error.setVisible(False)
        layout.addWidget(self.error)
        palette = self.palette_grid = QGridLayout()
        palette.setSpacing(4)
        self.swatches = {}
        for i, color in enumerate(PALETTE):
            btn = QToolButton()
            btn.setFixedSize(21, 21)
            btn.setToolTip(color)
            btn.setAccessibleName(color)
            btn.setCheckable(True)
            btn.setStyleSheet(
                "QToolButton {border-radius:10px; border:1px solid #838492;"
                "background:" + color + "} QToolButton:hover {border:2px solid palette(highlight)}"
                "QToolButton:checked {border:3px solid palette(highlight)}"
            )
            btn.clicked.connect(lambda checked, c=color: self.set_color(c))
            palette.addWidget(btn, i // 18, i % 18)
            self.swatches[color] = btn
        layout.addLayout(palette)
        return panel

    def make_details(self):
        """ES: Relaciona cada casilla de detalle con el tamaño del punto o del contorno.
        EN: Pair each detail checkbox with the size of the dot or outline.
        """
        panel = QWidget()
        grid = QGridLayout(panel)
        grid.setContentsMargins(0, 3, 0, 0)
        grid.setHorizontalSpacing(10)
        self.outline = self.label.widget(QCheckBox, "Contorno", "Outline")
        self.dot = self.label.widget(QCheckBox, "Punto central", "Center dot")
        self.rounded = self.label.widget(QCheckBox, "Puntas redondas", "Round tips")
        self.open_top = self.label.widget(QCheckBox, "Sin brazo superior", "Hide top arm")
        for column, (box, key) in enumerate(((self.outline, "border"), (self.dot, "dot_size"))):
            spin = QSpinBox()
            spin.setRange(*LIMITS[key])
            spin.setSuffix(" px")
            spin.setAccessibleName(box.text())
            spin.valueChanged.connect(self.update_frame)
            self.numbers[key] = (spin, None)
            grid.addWidget(box, 0, column * 2)
            grid.addWidget(spin, 0, column * 2 + 1)
        grid.addWidget(self.rounded, 1, 0, 1, 2)
        grid.addWidget(self.open_top, 1, 2, 1, 2)
        for box in (self.outline, self.dot, self.rounded, self.open_top):
            box.toggled.connect(self.update_frame)
        return panel

    def make_picture(self):
        """ES: Agrupa las acciones que trabajan con la miniatura del PNG elegido.
        EN: Group actions for the selected PNG thumbnail.
        """
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        row = self.picture_row = QHBoxLayout()
        for title, slot in (
            (("Reemplazar PNG…", "Replace PNG…"), self.pick_image),
            (("Centrar", "Center"), self.center),
            (("Quitar", "Remove"), self.remove_image),
        ):
            btn = self.label.widget(QPushButton, *title)
            btn.setAutoDefault(False)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        layout.addLayout(row)
        tip = self.label.widget(
            QLabel,
            "El punto blanco marca dónde pinta el pincel. Para conservar esta mira y "
            "agregar otra, usá el botón junto a Configuración.",
            "The white dot marks where the brush paints. To keep this cursor and "
            "add another one, use the button next to Configuration.",
        )
        tip.setWordWrap(True)
        layout.addWidget(tip)
        return panel

    def add_number(self, layout, key, title, suffix):
        """ES: Sincroniza el deslizador con la entrada numérica y reserva un centro exacto para la mira.
        EN: Synchronize the slider and numeric input while keeping a precise center.
        """
        panel = QWidget()
        row = QHBoxLayout(panel)
        row.setContentsMargins(0, 0, 0, 0)
        caption = self.label.widget(QLabel, *title)
        caption.setFixedWidth(self.fontMetrics().horizontalAdvance("Ancho del aro   "))
        slider = QSlider(Qt.Orientation.Horizontal)
        spin = QSpinBox()
        is_size = key == "size"
        lo, hi = LIMITS[key]
        if is_size:
            slider.setRange(lo // 2, hi // 2)
            slider.valueChanged.connect(lambda n: spin.setValue(n * 2 + 1))
            spin.valueChanged.connect(lambda n: slider.setValue(n // 2))
            spin.editingFinished.connect(lambda: spin.setValue(spin.value() | 1))
        else:
            slider.setRange(lo, hi)
            slider.valueChanged.connect(spin.setValue)
            spin.valueChanged.connect(slider.setValue)
        spin.setRange(lo, hi)
        spin.setSingleStep(2 if is_size else 1)
        spin.setSuffix(suffix)
        spin.setMinimumWidth(78)
        spin.setKeyboardTracking(False)
        self.label.bind(spin.setAccessibleName, *title)
        self.label.bind(slider.setAccessibleName, *title)
        spin.valueChanged.connect(self.update_frame)
        self.numbers[key] = (spin, slider)
        self.rows[key] = (panel, caption)
        row.addWidget(caption)
        row.addWidget(slider)
        row.addWidget(spin)
        layout.addWidget(panel)

    def accept(self):
        """ES: Confirma los cambios sólo al terminar la escritura y conserva el panel si falla.
        EN: Confirm changes only after writing succeeds and leave the panel open on failure.
        """
        if self.read_only:
            return
        if self.save_button.isEnabled():
            self.language_only = (
                self.label.mode != self.initial_language
                and self.initial_selected == self.presets.selected
                and not self.presets.restored
                and not self.cursor_changed()
            )
            if self.language_only:
                super().accept()
                return
            self.presets.stash()
            if self.storage is not None:
                try:
                    self.storage.save(self.presets.general, self.presets.library)
                except OSError as error:
                    QMessageBox.warning(self, "MiraInk", save_error(error, self.label))
                    return
            super().accept()
        else:
            self.code.setFocus()

    def reject(self):
        """ES: Pide confirmación si se cierra el panel con cambios todavía sin guardar.
        EN: Ask for confirmation when closing the panel with unsaved changes.
        """
        if self.isVisible() and self.ready and self.dirty():
            answer = QMessageBox.question(
                self,
                "MiraInk",
                self.label("¿Descartar los cambios sin guardar?", "Discard unsaved changes?"),
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                return
        super().reject()

    def reset(self):
        """ES: Vuelve a los valores iniciales del diseño seleccionado sin perder el resto.
        EN: Reset the selected design to its defaults while preserving the others.
        """
        self.fill(self.values().reset_style())

    def fill(self, settings):
        """ES: Carga un diseño de una sola vez para evitar redibujos con valores incompletos.
        EN: Load a design in one step to avoid redrawing incomplete values.
        """
        self.ready = False
        self.cfg = settings
        self.enabled.setChecked(settings.enabled)
        for key in ("dot", "outline", "rounded", "open_top"):
            getattr(self, key).setChecked(getattr(settings, key))
        self.group.button(STYLES.index(settings.style)).setChecked(True)
        self.design_picker.setCurrentIndex(STYLES.index(settings.style))
        for key, (spin, _slider) in self.numbers.items():
            spin.setValue(getattr(settings, key))
        self.ready = True
        self.set_color(settings.color)

    def update_icon(self, cfg):
        """ES: Muestra una versión reducida de la forma, con el color que eligió el usuario.
        EN: Show a small version of the shape in the user's chosen color.
        """
        sample = None
        if cfg.style == "png" and self.image is None:
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton)
        else:
            sample = replace(
                cfg,
                enabled=True,
                profiles={},
                png=cfg.png if cfg.style == "png" else "",
                size=31,
                width=min(cfg.width, 3),
                gap=min(cfg.gap, 5),
                opacity=100,
                border=1,
                dot_size=min(cfg.dot_size, 5),
            )
            if self.icon_samples.get(cfg.style) == sample:
                return
            icon = QIcon(QPixmap.fromImage(render(sample, self.image)[0]))
        self.icon_samples[cfg.style] = sample
        index = STYLES.index(cfg.style)
        self.group.button(index).setIcon(icon)
        self.design_picker.setItemIcon(index, icon)

    def set_color(self, color):
        """ES: Sincroniza el campo de texto con el selector, incluso al repetir el mismo color.
        EN: Keep the text field and picker in sync even when the same color is selected again.
        """
        self.code.blockSignals(True)
        self.code.setText(color.upper())
        self.code.blockSignals(False)
        self.edit_color(self.code.text())

    def edit_color(self, text):
        """ES: Conserva la última vista válida mientras se escribe y bloquea el guardado de errores.
        EN: Keep the last valid preview while typing and prevent saving invalid input.
        """
        color = parse_color(text)
        self.error.setVisible(color is None)
        self.code.setStyleSheet("" if color else "border:1px solid #E86E61;")
        self.save_button.setEnabled(color is not None and not self.read_only)
        self.presets.setEnabled(color is not None)
        self.files.setEnabled(color is not None)
        self.design_picker.setEnabled(color is not None)
        for btn in self.group.buttons():
            btn.setEnabled(color is not None)
        if color is None:
            self.update_dirty()
            return
        self.color = color
        for value, btn in self.swatches.items():
            btn.setChecked(value == color)
        swatch = QPixmap(16, 16)
        swatch.fill(QColor(color))
        self.custom.setIcon(QIcon(swatch))
        self.update_frame()

    def format_color(self):
        """ES: Deja el código en formato HEX para que resulte fácil copiarlo.
        EN: Format the code as HEX for easy copying.
        """
        if self.save_button.isEnabled() and self.code.text() != self.color:
            self.set_color(self.color)

    def pick_color(self):
        """ES: Abre la paleta de Qt y respeta el color anterior si se cancela la elección.
        EN: Open the Qt color picker and retain the previous color if canceled.
        """
        value = QColorDialog.getColor(QColor(self.color), self, "Color")
        if value.isValid():
            self.set_color(value.name())

    def choose_style(self):
        """ES: Cambia de diseño sin perder ajustes y revierte el cambio si se cancela la carga.
        EN: Switch designs without losing settings and undo the switch if loading is canceled.
        """
        style = STYLES[self.group.checkedId()]
        if style == "png" and self.image is None:
            if not self.pick_image():
                self.group.button(STYLES.index(self.cfg.style)).setChecked(True)
            return
        if style != self.cfg.style:
            self.fill(self.values().switch(style))

    def center(self):
        """ES: Ubica la punta en el centro de la imagen, aunque el PNG sea rectangular.
        EN: Place the hotspot at the image center even for rectangular PNGs.
        """
        for key in ("hot_x", "hot_y"):
            self.numbers[key][0].setValue(50)

    def remove_image(self):
        """ES: Descarta la miniatura del panel y vuelve a la cruz guardada.
        EN: Remove the thumbnail from the panel and return to the saved cross.
        """
        cfg = self.values().reset_style().switch("cross")
        self.image = None
        self.fill(replace(cfg, png=""))
        self.update_icon(self.cfg.switch("png"))

    def read_image(self):
        """ES: Valida el PNG antes de cambiar la selección o pedir un nombre.
        EN: Validate the PNG before changing the selection or asking for a name.
        """
        examples = Path(__file__).resolve().parent / "examples"
        path, _ = QFileDialog.getOpenFileName(
            self, self.label("Elegí un PNG", "Choose a PNG"), str(examples), "PNG (*.png *.PNG)"
        )
        if not path:
            return None
        try:
            return import_png(path)
        except (ValueError, OSError):
            QMessageBox.warning(
                self,
                "MiraInk",
                self.label(
                    "No se pudo leer la imagen. Usá un PNG estático con píxeles visibles, "
                    "de hasta 1024 × 1024 y 2 MiB.",
                    "Cannot read image. Use a static PNG with visible pixels, up to "
                    "1024 × 1024 and 2 MiB.",
                ),
            )
            return None

    def add_image(self):
        """ES: Crea una mira independiente y conserva la edición anterior en el borrador.
        EN: Create a separate cursor and keep the previous edits in the draft.
        """
        if self.read_only:
            return
        loaded = self.read_image()
        if loaded is None:
            return
        png, _ = loaded
        self.presets.add_picture(Settings(style="png", png=png))

    def pick_image(self):
        """ES: Reemplaza sólo la imagen de esta configuración y centra su punta.
        EN: Replace only this configuration's image and center its hotspot.
        """
        loaded = self.read_image()
        if loaded is None:
            return False
        png, self.image = loaded
        self.fill(replace(self.values().switch("png"), png=png, hot_x=50, hot_y=50))
        return True

    def values(self):
        """ES: Reúne los valores del panel sin modificar la configuración de Krita.
        EN: Collect panel values without modifying Krita's preferences.
        """
        values = {key: pair[0].value() for key, pair in self.numbers.items()}
        values["size"] |= 1
        return replace(
            self.cfg,
            enabled=self.enabled.isChecked(),
            color=self.color,
            dot=self.dot.isChecked(),
            outline=self.outline.isChecked(),
            rounded=self.rounded.isChecked(),
            open_top=self.open_top.isChecked(),
            **values,
        )

    def show_options(self, cfg):
        """ES: Muestra los controles que modifican la geometría de la mira elegida.
        EN: Show the controls that affect the selected cursor shape.
        """
        style = cfg.style
        picture = style == "png"
        self.picture.setVisible(picture)
        self.colors.setVisible(not picture)
        self.shapes.setVisible(not picture)
        self.open_top.setVisible(style == "cross")
        segmented = style == "ring" and cfg.segments > 1
        self.rounded.setVisible(
            segmented or style in ("cross", "target", "corners", "rays", "arrows", "chevron")
        )
        self.numbers["border"][0].setEnabled(cfg.outline)
        self.numbers["dot_size"][0].setEnabled(cfg.dot)
        visible = {"size", "opacity"}
        if picture:
            visible.update(("hot_x", "hot_y"))
        else:
            visible.add("width")
            if style != "ring" or segmented:
                visible.add("rotation")
            if style == "ring":
                visible.add("segments")
            if style == "diamond":
                visible.add("aspect")
            if style in ("cross", "rays", "target", "arrows"):
                visible.add("gap")
        counts = {
            "star": ("Puntas", "Points"),
            "polygon": ("Lados", "Sides"),
            "rays": ("Rayos", "Rays"),
            "orbit": ("Puntos", "Dots"),
        }
        proportions = {
            "target": ("Radio del aro", "Ring radius"),
            "star": ("Radio interno", "Inner radius"),
            "corners": ("Largo", "Length"),
            "chevron": ("Ángulo", "Angle"),
            "arrows": ("Ancho", "Width"),
        }
        if segmented:
            proportions["ring"] = ("Longitud", "Arc length")
        for key, captions in (("count", counts), ("ratio", proportions)):
            if style in captions:
                visible.add(key)
                title = self.label(*captions[style])
                self.rows[key][1].setText(title)
                for widget in self.numbers[key]:
                    widget.setAccessibleName(title)
        self.numbers["ratio"][0].setSuffix("°" if style == "chevron" else " %")
        for key, (panel, _) in self.rows.items():
            panel.setVisible(key in visible)

    def update_frame(self):
        """ES: Actualiza únicamente la vista previa y el botón activo mientras se ajusta el diseño.
        EN: Update only the preview and active button while adjusting the design.
        """
        if not self.ready:
            return
        cfg = self.values()
        options = (cfg.style, cfg.segments > 1, cfg.outline, cfg.dot)
        if options != self.options_state:
            self.show_options(cfg)
            self.options_state = options
        self.preview.show_hotspot = cfg.style == "png"
        self.preview.set_frame(render(cfg, self.image))
        self.update_icon(cfg)
        self.presets.update_picture(cfg)
        self.update_dirty()
