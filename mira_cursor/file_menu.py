"""ES: Menú de intercambio y respaldo del panel de MiraInk.
EN: Sharing and backup menu for the MiraInk panel.
"""

from pathlib import Path

from .presets import Library, Preset
from .qt import QFileDialog, QMenu, QMessageBox, QToolButton
from .transfer import BACKUP, SHARE, export_file, merge, read_file

FILTER = "MiraInk (*.mira)"
FILE_ERRORS = (OSError, ValueError, TypeError, RecursionError, OverflowError)


class FileMenu(QToolButton):
    """ES: Permite compartir diseños o recuperar una colección desde el mismo panel.
    EN: Share designs or restore a collection from the same panel.
    """

    def __init__(self, editor, label):
        """ES: Prepara las acciones de archivo para los modos amplio y compacto.
        EN: Set up file actions for wide and compact layouts.
        """
        super().__init__(editor)
        self.editor = editor
        self.label = label
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        for setter in (self.setToolTip, self.setAccessibleName):
            label.bind(
                setter,
                "Importar, exportar y hacer copias de seguridad",
                "Import, export and back up",
            )
        menu = QMenu(self)
        self.import_action = menu.addAction("", self.open_file)
        label.bind(self.import_action.setText, "Importar archivo…", "Import file…")
        self.import_action.setEnabled(not editor.read_only)
        menu.addSeparator()
        current = menu.addAction("", lambda: self.save_file("current"))
        label.bind(current.setText, "Exportar mira actual…", "Export current cursor…")
        self.all_action = menu.addAction("", lambda: self.save_file("all"))
        label.bind(
            self.all_action.setText,
            "Exportar todas las miras con nombre…",
            "Export all named cursors…",
        )
        menu.addSeparator()
        backup = menu.addAction("", lambda: self.save_file(BACKUP))
        label.bind(backup.setText, "Crear copia de seguridad…", "Create backup…")
        menu.aboutToShow.connect(self.refresh)
        self.setMenu(menu)

    def refresh(self):
        """ES: Habilita la exportación del conjunto cuando hay configuraciones con nombre.
        EN: Enable collection export when named configurations exist.
        """
        self.all_action.setEnabled(bool(self.editor.presets.library.items))

    def confirm(self, message):
        """ES: Pide una confirmación explícita antes de incorporar o reemplazar datos.
        EN: Request explicit confirmation before adding or replacing data.
        """
        return (
            QMessageBox.question(
                self,
                "MiraInk",
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        )

    def show_error(self, error, writing=False):
        """ES: Explica el problema sin exponer rutas privadas ni datos del archivo.
        EN: Explain the problem without revealing private paths or file contents.
        """
        if str(error) == "size":
            text = self.label(
                "La colección supera los 32 MiB. Probá con menos miras.",
                "The collection exceeds 32 MiB. Try fewer cursors.",
            )
        elif writing:
            text = self.label(
                "No se pudo exportar. Revisá las imágenes, el espacio libre y los permisos de destino.",
                "Export failed. Check the images, free space and destination permissions.",
            )
        elif str(error) == "version":
            text = self.label(
                "Esta versión del formato .mira no es compatible.",
                "This .mira format version is unsupported.",
            )
        else:
            text = self.label(
                "No se pudo importar. Revisá que el archivo .mira esté completo y sea válido. Tus ajustes se conservaron.",
                "Import failed. Check that the .mira file is complete and valid. Your settings are unchanged.",
            )
        QMessageBox.warning(self, "MiraInk", text)

    def save_file(self, mode):
        """ES: Exporta el borrador actual sin confirmar los cambios en las preferencias locales.
        EN: Export the current draft without committing changes to local preferences.
        """
        panel = self.editor.presets
        general, library = panel.snapshot()
        backup = mode == BACKUP
        if mode == "current":
            name = (
                library.items[panel.selected].name
                if panel.selected
                else self.label("Mi mira", "My cursor")
            )
            library = Library(items={1: Preset(name, self.editor.values())}, last_id=1)
        if not backup and not library.items:
            return
        title = (
            self.label("Crear copia de seguridad", "Create backup")
            if backup
            else self.label("Exportar para compartir", "Export for sharing")
        )
        default = "MiraInk-backup.mira" if backup else "MiraInk.mira"
        path, _ = QFileDialog.getSaveFileName(
            self, title, default, FILTER, options=QFileDialog.Option.DontConfirmOverwrite
        )
        if not path:
            return
        dest = Path(path if path.lower().endswith(".mira") else path + ".mira")
        try:
            if dest.exists() and not self.confirm(
                self.label(
                    "Ya existe un archivo con ese nombre. ¿Querés reemplazarlo?",
                    "A file with that name already exists. Replace it?",
                )
            ):
                return
            export_file(dest, BACKUP if backup else SHARE, general, library)
        except FILE_ERRORS as error:
            self.show_error(error, True)
            return
        message = (
            self.label(
                "Copia creada. Incluye tus imágenes y datos de pinceles. Para compartir, usá las opciones de exportación.",
                "Backup created. It contains your images and brush details. Use the export options for sharing.",
            )
            if backup
            else self.label(
                "Exportación lista para compartir. Incluye las miras elegidas y sus imágenes visibles.",
                "Ready to share. The file includes the selected cursors and their visible images.",
            )
        )
        QMessageBox.information(self, "MiraInk", message)

    def open_file(self):
        """ES: Incorpora miras o restaura una copia después de validar y confirmar la operación.
        EN: Add cursors or restore a backup after validation and confirmation.
        """
        if self.editor.read_only:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, self.label("Importar archivo", "Import file"), "", FILTER
        )
        if not path:
            return
        panel = self.editor.presets
        try:
            kind, general, library = read_file(path)
            count = len(library.items)
            if kind == BACKUP:
                links = len(library.links)
                message = self.label(
                    f"Esta copia contiene General, {count} miras y {links} asignaciones. ¿Querés reemplazar el borrador completo, incluidos los cambios sin guardar? Podés cancelar el panel antes de pulsar Guardar.",
                    f"This backup contains General, {count} cursors and {links} assignments. Replace the entire draft, including unsaved edits? You can cancel the panel before clicking Save.",
                )
                if not self.confirm(message):
                    return
                number = library.resolve(panel.brush)
            else:
                message = self.label(
                    f"Configuraciones para agregar ({count}). Los nombres repetidos recibirán un número. ¿Querés continuar y revisarlas antes de guardar?",
                    f"Configurations to add ({count}). Duplicate names will be numbered. Continue and review them before saving?",
                )
                if not self.confirm(message):
                    return
                general, current = panel.snapshot()
                library, number = merge(general, current, library)
        except FILE_ERRORS as error:
            self.show_error(error)
            return
        panel.apply_import(general, library, number, kind == BACKUP)
        self.editor.scroll.verticalScrollBar().setValue(0)
        panel.picker.setFocus()
