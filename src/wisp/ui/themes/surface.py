"""What QSS can't draw (D-063): window backdrops and painted shadows.

QSS has no ``box-shadow``, no multiple shadows and no ``backdrop-filter``.
``QGraphicsDropShadowEffect`` gives one shadow per widget, re-renders the widget and its children
on every repaint, and is slow when stacked. So :class:`SurfaceLayer`, one application event
filter installed only while a style needs it, paints them:

* **Backdrops**, on framed windows marked with ``BACKDROP_PROPERTY`` (console, Settings, test
  controls): drawn before the window paints, whose QSS background is then transparent.
* **Shadows** of opted-in children (buttons, group boxes, cards), on the parent after the parent's
  own background and before the children paint, so they sit between the two. Each shadow is a
  blurred nine-slice tile cached per (radius, blur, colour); blur 0 is a hard offset shape.
"""

from __future__ import annotations

import functools
import logging
import time
from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QRectF
from PySide6.QtGui import QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QAbstractButton, QApplication, QFrame, QGroupBox, QPushButton, QWidget

from wisp.ui import theme

log = logging.getLogger(__name__)
BACKDROP_PROPERTY = "wispBackdrop"
DEPTH_PROPERTY = "depth"  # "none" opts a widget out of painted shadows


# ----- shadow tiles --------------------------------------------------------------------------
@functools.lru_cache(maxsize=64)
def shadow_tile(radius: int, blur: int, alpha: int, color: str = "black") -> QImage:
    """A blurred rounded square for nine-slice drawing: corners are (radius + 2·blur) wide."""
    from PIL import Image, ImageDraw, ImageFilter

    extent = 2 * blur
    corner = radius + extent
    side = 2 * corner + 1
    mask = Image.new("L", (side, side), 0)
    ImageDraw.Draw(mask).rounded_rectangle((extent, extent, side - 1 - extent, side - 1 - extent),
                                           radius, fill=alpha)
    mask = mask.filter(ImageFilter.GaussianBlur(blur / 2))
    c = theme.qcolor(color)
    rgba = Image.merge("RGBA", (Image.new("L", mask.size, c.red()),
                                Image.new("L", mask.size, c.green()),
                                Image.new("L", mask.size, c.blue()), mask))
    data = rgba.tobytes()
    return QImage(data, side, side, side * 4, QImage.Format.Format_RGBA8888).copy()


def draw_nine_slice(painter: QPainter, outer: QRectF, tile: QImage) -> None:
    c = (tile.width() - 1) / 2  # corner size
    mid_w, mid_h = outer.width() - 2 * c, outer.height() - 2 * c
    x0, y0, x1, y1 = outer.left(), outer.top(), outer.right() - c, outer.bottom() - c
    for tx, ty, sx, sy in ((x0, y0, 0, 0), (x1, y0, c + 1, 0), (x0, y1, 0, c + 1),
                           (x1, y1, c + 1, c + 1)):
        painter.drawImage(QRectF(tx, ty, c, c), tile, QRectF(sx, sy, c, c))
    if mid_w > 0:
        painter.drawImage(QRectF(x0 + c, y0, mid_w, c), tile, QRectF(c, 0, 1, c))
        painter.drawImage(QRectF(x0 + c, y1, mid_w, c), tile, QRectF(c, c + 1, 1, c))
    if mid_h > 0:
        painter.drawImage(QRectF(x0, y0 + c, c, mid_h), tile, QRectF(0, c, c, 1))
        painter.drawImage(QRectF(x1, y0 + c, c, mid_h), tile, QRectF(c + 1, c, c, 1))


def paint_shadows(painter: QPainter, rect: QRectF, radius: float,
                  shadows: tuple[theme.Shadow, ...], tile_radius: int | None = None) -> None:
    """Paint ``shadows`` of a rounded rectangle ``rect`` (the shape itself is not drawn).
    ``tile_radius`` fixes the blurred tiles' corner for shapes whose radius animates, so a
    spring doesn't build a new tile every frame."""
    for shadow in shadows:
        shape = rect.translated(shadow.dx, shadow.dy)
        if shadow.blur <= 0:
            color = theme.qcolor(shadow.color)
            color.setAlphaF(color.alphaF() * shadow.alpha)
            path = QPainterPath()
            path.addRoundedRect(shape, radius, radius)
            painter.fillPath(path, color)
            continue
        blur = round(shadow.blur)
        corner = round(radius) if tile_radius is None else tile_radius
        tile = shadow_tile(corner, blur, round(255 * shadow.alpha), shadow.color)
        e = 2 * blur
        draw_nine_slice(painter, shape.adjusted(-e, -e, e, e), tile)


def shadow_extent(shadows: tuple[theme.Shadow, ...]) -> float:
    """How far ``shadows`` reach outside their shape, in px."""
    return max((2 * s.blur + max(abs(s.dx), abs(s.dy)) for s in shadows), default=0.0)


# ----- backdrops & glass overlays --------------------------------------------------------------
BACKDROPS: dict[str, Callable[[QPainter, QRectF, theme.Tokens, float], None]] = {}
"""Backdrop kind → painter(painter, window rect, tokens, time). Styles register theirs."""
ANIMATED: set[str] = set()  # backdrops that move (repainted on a timer while motion is on)
ACRYLIC_VEILS: dict[str, Callable[[QPainter, QRectF, theme.Tokens], None]] = {}
"""Style name → delicate translucent glaze drawn instead of BACKDROPS when live Acrylic is on."""
GLASS_OVERLAYS: dict[
    str, Callable[[QPainter, QRectF, float, theme.Tokens, bool, bool, bool], None]
] = {}
"""Style name → painter(painter, rect, radius, tokens, is_button, is_primary, down) drawn over
translucent cards, group boxes, and buttons."""
ISLAND_GLASS: dict[
    str, Callable[[QPainter, QRectF, float, theme.Tokens, QRectF | None, float], None]
] = {}
"""Style name → painter(painter, main, radius, tokens, circle, hover_t) for the Island surface."""


