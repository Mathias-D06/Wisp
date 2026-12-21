"""Neumorphism (D-063): soft tactile surfaces moulded from a single clay/graphite material with
paired dual shadows (light top-left + shadow bottom-right), rounded Nunito typography, and an
embossed tactile dome orb."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient

from wisp.ui import theme
from wisp.ui.themes import orbs
from wisp.ui.themes._helpers import ensure_contrast, mix

FONTS = ("Nunito", "Segoe UI")


def _paint_orb(painter: QPainter, f: orbs.OrbFrame) -> None:
    """Embossed soft-clay dome with a dual-lit bevel and state-distinct tactile relief."""
    s = f.size
    c = QPointF(s / 2, s / 2)
    outer_r = s * 0.37 * min(1.08, f.scale)
    dark = theme.current().dark
    clay = QColor("#232836" if dark else "#e4e9f2")
    hi_col = QColor("#394158" if dark else "#ffffff")
    lo_col = QColor("#0c0f16" if dark else "#a7b4c9")

    # Soft dual-sided shadow behind the bezel
    painter.setPen(Qt.PenStyle.NoPen)
    for dx, dy, col, alpha in ((-s * 0.04, -s * 0.04, hi_col, 0.72),
                               (s * 0.05, s * 0.05, lo_col, 0.65)):
        sh = QRadialGradient(QPointF(c.x() + dx, c.y() + dy), outer_r * 1.25)
        c0 = QColor(col)
        c0.setAlphaF(alpha)
        c1 = QColor(col)
        c1.setAlphaF(0.0)
        sh.setColorAt(0.55, c0)
        sh.setColorAt(1.0, c1)
        painter.setBrush(sh)
        painter.drawEllipse(QPointF(c.x() + dx, c.y() + dy), outer_r * 1.2, outer_r * 1.2)

    # Moulded clay dome
    dome = QLinearGradient(QPointF(c.x() - outer_r, c.y() - outer_r),
                           QPointF(c.x() + outer_r, c.y() + outer_r))
    dome.setColorAt(0.0, clay.lighter(118 if dark else 105))
    dome.setColorAt(1.0, clay.darker(118 if dark else 108))
    painter.setBrush(dome)
    painter.drawEllipse(c, outer_r, outer_r)

    # Recessed inner well
    well_r = outer_r * 0.66
    well = QLinearGradient(QPointF(c.x() - well_r, c.y() - well_r),
                           QPointF(c.x() + well_r, c.y() + well_r))
    well.setColorAt(0.0, clay.darker(125 if dark else 112))
    well.setColorAt(1.0, clay.lighter(115 if dark else 106))
    painter.setBrush(well)
    painter.drawEllipse(c, well_r, well_r)

    # Illuminated tactile centre indicator + state geometry
    core_r = well_r * (0.48 + 0.14 * f.glow)
    if f.state == "listening":
        # Tactile pulsing rings radiating across the bezel
        for idx in range(2):
            phase = ((f.now * 1.2 + idx * 0.5) % 1.0) if f.moving else (0.3 + idx * 0.35)
            rad = well_r * (0.45 + 0.75 * phase + 0.15 * f.level)
            ring = QColor(f.color)
            ring.setAlphaF(max(0.2, (1.0 - phase) * 0.85))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring, max(1.6, s * 0.038)))
            painter.drawEllipse(c, min(rad, s * 0.47), min(rad, s * 0.47))
    elif f.state == "thinking":
        # Three smooth beads orbiting the recessed channel
        base_angle = f.now * 2.6 if f.moving else 0.4
        orbit_r = well_r * 0.68
        bead_r = max(2.2, s * 0.055)
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            a = base_angle + i * (math.tau / 3)
            pos = QPointF(c.x() + math.cos(a) * orbit_r, c.y() + math.sin(a) * orbit_r)
            col = QColor(f.color)
            col.setAlphaF(0.95 if i == 0 else 0.58)
            painter.setBrush(col)
            painter.drawEllipse(pos, bead_r, bead_r)
    elif f.state == "speaking":
        # Soft luminous cushion + outer breathing voice collar
        collar = QColor(f.color)
        collar.setAlphaF(0.35 + 0.45 * f.level)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(collar, max(2.2, s * (0.045 + 0.04 * f.level))))
        painter.drawEllipse(c, well_r * (0.88 + 0.12 * f.level),
                            well_r * (0.88 + 0.12 * f.level))
    elif f.state == "error":
        # Raised alert cross inside the centre well
        painter.setPen(QPen(f.color, max(2.2, s * 0.062), Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        d = well_r * 0.36
        painter.drawLine(QPointF(c.x() - d, c.y() - d), QPointF(c.x() + d, c.y() + d))
        painter.drawLine(QPointF(c.x() + d, c.y() - d), QPointF(c.x() - d, c.y() + d))
        return

    # Glowing centre button bead (always non-zero alpha at center)
    bead = QRadialGradient(QPointF(c.x() - core_r * 0.25, c.y() - core_r * 0.25), core_r * 1.45)
    col = QColor(f.color)
    if f.state == "offline":
        col.setAlphaF(0.55)
    bead.setColorAt(0.0, col.lighter(145))
    bead.setColorAt(0.6, col)
    bead.setColorAt(1.0, col.darker(130))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(bead)
    painter.drawEllipse(c, core_r, core_r)


orbs.PAINTERS["neumorphic"] = _paint_orb


def _qss(p: theme.Palette, t: theme.Tokens) -> str:
    hi = "#343c52" if p.dark else "#ffffff"
    lo = "#10131b" if p.dark else "#b4c0d4"
    return f"""
    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox, QTimeEdit, QDateTimeEdit {{
        border-top: 1px solid {lo}; border-left: 1px solid {lo};
        border-bottom: 1px solid {hi}; border-right: 1px solid {hi};
        background: {mix(p.bg, lo, 0.16 if p.dark else 0.14)};
    }}
    QGroupBox, QFrame#Card {{
        border-top: 1px solid {hi}; border-left: 1px solid {hi};
        border-bottom: 1px solid {lo}; border-right: 1px solid {lo};
    }}
    """


def _palette(dark: bool, accent: str) -> theme.Palette:
    fill, fill_text = theme.accent_pair(accent)
    if dark:
        bg, surface_c, surface2, hover, pressed = (
            "#1c202a", "#212633", "#252b3a", "#2c3345", "#171a23")
        surfaces = (bg, surface_c, surface2, hover)
        focus = ensure_contrast(accent, surfaces, 3.0, prefer_light=True)
        outline = ensure_contrast("#6b7690", surfaces, 3.0, prefer_light=True)
        return theme.Palette(
            dark=True, bg=bg, surface=surface_c, surface2=surface2, hover=hover, pressed=pressed,
            text="#eef2fa", secondary="#c1c9da", muted="#9aa4ba",
            border="#333b4f", hairline=theme.rgba("#ffffff", 0.08),
            accent=accent, accent_fill=fill, accent_text=fill_text,
            accent_soft=mix(surface_c, accent, 0.24),
            danger="#f87171", success="#4ade80", warning="#fbbf24",
            scrim=theme.rgba("#0a0c12", 0.50), shadow_alpha=125,
            focus=focus, outline=outline,
        )
    bg, surface_c, surface2, hover, pressed = (
        "#e4e9f2", "#e7ecf5", "#eaf0f8", "#dce3ef", "#d2dae9")
    surfaces = (bg, surface_c, surface2, hover)
    focus = ensure_contrast(accent, surfaces, 3.0, prefer_light=False)
    outline = ensure_contrast("#5b6a85", surfaces, 3.0, prefer_light=False)
    return theme.Palette(
        dark=False, bg=bg, surface=surface_c, surface2=surface2, hover=hover, pressed=pressed,
        text="#182032", secondary="#36445e", muted="#4b5a75",
        border="#bcc6d9", hairline=theme.rgba("#ffffff", 0.72),
        accent=accent, accent_fill=fill, accent_text=fill_text,
        accent_soft=mix(surface_c, accent, 0.18),
        danger="#bd1e2c", success="#146c36", warning="#8e4f00",
        scrim=theme.rgba("#182032", 0.28), shadow_alpha=55,
        focus=focus, outline=outline,
    )


def build(dark: bool, accent: str, reduce_transparency: bool) -> theme.Tokens:
    p = _palette(dark, accent)
    if dark:
        raised = (theme.Shadow(-3, -3, 6, "#343d54", 0.65),
                  theme.Shadow(4, 4, 8, "#0b0d13", 0.78))
        pressed = (theme.Shadow(-1, -1, 2, "#0b0d13", 0.65),
                   theme.Shadow(1, 1, 2, "#343d54", 0.45))
        glow = (theme.Shadow(-2, -2, 5, "#343d54", 0.50),
                theme.Shadow(4, 4, 10, "#0b0d13", 0.75),
                theme.Shadow(0, 3, 12, accent, 0.28))
        isl_shadow = (theme.Shadow(-4, -4, 10, "#343d54", 0.45),
                      theme.Shadow(8, 10, 22, "#07090e", 0.72))
        isl_border = "#353e54"
    else:
        raised = (theme.Shadow(-3, -3, 6, "#ffffff", 0.88),
                  theme.Shadow(4, 4, 8, "#a6b3c8", 0.58))
        pressed = (theme.Shadow(-1, -1, 2, "#a6b3c8", 0.48),
                   theme.Shadow(1, 1, 2, "#ffffff", 0.72))
        glow = (theme.Shadow(-2, -2, 5, "#ffffff", 0.80),
                theme.Shadow(4, 4, 10, "#9eadc4", 0.55),
                theme.Shadow(0, 3, 10, accent, 0.24))
        isl_shadow = (theme.Shadow(-4, -4, 10, "#ffffff", 0.75),
                      theme.Shadow(8, 10, 22, "#97a6be", 0.55))
        isl_border = "#ffffff"

    return theme.Tokens(
        style="neumorphism",
        palette=p,
        island=p,  # soft clay island follows light/dark mode seamlessly
        text_fonts=FONTS,
        display_fonts=FONTS,
        body_weight=500,
        title_weight=700,
        sizes=((theme.CAPTION, 12), (theme.BODY, 13), (theme.TITLE, 16), (theme.DISPLAY, 21)),
        radius_control=12,
        radius_panel=18,
        radius_button=14,
        border=1,
        focus_width=2,
        raised=raised,
        pressed=pressed,
        glow=glow,
        backdrop="none",
        backdrop_colors=(),
        translucent=False,
        mica=False,
        expand=theme.SpringTokens(340.0, 0.86),
        collapse=theme.SpringTokens(500.0, 1.0),
        small=theme.SpringTokens(580.0, 0.92),
        orb="neumorphic",
        island_fill=p.bg,
        island_border=isl_border,
        island_highlight=55 if not dark else 34,
        island_shadow=isl_shadow,
        caption=True,
        qss=_qss,
    )
