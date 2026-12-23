"""ES: Configuraciones con nombre, accesos directos y asignaciones a pinceles.
EN: Named configurations, shortcut slots and brush assignments.
"""

import json
import unicodedata
from dataclasses import dataclass, field, replace

from .settings import Settings

GROUP = "MiraCursor"
INDEX = "presets_v1"
SLOTS = range(1, 11)


def clean_name(text):
    """ES: Normaliza los espacios y evita nombres vacíos, ambiguos o con caracteres de control.
    EN: Normalize spacing and reject empty, ambiguous or control-filled names.
    """
    if not isinstance(text, str):
        raise ValueError("name")
    name = unicodedata.normalize("NFC", " ".join(text.split()))
    if not name or len(name) > 60 or not name.isprintable() or name.casefold() == "general":
        raise ValueError("name")
    return name


def brush_key(resource):
    """ES: Distingue pinceles por nombre y archivo sin guardar la carpeta de origen.
    EN: Identify brushes by name and filename without storing the source directory.
    """
    if resource is None:
        return None
    name = resource.name() or ""
    filename = (resource.filename() or "").replace("\\", "/").rsplit("/", 1)[-1]
    return (name, filename) if name or filename else None


@dataclass(frozen=True)
class Preset:
    """ES: Une un nombre visible con una copia independiente de los ajustes de la mira.
    EN: Pair a display name with an independent copy of the cursor settings.
    """

    name: str
    settings: Settings


