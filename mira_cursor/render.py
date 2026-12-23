"""ES: Dibujo de las miras para el lienzo y para la vista previa de Krita.
EN: Render reticles for the canvas and Krita preview.
"""

import math
from collections import OrderedDict
from dataclasses import replace

from .images import restore_image
from .qt import (
    QColor,
    QCursor,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPoint,
    QPointF,
    QRectF,
    Qt,
)


def _point(radius, angle):
    """ES: Ubica un punto a partir del radio y del ángulo en radianes, con el origen en el centro.
    EN: Find a point from a radius and an angle in radians relative to the center.
    """
    return QPointF(radius * math.sin(angle), -radius * math.cos(angle))


def _path(cfg, r, width):
    """ES: Arma el trazado sin color para reutilizarlo al dibujar el contorno y el interior.
    EN: Build an uncolored path for both the outline and the inner stroke.
    """
    path = QPainterPath()
    dots = []
    fraction = cfg.ratio / 100
    gap = min(cfg.gap + width / 2, r - 1)
    style = cfg.style
    if style == "ring":
        if cfg.segments == 1:
            path.addEllipse(QPointF(), r, r)
        else:
            rect = QRectF(-r, -r, 2 * r, 2 * r)
            step = 360 / cfg.segments
            for i in range(cfg.segments):
                angle = step * (i + (1 - fraction) / 2)
                path.arcMoveTo(rect, angle)
                path.arcTo(rect, angle, step * fraction)
    elif style in ("cross", "target", "rays"):
        count = cfg.count if style == "rays" else 4
        if style == "target":
            path.addEllipse(QPointF(), r * fraction, r * fraction)
            gap = min(r - 1, r * fraction + cfg.gap)
        for i in range(count):
            if i == 0 and style == "cross" and cfg.open_top:
                continue
            angle = i * math.tau / count
            path.moveTo(_point(gap, angle))
            path.lineTo(_point(r, angle))
    elif style == "diamond":
        half = r * cfg.aspect / 100
        path.moveTo(0, -r)
        path.lineTo(half, 0)
        path.lineTo(0, r)
        path.lineTo(-half, 0)
        path.closeSubpath()
    elif style == "corners":
        # ES: El cuadrado se inscribe en el círculo para que entre también al girarlo.
        # EN: Inscribe the square in the circle so it also fits when rotated.
        half = r / math.sqrt(2)
        for x, y in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
            path.moveTo(x * half * (1 - fraction), y * half)
            path.lineTo(x * half, y * half)
            path.lineTo(x * half, y * half * (1 - fraction))
    elif style in ("star", "polygon"):
        count = cfg.count * (2 if style == "star" else 1)
        path.moveTo(_point(r, 0))
        for i in range(1, count):
            radius = r * fraction if style == "star" and i % 2 else r
            path.lineTo(_point(radius, math.tau * i / count))
        path.closeSubpath()
    elif style == "chevron":
        angle = math.radians(cfg.ratio)
        path.moveTo(_point(r, math.pi - angle))
        path.lineTo(0, 0)
        path.lineTo(_point(r, math.pi + angle))
    elif style == "arrows":
        spread = math.radians(40 * fraction)
        for i in range(4):
            angle = math.pi * i / 2
            path.moveTo(_point(r, angle - spread))
            path.lineTo(_point(gap, angle))
            path.lineTo(_point(r, angle + spread))
    elif style == "orbit":
        dots = [_point(r, math.tau * i / cfg.count) for i in range(cfg.count)]
    return path, dots


