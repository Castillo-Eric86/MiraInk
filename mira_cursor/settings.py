"""ES: Preferencias compartidas por las ventanas de Krita y ajustes de cada diseño.
EN: Preferences shared across Krita windows and settings for each design.
"""

import json
import re
from dataclasses import asdict, dataclass, field

STYLES = (
    "cross",
    "ring",
    "target",
    "diamond",
    "corners",
    "star",
    "chevron",
    "arrows",
    "rays",
    "polygon",
    "orbit",
    "png",
)
LIMITS = {
    "size": (17, 95),
    "width": (1, 7),
    "gap": (0, 30),
    "opacity": (25, 100),
    "hot_x": (0, 100),
    "hot_y": (0, 100),
    "rotation": (-180, 180),
    "border": (1, 3),
    "dot_size": (1, 13),
    "ratio": (20, 90),
    "count": (3, 12),
    "segments": (1, 12),
    "aspect": (25, 100),
}
FLAGS = ("outline", "dot", "rounded", "open_top")
PROFILE_KEYS = (*LIMITS, *FLAGS, "color")

PALETTE = (
    "#FF4057",
    "#FF479B",
    "#F75CFF",
    "#B575FF",
    "#807AFF",
    "#4285FF",
    "#00B5FF",
    "#00F0FF",
    "#00FFD0",
    "#34F591",
    "#9DFF27",
    "#D8FF28",
    "#FFF12C",
    "#FFCC00",
    "#FF923E",
    "#FF613B",
    "#FFFFFF",
    "#B7BEC9",
    "#FFAFBB",
    "#FFB1D9",
    "#F7ADFF",
    "#D5B6FF",
    "#ADB2FF",
    "#A5C8FF",
    "#91E2FF",
    "#8FF9FF",
    "#9BFFE8",
    "#99FFBF",
    "#CDFB96",
    "#ECFFA8",
    "#FFF8A1",
    "#FFE39D",
    "#FFC49C",
    "#FFAE9A",
    "#626A7D",
    "#000000",
)


def parse_color(text):
    """ES: Convierte un código HEX o una terna RGB en un color opaco de seis dígitos.
    EN: Convert a HEX code or RGB triplet to an opaque six-digit color.
    """
    if not isinstance(text, str) or len(text) > 64:
        return None
    text = text.strip()
    if re.fullmatch(r"#?(?:[a-fA-F0-9]{3}|[a-fA-F0-9]{6})", text):
        digits = text.lstrip("#").upper()
        if len(digits) == 3:
            digits = "".join(ch * 2 for ch in digits)
        return "#" + digits
    rgb = re.fullmatch(r"rgb\(\s*(.*?)\s*\)", text, re.IGNORECASE)
    if rgb:
        text = rgb.group(1)
    if not re.fullmatch(r"[0-9]{1,3}(?:\s*,\s*[0-9]{1,3}){2}", text):
        return None
    channels = [int(n) for n in text.split(",")]
    if max(channels) <= 255:
        return "#" + "".join(f"{n:02X}" for n in channels)
    return None


def _validate_profile(values):
    """ES: Recupera sólo los campos válidos y limita cada medida al rango del panel.
    EN: Keep valid fields and clamp each measurement to the panel's range.
    """
    valid = {}
    if not isinstance(values, dict):
        return valid
    for key, (low, high) in LIMITS.items():
        n = values.get(key)
        if type(n) is int:
            valid[key] = max(low, min(high, n))
    if "size" in valid:
        valid["size"] |= 1
    for key in FLAGS:
        if type(values.get(key)) is bool:
            valid[key] = values[key]
    color = values.get("color")
    if isinstance(color, str) and re.fullmatch("#[0-9a-fA-F]{6}", color):
        valid["color"] = color
    return valid


@dataclass(frozen=True)
class Settings:
    """ES: La mira activa queda en los campos de la versión 1.0 para poder leer ajustes anteriores.
    EN: Keep the active cursor in legacy 1.0 fields to read earlier settings.
    """

    enabled: bool = True
    style: str = "cross"
    color: str = "#9DFF27"
    size: int = 41
    width: int = 3
    gap: int = 5
    opacity: int = 100
    outline: bool = True
    dot: bool = False
    hot_x: int = 50
    hot_y: int = 50
    png: str = ""
    rotation: int = 0
    border: int = 1
    dot_size: int = 3
    ratio: int = 57
    aspect: int = 100
    count: int = 5
    segments: int = 1
    rounded: bool = False
    open_top: bool = False
    profiles: dict = field(default_factory=dict)

    def switch(self, style):
        """ES: Guarda los cambios de la mira actual y recupera los del diseño elegido.
        EN: Save current cursor changes and recover the selected design's settings.
        """
        if style not in STYLES or style == self.style:
            return self
        defaults = Settings()
        changes = {
            k: getattr(self, k) for k in PROFILE_KEYS if getattr(self, k) != getattr(defaults, k)
        }
        profiles = self.profiles.copy()
        if changes:
            profiles[self.style] = changes
        else:
            profiles.pop(self.style, None)
        selected = profiles.pop(style, {})
        return Settings(
            enabled=self.enabled, style=style, png=self.png, profiles=profiles, **selected
        )

    def reset_style(self):
        """ES: Restablece la forma actual sin tocar los demás diseños ni borrar la imagen.
        EN: Reset the current shape while keeping the other designs and the image.
        """
        return Settings(
            enabled=self.enabled, style=self.style, png=self.png, profiles=self.profiles
        )

    def next_style(self):
        """ES: Avanza en el orden del panel y omite Imagen si todavía no se cargó un PNG.
        EN: Follow panel order and skip Image until a PNG has been loaded.
        """
        choices = STYLES if self.png else STYLES[:-1]
        if self.style not in choices:
            return self.switch("cross")
        return self.switch(choices[(choices.index(self.style) + 1) % len(choices)])

    def dump(self):
        """ES: Ordena las claves para verificar el mismo contenido después de una lectura.
        EN: Sort keys so the content can be verified after reading it back.
        """
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    @classmethod
    def load(cls, raw):
        """ES: Lee ajustes antiguos o nuevos y descarta los campos dañados de forma independiente.
        EN: Read old or new settings and discard damaged fields independently.
        """
        if not isinstance(raw, str) or len(raw) > 110000:
            return cls()
        try:
            values = json.loads(raw)
        except (ValueError, RecursionError):
            return cls()
        if not isinstance(values, dict):
            return cls()
        valid = _validate_profile(values)
        if type(values.get("enabled")) is bool:
            valid["enabled"] = values["enabled"]
        if values.get("style") in STYLES:
            valid["style"] = values["style"]
        png = values.get("png")
        if isinstance(png, str) and len(png) <= 100000:
            valid["png"] = png
        profiles = values.get("profiles")
        if isinstance(profiles, dict):
            valid["profiles"] = {
                name: _validate_profile(profiles[name])
                for name in STYLES
                if name in profiles
                and name != valid.get("style", "cross")
                and isinstance(profiles[name], dict)
            }
        return cls(**valid)