@dataclass
class Library:
    """ES: El identificador interno conserva los vínculos cuando se cambia el nombre.
    EN: The internal identifier preserves links when a configuration is renamed.
    """

    items: dict = field(default_factory=dict)
    links: dict = field(default_factory=dict)
    slots: dict = field(default_factory=dict)
    last_id: int = field(default=0, compare=False)

    def draft(self):
        """ES: Crea una copia para editar en el panel sin afectar al lienzo antes de guardar.
        EN: Make an editable copy so the canvas stays unchanged until saving.
        """
        return Library(self.items.copy(), self.links.copy(), self.slots.copy(), self.last_id)

    def unique(self, name, exclude=None):
        """ES: Evita duplicados aunque sólo cambien las mayúsculas o la normalización Unicode.
        EN: Prevent duplicates even if only capitalization or Unicode normalization differs.
        """
        name = clean_name(name)
        if any(
            i != exclude and p.name.casefold() == name.casefold() for i, p in self.items.items()
        ):
            raise ValueError("duplicate")
        return name

    def create(self, name, settings):
        """ES: Copia el diseño actual sin incluir otras formas ni imágenes ajenas a la elegida.
        EN: Copy the current design without other shapes or unrelated images.
        """
        name = self.unique(name)
        # ES: Una ventana todavía abierta puede conservar el identificador de una mira eliminada.
        # EN: An open window may still hold the identifier of a deleted cursor.
        self.last_id += 1
        number = self.last_id
        snapshot = replace(
            settings, enabled=True, profiles={}, png=settings.png if settings.style == "png" else ""
        )
        self.items[number] = Preset(name, snapshot)
        for slot in SLOTS:
            if slot not in self.slots:
                self.slots[slot] = number
                break
        return number

    def rename(self, number, name):
        """ES: Cambia únicamente el nombre visible.
        EN: Change only the displayed name.
        """
        self.items[number] = replace(self.items[number], name=self.unique(name, number))

    def update(self, number, settings):
        """ES: Actualiza una mira compartida sin copiar el interruptor global del complemento.
        EN: Update a shared cursor without copying the global enable switch.
        """
        self.items[number] = replace(self.items[number], settings=replace(settings, enabled=True))

    def delete(self, number):
        """ES: Libera los accesos y devuelve los pinceles asociados a la configuración general.
        EN: Release slots and return linked brushes to the general configuration.
        """
        del self.items[number]
        self.links = {k: v for k, v in self.links.items() if v != number}
        self.slots = {k: v for k, v in self.slots.items() if v != number}

    def assign(self, key, number):
        """ES: Asocia un pincel a una mira o lo desvincula al elegir General.
        EN: Assign a cursor to a brush or clear the assignment when General is selected.
        """
        if not key:
            return
        if number == 0:
            self.links.pop(key, None)
        elif number in self.items:
            self.links[key] = number

    def slot_for(self, number):
        """ES: Busca el acceso de una configuración y devuelve cero si no tiene ninguno.
        EN: Find the configuration's slot or return zero if it has none.
        """
        return next((slot for slot, target in self.slots.items() if target == number), 0)

    def set_slot(self, number, slot):
        """ES: Intercambia accesos ocupados sin modificar las teclas que administra Krita.
        EN: Swap occupied slots without changing the keys managed by Krita.
        """
        if number not in self.items or (slot != 0 and slot not in SLOTS):
            raise ValueError("slot")
        old = self.slot_for(number)
        if old == slot:
            return
        displaced = self.slots.pop(slot, None)
        if old:
            del self.slots[old]
            if displaced:
                self.slots[old] = displaced
        if slot:
            self.slots[slot] = number

    def adjacent(self, current, step):
        """ES: Recorre sólo las miras con nombre y vuelve al otro extremo al llegar al final.
        EN: Cycle through named cursors only, wrapping around at either end.
        """
        ids = list(self.items)
        if not ids:
            return None
        if current not in self.items:
            return ids[0] if step > 0 else ids[-1]
        return ids[(ids.index(current) + step) % len(ids)]

    def resolve(self, brush, manual=None):
        """ES: Prioriza la selección temporal sobre el vínculo del pincel y la mira general.
        EN: Give temporary selections priority over brush assignments and General.
        """
        if manual == 0 or manual in self.items:
            return manual
        return self.links.get(brush, 0)

    def save(self, app, previous):
        """ES: Guarda sólo los ajustes modificados y vacía los registros que se eliminaron.
        EN: Save only modified settings and clear records that were removed.
        """
        index = {"items": [], "links": [[a, b, i] for (a, b), i in self.links.items()]}
        for number, preset in self.items.items():
            index["items"].append([number, preset.name, self.slot_for(number)])
            if previous.items.get(number) != preset:
                app.writeSetting(GROUP, f"preset_{number}", preset.settings.dump())
        app.writeSetting(GROUP, INDEX, json.dumps(index, separators=(",", ":")))
        for number in previous.items.keys() - self.items.keys():
            app.writeSetting(GROUP, f"preset_{number}", "")

    @classmethod
    def load(cls, app):
        """ES: Lee cada registro por separado y descarta referencias dañadas o incompletas.
        EN: Read records individually and discard broken or incomplete references.
        """
        result = cls()
        raw = app.readSetting(GROUP, INDEX, "")
        if not raw or len(raw) > 4_000_000:
            return result
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            return result
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            return result
        seen = set()
        for record in data["items"]:
            if not isinstance(record, list) or len(record) != 3:
                continue
            number, name, slot = record
            if type(number) is not int or not 1 <= number <= 2**53 or number in result.items:
                continue
            try:
                name = clean_name(name)
            except ValueError:
                continue
            if name.casefold() in seen:
                continue
            value = app.readSetting(GROUP, f"preset_{number}", "")
            if not value:
                continue
            result.items[number] = Preset(name, replace(Settings.load(value), enabled=True))
            result.last_id = max(number, result.last_id)
            seen.add(name.casefold())
            if type(slot) is int and slot in SLOTS:
                result.slots.setdefault(slot, number)
        links = data.get("links")
        if isinstance(links, list):
            for row in links:
                if not isinstance(row, list) or len(row) != 3:
                    continue
                name, filename, number = row
                if (
                    not isinstance(name, str)
                    or not isinstance(filename, str)
                    or not (name or filename)
                ):
                    continue
                if type(number) is int and number in result.items:
                    result.links[(name, filename)] = number
        return result
