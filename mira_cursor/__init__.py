"""ES: Registro de MiraInk para Krita 5.3 y Krita 6.
EN: Register MiraInk for Krita 5.3 and Krita 6.
"""

__version__ = "0.9"

# ES: Las pruebas pueden importar el dibujo y los ajustes fuera de Krita.
# EN: Tests can import rendering and settings outside Krita.
try:
    from krita import Krita
except ModuleNotFoundError as exc:
    if exc.name != "krita":
        raise
else:
    from .extension import MiraExtension

    _app = Krita.instance()
    _app.addExtension(MiraExtension(_app))
