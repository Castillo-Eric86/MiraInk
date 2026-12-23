"""ES: Entorno de pruebas de Qt sin ventanas visibles.
EN: Qt test environment with no visible windows.
"""

import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mira_cursor.qt import QApplication, QFont, QFontDatabase, QtCore

app = QApplication.instance() or QApplication([])


class PanelTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """ES: Carga una fuente local si Qt arranca sin catálogo en las pruebas sin pantalla.
        EN: Load a local font if headless Qt starts without a font catalog.
        """
        if app.platformName() != "offscreen":
            return
        # ES: Qt 6 ofrece el catálogo a través de métodos estáticos.
        # EN: Qt 6 exposes the font catalog through static methods.
        database = QFontDatabase if QtCore.QT_VERSION_STR.startswith("6.") else QFontDatabase()
        if database.families():
            return
        candidates = (
            [Path(os.environ["WINDIR"]) / "Fonts" / "segoeui.ttf"]
            if os.name == "nt"
            else [
                Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
                Path("/System/Library/Fonts/Helvetica.ttc"),
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
            ]
        )
        for path in candidates:
            if not path.is_file():
                continue
            font_id = QFontDatabase.addApplicationFont(str(path))
            if font_id >= 0:
                cls.addClassCleanup(QFontDatabase.removeApplicationFont, font_id)
                families = QFontDatabase.applicationFontFamilies(font_id)
                if families:
                    cls.addClassCleanup(app.setFont, app.font())
                    app.setFont(QFont(families[0], 10))
                    break
