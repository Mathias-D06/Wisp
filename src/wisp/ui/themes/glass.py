"""Glassmorphism (D-063): frosted translucent panes over a soft luminous ambient mesh, specular
top-edge highlights, crisp Manrope typography, and a crystal-lens orb."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient

from wisp.ui import theme
from wisp.ui.themes import orbs, surface
from wisp.ui.themes._helpers import ensure_contrast, mix, worst_surfaces

FONTS = ("Manrope", "Segoe UI")
DARK_BACKDROP = ("#0b1020", "#182854", "#2e1a5e", "#0d4357")
LIGHT_BACKDROP = ("#e4ecfa", "#ccdffb", "#dfd5fc", "#c8edf0")


def _paint_backdrop(painter: QPainter, rect: QRectF, t: theme.Tokens, _now: float) -> None:
    colors = t.backdrop_colors or (DARK_BACKDROP if t.palette.dark else LIGHT_BACKDROP)
    base, c1, c2, c3 = (colors + (colors[-1],) * 4)[:4]
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor(base))
    grad.setColorAt(1.0, QColor(mix(base, c1, 0.45)))
    painter.fillRect(rect, grad)
    w, h = rect.width(), rect.height()
    blobs = (
        (QPointF(w * 0.16, h * 0.18), max(w, h) * 0.58, c1, 0.65 if t.palette.dark else 0.72),
        (QPointF(w * 0.84, h * 0.22), max(w, h) * 0.52, c2, 0.55 if t.palette.dark else 0.68),
        (QPointF(w * 0.52, h * 0.88), max(w, h) * 0.55, c3, 0.52 if t.palette.dark else 0.62),
    )
    painter.setPen(Qt.PenStyle.NoPen)
    for center, radius, col, alpha in blobs:
        radial = QRadialGradient(center, max(1.0, radius))
        inner = QColor(col)
        inner.setAlphaF(alpha)
        outer = QColor(col)
        outer.setAlphaF(0.0)
        radial.setColorAt(0.0, inner)
        radial.setColorAt(1.0, outer)
        painter.setBrush(radial)
        painter.drawRect(rect)


def _paint_orb(painter: QPainter, f: orbs.OrbFrame) -> None:
    """Frosted crystal lens: translucent bubble with a top specular crescent, caustic inner core
    and state-distinct acoustic rings / orbiting refraction arcs."""
    s = f.size
    c = QPointF(s / 2, s / 2)
    r = s * 0.34 * f.scale
    painter.setPen(Qt.PenStyle.NoPen)

    # Outer ambient glass glow
    if f.glow > 0.01:
        halo = QRadialGradient(c, s * 0.5)
        inner = QColor(f.color)
        inner.setAlphaF(min(0.85, 0.45 * f.glow))
        outer = QColor(f.color)
        outer.setAlphaF(0.0)
        halo.setColorAt(0.25, inner)
        halo.setColorAt(1.0, outer)
        painter.setBrush(halo)
        painter.drawEllipse(c, s * 0.49, s * 0.49)

    # Frosted lens body
    lens = QRadialGradient(QPointF(c.x() - r * 0.28, c.y() - r * 0.32), r * 1.45)
    hi = QColor("#ffffff")
    hi.setAlphaF(0.55 if f.state != "offline" else 0.22)
    mid = QColor(f.color)
    mid.setAlphaF(0.62 if f.state != "offline" else 0.30)
    edge = QColor(f.color).darker(145)
    edge.setAlphaF(0.78 if f.state != "offline" else 0.45)
    lens.setColorAt(0.0, hi)
    lens.setColorAt(0.45, mid)
    lens.setColorAt(1.0, edge)
    painter.setBrush(lens)
    painter.drawEllipse(c, r, r)

    # Crisp glass rim
    rim = QLinearGradient(QPointF(c.x(), c.y() - r), QPointF(c.x(), c.y() + r))
    top_rim = QColor("#ffffff")
    top_rim.setAlphaF(0.75 if f.state != "offline" else 0.35)
    bot_rim = QColor(f.color).lighter(140)
    bot_rim.setAlphaF(0.30)
    rim.setColorAt(0.0, top_rim)
    rim.setColorAt(1.0, bot_rim)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(rim, max(1.2, s * 0.028)))
    painter.drawEllipse(c, r, r)

    # Specular crescent highlight near top-left
    spec = QColor("#ffffff")
    spec.setAlphaF(0.65 if f.state != "offline" else 0.25)
    painter.setPen(QPen(spec, max(1.1, s * 0.025), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    arc_box = QRectF(c.x() - r * 0.72, c.y() - r * 0.72, r * 1.44, r * 1.44)
    painter.drawArc(arc_box, 108 * 16, 48 * 16)

    # State-distinct geometry (readable without colour)
    if f.state == "listening":
        # Concentric acoustic ripple rings
        for ring in range(2):
            phase = ((f.now * 1.1 + ring * 0.5) % 1.0) if f.moving else (0.35 + ring * 0.35)
            rad = r * (0.55 + 0.65 * phase + 0.15 * f.level)
            col = QColor("#ffffff")
            col.setAlphaF(max(0.15, (1.0 - phase) * 0.75))
            painter.setPen(QPen(col, max(1.1, s * 0.024)))
            painter.drawEllipse(c, min(rad, s * 0.47), min(rad, s * 0.47))
    elif f.state == "thinking":
        # Twin orbiting refraction arcs
        angle = (f.now * 140.0) % 360.0 if f.moving else 35.0
        orbit = QRectF(c.x() - r * 1.18, c.y() - r * 1.18, r * 2.36, r * 2.36)
        col = QColor("#ffffff")
        col.setAlphaF(0.85)
        painter.setPen(QPen(col, max(1.5, s * 0.032), Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.drawArc(orbit, round(angle * 16), 70 * 16)
        painter.drawArc(orbit, round(((angle + 180) % 360) * 16), 70 * 16)
    elif f.state == "speaking":
        # Luminous core + expanding harmonic wave bars inside the lens
        bars = (0.45, 0.85, 1.0, 0.85, 0.45)
        step = r * 0.28
        painter.setPen(QPen(QColor("#ffffff"), max(1.4, s * 0.032), Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        for idx, weight in enumerate(bars):
            x = c.x() + (idx - 2) * step
            wave = (0.55 + 0.45 * math.sin(f.now * 8.0 + idx * 1.1)) if f.moving else 0.7
            amp = r * (0.16 + 0.44 * (0.35 + 0.65 * f.level) * weight * wave)
            painter.drawLine(QPointF(x, c.y() - amp), QPointF(x, c.y() + amp))
    elif f.state == "error":
        # Bold white exclamation mark inside the glass lens
        painter.setPen(QPen(QColor("#ffffff"), max(2.0, s * 0.055), Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(c.x(), c.y() - r * 0.42), QPointF(c.x(), c.y() + r * 0.12))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff"))
        dot = max(1.4, s * 0.036)
        painter.drawEllipse(QPointF(c.x(), c.y() + r * 0.36), dot, dot)
    elif f.state == "offline":
        # Small hollow ring inside a dimmed lens
        col = QColor("#ffffff")
        col.setAlphaF(0.45)
        painter.setPen(QPen(col, max(1.2, s * 0.028)))
        painter.drawEllipse(c, r * 0.42, r * 0.42)
    else:
        # Idle: serene bright caustic center bead
        core_r = r * (0.32 + 0.08 * f.glow)
        core = QRadialGradient(c, core_r)
        white = QColor("#ffffff")
        white.setAlphaF(0.88)
        fade = QColor(f.color).lighter(150)
        fade.setAlphaF(0.0)
        core.setColorAt(0.0, white)
        core.setColorAt(1.0, fade)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(core)
        painter.drawEllipse(c, core_r, core_r)


def _qss(p: theme.Palette, t: theme.Tokens) -> str:
    top_rim = theme.rgba("#ffffff", 0.34 if p.dark else 0.92)
    return f"""
    QGroupBox, QFrame#Card {{ border-top: 1px solid {top_rim}; }}
    QPushButton {{ border-top: 1px solid {top_rim}; }}
    QTabBar::tab:selected {{ border: 1px solid {top_rim}; }}
    """


surface.BACKDROPS["glass"] = _paint_backdrop
orbs.PAINTERS["glass"] = _paint_orb


def _palette(dark: bool, accent: str, solid_mode: bool, backdrop: tuple[str, ...]) -> theme.Palette:
    fill, fill_text = theme.accent_pair(accent)
    translucent = not solid_mode
    if dark:
        bg = "#0b1020"
        surface_c = "#141d34" if solid_mode else theme.rgba("#141d36", 0.78)
        surface2 = "#1c2847" if solid_mode else theme.rgba("#1d2b4f", 0.84)
        hover = "#25345c" if solid_mode else theme.rgba("#293c6b", 0.90)
        pressed = "#2e4170" if solid_mode else theme.rgba("#344b82", 0.94)
        worst = worst_surfaces((bg, surface_c, surface2, hover), bg, backdrop, translucent)
        focus = ensure_contrast(accent, worst, 3.0, prefer_light=True)
        outline = ensure_contrast("#7b8fb8", worst, 3.0, prefer_light=True)
        return theme.Palette(
            dark=True, bg=bg, surface=surface_c, surface2=surface2, hover=hover, pressed=pressed,
            text="#f1f5ff", secondary="#c4d0ea", muted="#9fb0d4",
            border="#384973", hairline=theme.rgba("#ffffff", 0.20),
            accent=accent, accent_fill=fill, accent_text=fill_text,
            accent_soft=mix("#141d34", accent, 0.28) if solid_mode else theme.rgba(
                mix("#141d36", accent, 0.32), 0.88),
            danger="#fb7185", success="#4ade80", warning="#fbbf24",
            scrim=theme.rgba("#060a14", 0.50), shadow_alpha=120,
            focus=focus, outline=outline,
        )
    bg = "#e4ecfa"
    surface_c = "#f5f8ff" if solid_mode else theme.rgba("#ffffff", 0.76)
    surface2 = "#ffffff" if solid_mode else theme.rgba("#ffffff", 0.88)
    hover = "#edf3ff" if solid_mode else theme.rgba("#eef4ff", 0.94)
    pressed = "#dce6fa" if solid_mode else theme.rgba("#dde7fb", 0.96)
    worst = worst_surfaces((bg, surface_c, surface2, hover), bg, backdrop, translucent)
    focus = ensure_contrast(accent, worst, 3.0, prefer_light=False)
    outline = ensure_contrast("#5b6e94", worst, 3.0, prefer_light=False)
    return theme.Palette(
        dark=False, bg=bg, surface=surface_c, surface2=surface2, hover=hover, pressed=pressed,
        text="#0f172a", secondary="#2b3a55", muted="#465775",
        border="#b8c7e0", hairline=theme.rgba("#ffffff", 0.82),
        accent=accent, accent_fill=fill, accent_text=fill_text,
        accent_soft=mix("#f5f8ff", accent, 0.18) if solid_mode else theme.rgba(
            mix("#ffffff", accent, 0.20), 0.90),
        danger="#be123c", success="#157347", warning="#9a5200",
        scrim=theme.rgba("#0f172a", 0.28), shadow_alpha=52,
        focus=focus, outline=outline,
    )


def build(dark: bool, accent: str, reduce_transparency: bool) -> theme.Tokens:
    backdrop = () if reduce_transparency else (DARK_BACKDROP if dark else LIGHT_BACKDROP)
    p = _palette(dark, accent, reduce_transparency, backdrop)
    isl_backdrop = () if reduce_transparency else DARK_BACKDROP
    island_p = _palette(True, accent, reduce_transparency, isl_backdrop)
    shadow_col = "#040814" if dark else "#2a3f6e"
    raised = (theme.Shadow(0, 6, 14, shadow_col, 0.30 if dark else 0.14),)
    pressed = (theme.Shadow(0, 2, 5, shadow_col, 0.25 if dark else 0.10),)
    glow = (theme.Shadow(0, 4, 14, accent, 0.30 if dark else 0.22),
            theme.Shadow(0, 4, 10, shadow_col, 0.25 if dark else 0.12))
    return theme.Tokens(
        style="glass",
        palette=p,
        island=island_p,
        text_fonts=FONTS,
        display_fonts=FONTS,
        body_weight=400,
        title_weight=600,
        sizes=((theme.CAPTION, 12), (theme.BODY, 13), (theme.TITLE, 16), (theme.DISPLAY, 21)),
        radius_control=10,
        radius_panel=16,
        radius_button=10,
        border=1,
        focus_width=2,
        raised=raised,
        pressed=pressed,
        glow=glow,
        backdrop="none" if reduce_transparency else "glass",
        backdrop_colors=backdrop,
        translucent=not reduce_transparency,
        mica=False,
        expand=theme.SpringTokens(380.0, 0.80),
        collapse=theme.SpringTokens(520.0, 1.0),
        small=theme.SpringTokens(620.0, 0.88),
        orb="glass",
        island_fill="#10182b" if reduce_transparency else theme.rgba("#0e162a", 0.88),
        island_border=theme.rgba("#ffffff", 0.26),
        island_highlight=64,
        island_shadow=(theme.Shadow(0, 10, 26, "#040814", 0.55),),
        caption=True,
        qss=_qss,
    )
