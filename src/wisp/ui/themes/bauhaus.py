"""Bauhaus (D-063): Constructivist modernism — sharp 0 px corners, 2 px ink rules, hard zero-blur
offset block shadows, canonical primary triad (vermilion, cobalt, cadmium yellow), geometric Jost
typography with uppercase headings, and a Kandinsky geometric orb."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF

from wisp.ui import theme
from wisp.ui.themes import orbs, surface
from wisp.ui.themes._helpers import ensure_contrast, mix

FONTS = ("Jost", "Segoe UI")
RED_LIGHT, RED_DARK = "#c8231a", "#e83e32"
BLUE_LIGHT, BLUE_DARK = "#184ea8", "#6aa2ff"
YELLOW = "#eab61a"


def _paint_backdrop(painter: QPainter, rect: QRectF, t: theme.Tokens, _now: float) -> None:
    """Clean archival paper / drafting charcoal with minimal geometric primary accents."""
    dark = t.palette.dark
    painter.fillRect(rect, QColor(t.palette.bg))
    painter.setPen(Qt.PenStyle.NoPen)
    # Top modernist primary colour rule (3 px strip split into red / blue / yellow segments)
    w = rect.width()
    painter.fillRect(QRectF(0, 0, w * 0.52, 4), QColor(RED_DARK if dark else RED_LIGHT))
    painter.fillRect(QRectF(w * 0.52, 0, w * 0.30, 4), QColor(BLUE_DARK if dark else BLUE_LIGHT))
    painter.fillRect(QRectF(w * 0.82, 0, w * 0.18, 4), QColor(YELLOW))

    # Subtle geometric corner motif in the bottom-right corner
    alpha = 0.10 if dark else 0.08
    circle_col = QColor(BLUE_DARK if dark else BLUE_LIGHT)
    circle_col.setAlphaF(alpha)
    painter.setBrush(circle_col)
    r = min(rect.width(), rect.height()) * 0.22
    painter.drawEllipse(QPointF(rect.right() - r * 0.35, rect.bottom() - r * 0.25), r, r)
    bar_col = QColor(YELLOW)
    bar_col.setAlphaF(alpha * 1.2)
    painter.fillRect(QRectF(rect.right() - r * 1.15, rect.bottom() - 18, r * 0.75, 10), bar_col)


def _triangle(center: QPointF, radius: float, angle: float = -math.pi / 2) -> QPolygonF:
    return QPolygonF([
        QPointF(center.x() + radius * math.cos(angle + i * math.tau / 3),
                center.y() + radius * math.sin(angle + i * math.tau / 3))
        for i in range(3)
    ])


def _paint_orb(painter: QPainter, f: orbs.OrbFrame) -> None:
    """Geometric Bauhaus composition (circle, square, triangle, crisp ink rules)."""
    s = f.size
    c = QPointF(s / 2, s / 2)
    r = s * 0.34 * f.scale
    dark = theme.current().dark
    ink = QColor("#f5f0e6" if dark else "#111111")
    red = QColor(RED_DARK if dark else RED_LIGHT)
    blue = QColor(BLUE_DARK if dark else BLUE_LIGHT)
    yellow = QColor(YELLOW)
    stroke = max(1.6, s * 0.036)

    if f.state == "listening":
        # Concentric crisp ink circles + expanding primary sound bars
        painter.setBrush(f.color)
        painter.setPen(QPen(ink, stroke))
        painter.drawEllipse(c, r, r)
        outer = min(s * 0.46, r * (1.16 + 0.18 * f.level))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(blue, stroke))
        painter.drawEllipse(c, outer, outer)
        bar_w = max(2.0, r * 0.22)
        for idx, mult in enumerate((0.55, 1.0, 0.7)):
            x = c.x() + (idx - 1) * (bar_w * 1.45) - bar_w / 2
            wave = (0.65 + 0.35 * math.sin(f.now * 9.0 + idx * 1.3)) if f.moving else 0.8
            h = r * (0.35 + 0.65 * (0.3 + 0.7 * f.level) * mult * wave)
            painter.fillRect(QRectF(x, c.y() - h / 2, bar_w, h), ink)
        return

    if f.state == "thinking":
        # Orbiting primary triangle, square, and circle around a solid centre disc
        angle = f.now * 2.4 if f.moving else 0.5
        orbit = r * 0.88
        shapes = (red, blue, yellow)
        painter.setPen(QPen(ink, max(1.2, stroke * 0.7)))
        for idx, col in enumerate(shapes):
            a = angle + idx * (math.tau / 3)
            pt = QPointF(c.x() + math.cos(a) * orbit, c.y() + math.sin(a) * orbit)
            sz = r * 0.36
            painter.setBrush(col)
            if idx == 0:
                painter.drawEllipse(pt, sz * 0.85, sz * 0.85)
            elif idx == 1:
                painter.drawRect(QRectF(pt.x() - sz * 0.75, pt.y() - sz * 0.75, sz * 1.5, sz * 1.5))
            else:
                painter.drawPolygon(_triangle(pt, sz, a))
        painter.setBrush(ink)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(c, r * 0.26, r * 0.26)
        return

    if f.state == "speaking":
        # Framed square-and-circle primary voice blocks pulsing with level
        painter.setBrush(yellow)
        painter.setPen(QPen(ink, stroke))
        painter.drawRect(QRectF(c.x() - r * 0.88, c.y() - r * 0.88, r * 1.76, r * 1.76))
        inner_r = r * (0.48 + 0.24 * f.level)
        painter.setBrush(red)
        painter.drawEllipse(c, inner_r, inner_r)
        bar_h = max(2.0, r * (0.24 + 0.22 * f.level))
        painter.fillRect(QRectF(c.x() - r * 0.62, c.y() - bar_h / 2, r * 1.24, bar_h), blue)
        return

    if f.state == "error":
        # Bold rotated warning diamond + exclamation bar
        diamond = QPolygonF([
            QPointF(c.x(), c.y() - r * 1.15),
            QPointF(c.x() + r * 1.15, c.y()),
            QPointF(c.x(), c.y() + r * 1.15),
            QPointF(c.x() - r * 1.15, c.y()),
        ])
        painter.setBrush(red)
        painter.setPen(QPen(ink, stroke))
        painter.drawPolygon(diamond)
        bar_w = max(2.4, r * 0.24)
        white = QColor("#ffffff")
        painter.fillRect(QRectF(c.x() - bar_w / 2, c.y() - r * 0.50, bar_w, r * 0.62), white)
        painter.fillRect(QRectF(c.x() - bar_w / 2, c.y() + r * 0.26, bar_w, bar_w), white)
        return

    if f.state == "offline":
        # Stark hollow square with a muted solid centre square
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ink, stroke))
        painter.drawRect(QRectF(c.x() - r * 0.85, c.y() - r * 0.85, r * 1.7, r * 1.7))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(f.color)
        painter.drawRect(QRectF(c.x() - r * 0.34, c.y() - r * 0.34, r * 0.68, r * 0.68))
        return

    # Idle: classic Bauhaus primary trio — yellow square offset behind red circle + blue triangle
    off = r * 0.22
    painter.setPen(QPen(ink, stroke))
    painter.setBrush(yellow)
    painter.drawRect(QRectF(c.x() - r * 0.82 - off * 0.4, c.y() - r * 0.82 - off * 0.4,
                            r * 1.25, r * 1.25))
    painter.setBrush(red)
    core_r = r * (0.72 + 0.08 * f.glow)
    painter.drawEllipse(c, core_r, core_r)
    path = QPainterPath()
    path.addPolygon(_triangle(QPointF(c.x() + off * 0.9, c.y() + off * 0.9), r * 0.45))
    path.closeSubpath()
    painter.fillPath(path, blue)
    painter.strokePath(path, QPen(ink, max(1.2, stroke * 0.75)))


surface.BACKDROPS["bauhaus"] = _paint_backdrop
orbs.PAINTERS["bauhaus"] = _paint_orb


def _qss(p: theme.Palette, t: theme.Tokens) -> str:
    return f"""
    QTabBar::tab {{ border-bottom: 3px solid transparent; border-radius: 0px; }}
    QTabBar::tab:selected {{ border-bottom: 3px solid {p.accent_fill}; background: {p.surface2}; }}
    QSlider::groove:horizontal {{ height: 6px; border-radius: 0px; border: 1px solid {p.outline}; }}
    QSlider::sub-page:horizontal {{ border-radius: 0px; }}
    QSlider::handle:horizontal {{ width: 14px; height: 14px; border-radius: 0px;
        border: 2px solid {p.outline}; background: {YELLOW}; margin: -5px 0; }}
    QGroupBox::title {{ font-weight: 700; color: {p.text}; }}
    QPushButton#Tab:checked {{ border-bottom: 3px solid {p.accent_fill}; }}
    """


def _palette(dark: bool) -> theme.Palette:
    accent = RED_DARK if dark else RED_LIGHT
    fill, fill_text = theme.accent_pair(accent)
    if dark:
        bg, surface_c, surface2, hover, pressed = (
            "#15161a", "#1d1f25", "#272a33", "#323642", "#3e4352")
        surfaces = (bg, surface_c, surface2, hover)
        focus = ensure_contrast(BLUE_DARK, surfaces, 3.0, prefer_light=True)
        outline = ensure_contrast("#e6e0d2", surfaces, 3.0, prefer_light=True)
        return theme.Palette(
            dark=True, bg=bg, surface=surface_c, surface2=surface2, hover=hover, pressed=pressed,
            text="#f5f0e6", secondary="#d2ccbf", muted="#a8a194",
            border="#d8d1c2", hairline="#6e6b64",
            accent=accent, accent_fill=fill, accent_text=fill_text,
            accent_soft=mix(surface_c, BLUE_DARK, 0.26),
            danger="#ff5a4f", success="#4ade80", warning=YELLOW,
            scrim=theme.rgba("#000000", 0.55), shadow_alpha=140,
            focus=focus, outline=outline,
        )
    bg, surface_c, surface2, hover, pressed = (
        "#f5f0e6", "#fbf8f1", "#efe8da", "#e5dcc9", "#d8ceb8")
    surfaces = (bg, surface_c, surface2, hover)
    focus = ensure_contrast(BLUE_LIGHT, surfaces, 3.0, prefer_light=False)
    outline = ensure_contrast("#111111", surfaces, 3.0, prefer_light=False)
    return theme.Palette(
        dark=False, bg=bg, surface=surface_c, surface2=surface2, hover=hover, pressed=pressed,
        text="#111111", secondary="#2b2b30", muted="#4a4a52",
        border="#111111", hairline="#222222",
        accent=accent, accent_fill=fill, accent_text=fill_text,
        accent_soft=mix(surface_c, BLUE_LIGHT, 0.18),
        danger=RED_LIGHT, success="#136c33", warning="#8a5200",
        scrim=theme.rgba("#111111", 0.35), shadow_alpha=80,
        focus=focus, outline=outline,
    )


def build(dark: bool, accent: str, reduce_transparency: bool) -> theme.Tokens:
    del accent  # Bauhaus is FIXED_ACCENT: canonical primary triad
    p = _palette(dark)
    ink = "#000000" if dark else "#111111"
    raised = (theme.Shadow(3, 3, 0, ink, 1.0),)
    pressed = (theme.Shadow(1, 1, 0, ink, 1.0),)
    glow = (theme.Shadow(4, 4, 0, YELLOW if dark else BLUE_LIGHT, 0.95),)
    isl_shadow = (theme.Shadow(5, 5, 0, YELLOW if dark else "#111111", 0.92),)
    return theme.Tokens(
        style="bauhaus",
        palette=p,
        island=p,
        text_fonts=FONTS,
        display_fonts=FONTS,
        body_weight=500,
        title_weight=700,
        heading_caps=True,
        sizes=((theme.CAPTION, 12), (theme.BODY, 13), (theme.TITLE, 16), (theme.DISPLAY, 22)),
        radius_control=0,
        radius_panel=0,
        radius_button=0,
        border=2,
        focus_width=3,
        raised=raised,
        pressed=pressed,
        glow=glow,
        backdrop="bauhaus",
        backdrop_colors=(),
        translucent=False,
        mica=False,
        expand=theme.SpringTokens(680.0, 0.96),
        collapse=theme.SpringTokens(820.0, 1.0),
        small=theme.SpringTokens(900.0, 0.98),
        orb="bauhaus",
        island_fill=p.surface,
        island_border=p.outline,
        island_highlight=0,
        island_shadow=isl_shadow,
        caption=True,
        qss=_qss,
    )
