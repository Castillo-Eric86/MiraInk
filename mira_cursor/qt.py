"""ES: Usá la versión de Qt que ya cargó Krita en este proceso.
EN: Use the Qt version Krita already loaded in this process.
"""

import sys
from importlib.util import find_spec


def _binding():
    """ES: Evita mezclar bibliotecas nativas y detecta Qt en pruebas sin Krita.
    EN: Avoid mixing native libraries and detect Qt in tests outside Krita.
    """
    loaded = [name for name in ("PyQt5", "PyQt6") if name + ".QtCore" in sys.modules]
    if len(loaded) > 1:
        raise ImportError("MiraInk: conflicting Qt versions")
    if loaded:
        return loaded[0]
    if "PyQt5" in sys.modules:
        return "PyQt5"
    return "PyQt6" if find_spec("PyQt6") is not None else "PyQt5"


if _binding() == "PyQt6":
    from PyQt6 import QtCore, QtGui, QtWidgets
    from PyQt6 import sip as sip
else:
    from PyQt5 import QtCore, QtGui, QtWidgets
    from PyQt5 import sip as sip


QAbstractListModel = QtCore.QAbstractListModel
QBuffer = QtCore.QBuffer
QEvent = QtCore.QEvent
QIODevice = QtCore.QIODevice
QLocale = QtCore.QLocale
QLockFile = QtCore.QLockFile
QObject = QtCore.QObject
QPoint = QtCore.QPoint
QPointF = QtCore.QPointF
QRectF = QtCore.QRectF
QSaveFile = QtCore.QSaveFile
QSize = QtCore.QSize
QStandardPaths = QtCore.QStandardPaths
QTimer = QtCore.QTimer
Qt = QtCore.Qt
pyqtSignal = QtCore.pyqtSignal

QColor = QtGui.QColor
QCursor = QtGui.QCursor
QEnterEvent = QtGui.QEnterEvent
QFont = QtGui.QFont
QFontDatabase = QtGui.QFontDatabase
QIcon = QtGui.QIcon
QImage = QtGui.QImage
QKeyEvent = QtGui.QKeyEvent
QPainter = QtGui.QPainter
QPainterPath = QtGui.QPainterPath
QPen = QtGui.QPen
QPixmap = QtGui.QPixmap

QApplication = QtWidgets.QApplication
QBoxLayout = QtWidgets.QBoxLayout
QButtonGroup = QtWidgets.QButtonGroup
QCheckBox = QtWidgets.QCheckBox
QColorDialog = QtWidgets.QColorDialog
QComboBox = QtWidgets.QComboBox
QDialog = QtWidgets.QDialog
QDialogButtonBox = QtWidgets.QDialogButtonBox
QFileDialog = QtWidgets.QFileDialog
QGridLayout = QtWidgets.QGridLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QInputDialog = QtWidgets.QInputDialog
QLabel = QtWidgets.QLabel
QLineEdit = QtWidgets.QLineEdit
QMainWindow = QtWidgets.QMainWindow
QMdiArea = QtWidgets.QMdiArea
QMenu = QtWidgets.QMenu
QMessageBox = QtWidgets.QMessageBox
QPushButton = QtWidgets.QPushButton
QScrollArea = QtWidgets.QScrollArea
QSizePolicy = QtWidgets.QSizePolicy
QSlider = QtWidgets.QSlider
QSpinBox = QtWidgets.QSpinBox
QStyle = QtWidgets.QStyle
QToolButton = QtWidgets.QToolButton
QVBoxLayout = QtWidgets.QVBoxLayout
QWidget = QtWidgets.QWidget
