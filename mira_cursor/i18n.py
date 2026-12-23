"""ES: Idioma de MiraInk, independiente de las miras y del resto de Krita.
EN: MiraInk's language, independent of saved cursors and the rest of Krita.
"""

from .presets import GROUP
from .qt import QLocale

LANGUAGE_KEY = "language"
LANGUAGES = {"auto": "Auto", "es": "Español", "en": "English"}


class Language:
    """ES: Cada panel puede probar un idioma sin modificar otras ventanas.
    EN: Each panel can preview a language without changing other windows.
    """

    def __init__(self, mode="auto"):
        """ES: Prepara una lista de textos fijos que se actualizan al cambiar el idioma.
        EN: Prepare a list of static captions to refresh when the language changes.
        """
        self._bindings = []
        self.select(mode)

    @classmethod
    def load(cls, app):
        """ES: Lee la preferencia de este equipo sin incluirla en los archivos .mira.
        EN: Read this computer's preference without including it in .mira files.
        """
        return cls(app.readSetting(GROUP, LANGUAGE_KEY, "auto"))

    def save(self, app):
        """ES: Guarda sólo el código de idioma en las preferencias locales del complemento.
        EN: Save only the language code in the plugin's local preferences.
        """
        app.writeSetting(GROUP, LANGUAGE_KEY, self.mode)

    def select(self, mode):
        """ES: Usa el idioma de Qt en modo automático sin cambiar la configuración global.
        EN: Use Qt's language in automatic mode without changing global settings.
        """
        self.mode = mode if isinstance(mode, str) and mode in LANGUAGES else "auto"
        self.spanish = self.mode == "es" or (
            self.mode == "auto" and QLocale().language() == QLocale.Language.Spanish
        )
        for setter, es, en in self._bindings:
            setter(self(es, en))

    def __call__(self, es, en):
        """ES: Elige la traducción de un texto que se genera al usar el panel.
        EN: Pick the translation of text generated while using the panel.
        """
        return es if self.spanish else en

    def bind(self, setter, es, en):
        """ES: Actualiza un texto o una ayuda ahora y cada vez que cambie el idioma.
        EN: Update a caption or tooltip now and whenever the language changes.
        """
        self._bindings.append((setter, es, en))
        setter(self(es, en))

    def widget(self, factory, es, en):
        """ES: Crea un control con texto traducible y conserva su estado al traducirlo.
        EN: Create a widget with a translatable caption and keep its state on translation.
        """
        control = factory()
        self.bind(control.setText, es, en)
        return control