def paint_backdrop(painter: QPainter, rect: QRectF, t: theme.Tokens, now: float) -> bool:
    paint = BACKDROPS.get(t.backdrop)
    if paint is None:
        return False
    paint(painter, rect, t, now)
    return True


def paint_island_glass(painter: QPainter, main: QRectF, radius: float, t: theme.Tokens,
                       circle: QRectF | None = None, hover_t: float = 0.0) -> bool:
    if not t.translucent:
        return False
    paint = ISLAND_GLASS.get(t.style)
    if paint is None:
        return False
    paint(painter, main, radius, t, circle, hover_t)
    return True


# ----- which children get shadows ------------------------------------------------------------
def depth_of(widget: QWidget) -> str:
    """"raised", "glow" or "" for a widget whose shadow its parent paints."""
    if not widget.isVisible() or widget.property(DEPTH_PROPERTY) == "none":
        return ""
    if isinstance(widget, QPushButton):
        if widget.objectName() in ("Tab", "Flat") or widget.isFlat():
            return ""
        if widget.property("primary"):
            return "glow"
        return "raised"
    if isinstance(widget, QGroupBox):
        return "raised"
    if isinstance(widget, QFrame) and widget.objectName() == "Card":
        return "raised"
    return ""


def radius_of(widget: QWidget, t: theme.Tokens) -> float:
    if isinstance(widget, QPushButton):
        if widget.objectName() == "Chip":
            return min(t.radius_panel, widget.height() / 2)
        return min(t.button_radius, widget.height() / 2)
    return t.radius_panel


class SurfaceLayer(QObject):
    """The application event filter that paints backdrops and shadows for the current style."""

    def __init__(self) -> None:
        super().__init__()
        self.tokens: theme.Tokens | None = None
        self._painting: set[int] = set()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.Paint or not isinstance(watched, QWidget):
            return False
        t = self.tokens
        key = id(watched)
        if t is None or key in self._painting:
            return False
        backdrop = (watched.isWindow() and bool(watched.property(BACKDROP_PROPERTY))
                    and t.backdrop != "none")
        overlay_fn = GLASS_OVERLAYS.get(t.style) if t.translucent else None
        overlay = (overlay_fn is not None and not watched.isWindow()
                   and bool(depth_of(watched)) and not watched.hasFocus())
        children = [] if not (t.raised or t.glow) else [
            (child, depth) for child in watched.children()
            if isinstance(child, QWidget) and not child.isWindow()
            and (depth := depth_of(child))]
        if not backdrop and not children and not overlay:
            return False
        self._painting.add(key)
        try:
            if backdrop:
                painter = QPainter(watched)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                veil = ACRYLIC_VEILS.get(t.style) if (
                    watched.property("mica") and t.acrylic) else None
                if veil is not None:
                    veil(painter, QRectF(watched.rect()), t)
                else:
                    paint_backdrop(painter, QRectF(watched.rect()), t, time.monotonic())
                painter.end()
            watched.event(event)  # the widget's own background and frame
            if overlay and overlay_fn is not None:
                painter = QPainter(watched)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                rect = QRectF(watched.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
                if isinstance(watched, QGroupBox):
                    rect = rect.adjusted(0.0, 22.0, 0.0, 0.0)  # QGroupBox has 22 px margin-top
                is_button = isinstance(watched, QPushButton)
                is_primary = bool(is_button and watched.property("primary"))
                down = bool(isinstance(watched, QAbstractButton) and watched.isDown())
                overlay_fn(painter, rect, radius_of(watched, t), t, is_button, is_primary, down)
                painter.end()
            if children:
                painter = QPainter(watched)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                for child, depth in children:
                    down = isinstance(child, QAbstractButton) and child.isDown()
                    shadows = t.pressed if down else (t.glow if depth == "glow" and t.glow
                                                      else t.raised)
                    rect = QRectF(child.geometry())
                    if isinstance(child, QGroupBox):
                        rect = rect.adjusted(0, 22, 0, 0)  # QGroupBox has 22 px margin-top
                    r = radius_of(child, t)
                    if t.translucent:
                        painter.save()
                        clip = QPainterPath()
                        clip.addRect(QRectF(watched.rect()))
                        hole = QPainterPath()
                        hole.addRoundedRect(rect, r, r)
                        painter.setClipPath(clip.subtracted(hole))
                        paint_shadows(painter, rect, r, shadows)
                        painter.restore()
                    else:
                        paint_shadows(painter, rect, r, shadows)
                painter.end()
        finally:
            self._painting.discard(key)
        return True


_layer: SurfaceLayer | None = None


def install(t: theme.Tokens) -> None:
    """Paint for style ``t``: the filter is installed only while a style draws something."""
    global _layer
    app = QApplication.instance()
    if app is None:
        return
    needed = (t.backdrop != "none" or bool(t.raised or t.glow)
              or (t.translucent and t.style in GLASS_OVERLAYS))
    if _layer is None:
        _layer = SurfaceLayer()
    if needed and _layer.tokens is None:
        app.installEventFilter(_layer)
    elif not needed and _layer.tokens is not None:
        app.removeEventFilter(_layer)
    _layer.tokens = t if needed else None


def active() -> theme.Tokens | None:
    return _layer.tokens if _layer is not None else None