def _reticle(p, cfg, side):
    """ES: Dibuja la forma girada y el punto de precisión alrededor del mismo píxel central.
    EN: Draw the rotated shape and precision dot around the same center pixel.
    """
    p.translate(side / 2, side / 2)
    p.rotate(cfg.rotation)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    width = min(cfg.width, max(1, side // 5))
    border = min(cfg.border, side // 8) if cfg.outline else 0
    # ES: Las puntas cuadradas necesitan margen adicional al girar.
    # EN: Square tips need extra space when rotated.
    cap = Qt.PenCapStyle.RoundCap if cfg.rounded else Qt.PenCapStyle.SquareCap
    pad = width / 2 + border
    if not cfg.rounded and cfg.style in ("rays", "arrows", "chevron"):
        pad *= math.sqrt(2)
    r = max(2, side / 2 - pad)
    path, dots = _path(cfg, r, width)
    color = QColor(cfg.color)
    brightness = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
    contrast = QColor("#10121B" if brightness > 115 else "#FFFFFF")
    for ink, extra in ((contrast, 2 * border), (color, 0)):
        if ink == contrast and not border:
            continue
        p.setPen(QPen(ink, width + extra, Qt.PenStyle.SolidLine, cap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        if dots:
            p.setPen(QPen(ink, width + extra, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for point in dots:
                p.drawPoint(point)
        if cfg.dot:
            p.setPen(
                QPen(
                    ink,
                    min(cfg.dot_size, side - 2 * border) + extra,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                )
            )
            p.drawPoint(QPointF())


def _picture(p, cfg, image, side):
    """ES: Ajusta el PNG al cuadro sin deformarlo y ubica la punta dentro de la imagen.
    EN: Fit the PNG without distortion and place the hotspot within the image.
    """
    w, h = image.width(), image.height()
    scale = side / max(w, h)
    w, h = max(1, round(w * scale)), max(1, round(h * scale))
    x, y = (side - w) // 2, (side - h) // 2
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(QRectF(x, y, w, h), image)
    return QPoint(x + round((w - 1) * cfg.hot_x / 100), y + round((h - 1) * cfg.hot_y / 100))


def render(cfg, image=None):
    """ES: Genera la imagen con su opacidad final y devuelve el punto donde empieza el trazo.
    EN: Render the final opacity and return the starting point of the stroke.
    """
    if cfg.style == "png" and (image is None or image.isNull()):
        return render(replace(cfg, style="cross"))
    side = cfg.size | 1
    result = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    result.fill(Qt.GlobalColor.transparent)
    if result.isNull():
        raise RuntimeError("Cannot allocate cursor image")
    hotspot = QPoint(side // 2, side // 2)
    with QPainter(result) as p:
        if cfg.style == "png":
            hotspot = _picture(p, cfg, image, side)
        else:
            _reticle(p, cfg, side)
    if cfg.style == "png":
        # ES: Un detalle muy fino puede desaparecer al reducir la imagen.
        # EN: Fine details may disappear when scaling down.
        rgba = result.convertToFormat(QImage.Format.Format_RGBA8888)
        if max(rgba.constBits().asstring(rgba.sizeInBytes())[3::4]) < 32:
            return render(replace(cfg, style="cross"))
    if cfg.opacity < 100:
        with QPainter(result) as p:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            p.fillRect(result.rect(), QColor(0, 0, 0, round(cfg.opacity * 255 / 100)))
    return result, hotspot


def make_cursor(frame):
    """ES: Crea el cursor de Qt con la punta que se calculó para la vista previa.
    EN: Create a Qt cursor using the hotspot calculated for the preview.
    """
    image, hotspot = frame
    pixmap = QPixmap.fromImage(image)
    if pixmap.isNull():
        raise RuntimeError("Cannot create cursor pixmap")
    return QCursor(pixmap, hotspot.x(), hotspot.y())


class CursorCache:
    """ES: Conserva sólo las miras de uso reciente, incluso con colecciones grandes.
    EN: Keep only recently used cursors, even in large collections.
    """

    LIMIT = 32

    def __init__(self):
        """ES: Separa los recursos de cada instancia del complemento.
        EN: Keep each plugin instance's resources separate.
        """
        self.entries = OrderedDict()

    def get(self, number, settings, image=None):
        """ES: Reutiliza la mira si sigue vigente y vuelve al cursor de Krita si falla Qt.
        EN: Reuse an up-to-date cursor and fall back to Krita's cursor on Qt failure.
        """
        entry = self.entries.get(number)
        if entry is not None and entry[0] == settings:
            self.entries.move_to_end(number)
            return entry[1]
        try:
            cfg = settings
            if settings.style == "png" and image is None:
                cfg, image = restore_image(settings)
            cursor = make_cursor(render(cfg, image))
        except (RuntimeError, ValueError, MemoryError):
            return None
        self.entries[number] = (settings, cursor)
        self.entries.move_to_end(number)
        if len(self.entries) > self.LIMIT:
            self.entries.popitem(last=False)
        return cursor
