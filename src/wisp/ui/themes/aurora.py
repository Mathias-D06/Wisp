"""Aurora (D-063): dark-only arctic night sky lit by emerald, cyan and violet northern-lights
ribbons, smoked-obsidian translucent panels, Sora futurist typography, and a spectral plasma orb."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient

from wisp.ui import theme
from wisp.ui.themes import orbs, surface
from wisp.ui.themes._helpers import ensure_contrast, mix, worst_surfaces

FONTS = ("Sora", "Segoe UI")
BACKDROP_COLORS = ("#050812", "#0a3b38", "#221545", "#0b304d")
EMERALD, CYAN, VIOLET = "#2dd4bf", "#38bdf8", "#a78bfa"


def _paint_backdrop(painter: QPainter, rect: QRectF, t: theme.Tokens, now: float) -> None:
    """Deep midnight obsidian sky with soft diagonal aurora curtains."""
    base = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    base.setColorAt(0.0, QColor("#040710"))
    base.setColorAt(1.0, QColor("#080d1c"))
    painter.fillRect(rect, base)

    w, h = rect.width(), rect.height()
    drift = 0.04 * math.sin(now * 0.25)
    ribbons = (
        (QPointF(w * (0.20 + drift), h * 0.14), max(w, h) * 0.56, "#0d5c55", 0.52),
        (QPointF(w * (0.78 - drift), h * 0.24), max(w, h) * 0.52, "#3b1f78", 0.48),
        (QPointF(w * 0.50, h * (0.84 + drift * 0.5)), max(w, h) * 0.54, "#0e4d73", 0.42),
    )
    painter.setPen(Qt.PenStyle.NoPen)
    for center, radius, col, alpha in ribbons:
        grad = QRadialGradient(center, max(1.0, radius))
        c0 = QColor(col)
        c0.setAlphaF(alpha)
        c1 = QColor(col)
        c1.setAlphaF(0.0)
        grad.setColorAt(0.0, c0)
        grad.setColorAt(1.0, c1)
        painter.setBrush(grad)
        painter.drawRect(rect)


def _paint_orb(painter: QPainter, f: orbs.OrbFrame) -> None:
    """Spectral bioluminescent aurora orb: multi-band plasma veil + radiant star core."""
    s = f.size
    c = QPointF(s / 2, s / 2)
    r = s * 0.34 * f.scale
    painter.setPen(Qt.PenStyle.NoPen)

    # Outer bioluminescent veil (blends state colour with emerald/violet harmonics)
    veil_r = s * 0.49
    veil = QRadialGradient(c, veil_r)
    v0 = QColor(f.color)
    v0.setAlphaF(min(0.85, 0.32 + 0.45 * f.glow))
    v1 = QColor(CYAN if f.state != "error" else f.color)
    v1.setAlphaF(0.18 if f.state != "offline" else 0.05)
    v2 = QColor(VIOLET)
    v2.setAlphaF(0.0)
    veil.setColorAt(0.18, v0)
    veil.setColorAt(0.62, v1)
    veil.setColorAt(1.0, v2)
    painter.setBrush(veil)
    painter.drawEllipse(c, veil_r, veil_r)

    if f.state == "listening":
        # Sweeping spectral flare arcs expanding with mic level
        phase = f.now * 2.0 if f.moving else 0.4
        for idx, col_hex in enumerate((EMERALD, CYAN, f.color.name())):
            arc_r = min(s * 0.46, r * (0.74 + 0.18 * idx + 0.16 * f.level))
            col = QColor(col_hex)
            col.setAlphaF(0.85 - idx * 0.18)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(col, max(1.5, s * 0.032), Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap))
            box = QRectF(c.x() - arc_r, c.y() - arc_r, arc_r * 2, arc_r * 2)
            start = (phase * 70 + idx * 115) % 360
            painter.drawArc(box, round(start * 16), 210 * 16)
    elif f.state == "thinking":
        # Twin counter-rotating comet arcs
        a1 = (f.now * 160.0) % 360.0 if f.moving else 30.0
        a2 = (-f.now * 110.0) % 360.0 if f.moving else 210.0
        for arc_r, ang, col_hex in ((r * 1.12, a1, EMERALD), (r * 0.78, a2, VIOLET)):
            box = QRectF(c.x() - arc_r, c.y() - arc_r, arc_r * 2, arc_r * 2)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(col_hex), max(1.8, s * 0.038), Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap))
            painter.drawArc(box, round(ang * 16), 115 * 16)
    elif f.state == "speaking":
        # Pulsating twin harmonic aurora wave rings
        for idx, col_hex in enumerate((f.color.name(), EMERALD)):
            wave = (0.5 + 0.5 * math.sin(f.now * 6.5 + idx * 1.8)) if f.moving else 0.7
            ring_r = min(s * 0.46, r * (0.78 + 0.28 * f.level * wave + idx * 0.14))
            col = QColor(col_hex)
            col.setAlphaF(0.82 - idx * 0.25)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(col, max(1.8, s * (0.034 + 0.024 * f.level))))
            painter.drawEllipse(c, ring_r, ring_r)
    elif f.state == "error":
        # Crimson flare ring + crisp starburst core
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(f.color, max(2.0, s * 0.044)))
        painter.drawEllipse(c, r * 0.96, r * 0.96)
        painter.setPen(QPen(QColor("#ffffff"), max(1.8, s * 0.042), Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        for i in range(4):
            a = i * (math.pi / 4)
            arm = r * (0.52 if i % 2 == 0 else 0.34)
            painter.drawLine(QPointF(c.x() - math.cos(a) * arm, c.y() - math.sin(a) * arm),
                             QPointF(c.x() + math.cos(a) * arm, c.y() + math.sin(a) * arm))
        return
    elif f.state == "offline":
        # Dim eclipse ring with quiet central star dot
        ring = QColor(f.color)
        ring.setAlphaF(0.55)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ring, max(1.4, s * 0.03)))
        painter.drawEllipse(c, r * 0.82, r * 0.82)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ring)
        painter.drawEllipse(c, r * 0.24, r * 0.24)
        return
    else:
        # Idle: luminous outer spectral ring
        ring = QLinearGradient(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
        ring.setColorAt(0.0, QColor(EMERALD))
        ring.setColorAt(0.5, f.color)
        ring.setColorAt(1.0, QColor(VIOLET))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ring, max(1.6, s * 0.036)))
        painter.drawEllipse(c, r * 0.88, r * 0.88)

    # Radiant star core (always non-zero alpha at centre)
    core_r = r * (0.48 + 0.10 * f.glow + 0.10 * f.level)
    core = QRadialGradient(c, core_r)
    core.setColorAt(0.0, QColor("#ffffff"))
    core.setColorAt(0.45, f.color.lighter(135))
    core.setColorAt(1.0, f.color)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(core)
    painter.drawEllipse(c, core_r, core_r)


surface.BACKDROPS["aurora"] = _paint_backdrop
orbs.PAINTERS["aurora"] = _paint_orb


def _qss(p: theme.Palette, t: theme.Tokens) -> str:
    rim = theme.rgba(p.accent, 0.42)
    return f"""
    QGroupBox, QFrame#Card {{ border-top: 1px solid {rim}; }}
    QPushButton:hover {{ border-color: {rim}; }}
    QTabBar::tab:selected {{ border: 1px solid {rim}; background: {p.surface2}; }}
    QProgressBar#Thin::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {EMERALD}, stop:0.5 {p.accent}, stop:1 {VIOLET}); }}
    """


def _palette(accent: str, solid_mode: bool, backdrop: tuple[str, ...]) -> theme.Palette:
    fill, fill_text = theme.accent_pair(accent)
    translucent = not solid_mode
    bg = "#060913"
    surface_c = "#0e1526" if solid_mode else theme.rgba("#0e1528", 0.80)
    surface2 = "#162038" if solid_mode else theme.rgba("#16213b", 0.86)
    hover = "#1f2d4d" if solid_mode else theme.rgba("#1f2e52", 0.92)
    pressed = "#283961" if solid_mode else theme.rgba("#283b66", 0.96)
    worst = worst_surfaces((bg, surface_c, surface2, hover), bg, backdrop, translucent)
    focus = ensure_contrast(accent, worst, 3.0, prefer_light=True)
    outline = ensure_contrast(mix("#627aa8", accent, 0.25), worst, 3.0, prefer_light=True)
    return theme.Palette(
        dark=True, bg=bg, surface=surface_c, surface2=surface2, hover=hover, pressed=pressed,
        text="#eef5ff", secondary="#bdd0e8", muted="#95adc9",
        border="#2b3d63", hairline=theme.rgba("#99d5ff", 0.18),
        accent=accent, accent_fill=fill, accent_text=fill_text,
        accent_soft=mix("#0e1526", accent, 0.28) if solid_mode else theme.rgba(
            mix("#0e1528", accent, 0.32), 0.88),
        danger="#fb7185", success=EMERALD, warning="#fbbf24",
        scrim=theme.rgba("#02040a", 0.56), shadow_alpha=135,
        focus=focus, outline=outline,
    )


def build(dark: bool, accent: str, reduce_transparency: bool) -> theme.Tokens:
    del dark  # Aurora is DARK_ONLY
    backdrop = () if reduce_transparency else BACKDROP_COLORS
    p = _palette(accent, reduce_transparency, backdrop)
    raised = (theme.Shadow(0, 6, 16, "#02040a", 0.52),)
    pressed = (theme.Shadow(0, 2, 6, "#02040a", 0.45),)
    glow = (theme.Shadow(0, 0, 14, accent, 0.42),
            theme.Shadow(0, 4, 12, "#02040a", 0.50))
    return theme.Tokens(
        style="aurora",
        palette=p,
        island=p,
        text_fonts=FONTS,
        display_fonts=FONTS,
        body_weight=400,
        title_weight=600,
        sizes=((theme.CAPTION, 12), (theme.BODY, 13), (theme.TITLE, 16), (theme.DISPLAY, 21)),
        radius_control=10,
        radius_panel=14,
        radius_button=10,
        border=1,
        focus_width=2,
        raised=raised,
        pressed=pressed,
        glow=glow,
        backdrop="none" if reduce_transparency else "aurora",
        backdrop_colors=backdrop,
        translucent=not reduce_transparency,
        mica=False,
        expand=theme.SpringTokens(360.0, 0.78),
        collapse=theme.SpringTokens(500.0, 1.0),
        small=theme.SpringTokens(600.0, 0.86),
        orb="aurora",
        island_fill="#080d1a" if reduce_transparency else theme.rgba("#070c18", 0.90),
        island_border=theme.rgba(accent, 0.45),
        island_highlight=48,
        island_shadow=(theme.Shadow(0, 8, 22, "#02040a", 0.72),
                       theme.Shadow(0, 0, 16, accent, 0.28)),
        caption=True,
        qss=_qss,
    )
