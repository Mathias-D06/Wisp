"""Material 3 Expressive (D-063): dynamic tonal surfaces derived from the accent seed, generous
pill controls and rounded containers, Roboto Flex expressive typography, bouncy spatial springs,
and a morphing scalloped-flower orb."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient

from wisp.ui import theme
from wisp.ui.themes import orbs
from wisp.ui.themes._helpers import ensure_contrast, mix, tinted

FONTS = ("Roboto Flex", "Segoe UI")


def _scallop_path(center: QPointF, radius: float, lobes: int, depth: float,
                  rotation: float) -> QPainterPath:
    """Material 3 Expressive scalloped/flower closed smooth curve."""
    steps = max(48, lobes * 12)
    path = QPainterPath()
    for i in range(steps + 1):
        theta = rotation + (i / steps) * math.tau
        r = radius * (1.0 + depth * math.cos(lobes * (theta - rotation)))
        pt = QPointF(center.x() + r * math.cos(theta), center.y() + r * math.sin(theta))
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    path.closeSubpath()
    return path


def _paint_orb(painter: QPainter, f: orbs.OrbFrame) -> None:
    """Expressive M3 morphing scalloped flower/cookie with tonal container & state shapes."""
    s = f.size
    c = QPointF(s / 2, s / 2)
    r = s * 0.34 * f.scale
    painter.setPen(Qt.PenStyle.NoPen)

    if f.state == "listening":
        # 10-lobe sound-reactive blossom + inner tonal ring
        rot = (f.now * 0.9) if f.moving else 0.2
        outer = _scallop_path(c, r * (1.0 + 0.14 * f.level), 10, 0.14 + 0.08 * f.level, rot)
        soft = QColor(f.color)
        soft.setAlphaF(0.32)
        painter.fillPath(outer, soft)
        inner = _scallop_path(c, r * (0.76 + 0.10 * f.level), 10, 0.10, -rot * 0.7)
        painter.fillPath(inner, f.color)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(c, r * 0.26, r * 0.26)
        return

    if f.state == "thinking":
        # Rotating 4-petal expressive clover with bright centre core
        rot = (f.now * 2.2) if f.moving else 0.35
        clover = _scallop_path(c, r * 0.94, 4, 0.24, rot)
        painter.fillPath(clover, f.color)
        dot_col = QColor(f.color).lighter(165)
        painter.setBrush(dot_col)
        painter.drawEllipse(c, r * 0.34, r * 0.34)
        return

    if f.state == "speaking":
        # 12-lobe expressive vocal starburst + pulsing inner pill
        rot = (f.now * 1.4) if f.moving else 0.0
        bloom = _scallop_path(c, r * (0.96 + 0.16 * f.level), 12, 0.12 + 0.07 * f.level, rot)
        grad = QRadialGradient(c, r * 1.25)
        grad.setColorAt(0.0, QColor(f.color).lighter(145))
        grad.setColorAt(0.65, f.color)
        grad.setColorAt(1.0, QColor(f.color).darker(120))
        painter.fillPath(bloom, grad)
        pill_w = r * (0.72 + 0.25 * f.level)
        pill_h = r * 0.34
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(QRectF(c.x() - pill_w / 2, c.y() - pill_h / 2, pill_w, pill_h),
                                pill_h / 2, pill_h / 2)
        return

    if f.state == "error":
        # 4-point expressive alert star + bold exclamation
        badge = _scallop_path(c, r * 0.96, 4, 0.26, math.pi / 4)
        painter.fillPath(badge, f.color)
        mark = theme.qcolor(theme.current().on_danger)
        painter.setPen(QPen(mark, max(2.2, s * 0.058), Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(c.x(), c.y() - r * 0.36), QPointF(c.x(), c.y() + r * 0.08))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(mark)
        dot = max(1.6, s * 0.04)
        painter.drawEllipse(QPointF(c.x(), c.y() + r * 0.34), dot, dot)
        return

    if f.state == "offline":
        # Quiet rounded squircle
        sq = QRectF(c.x() - r * 0.78, c.y() - r * 0.78, r * 1.56, r * 1.56)
        painter.setBrush(f.color)
        painter.drawRoundedRect(sq, r * 0.45, r * 0.45)
        painter.setBrush(QColor(f.color).darker(145))
        painter.drawEllipse(c, r * 0.24, r * 0.24)
        return

    # Idle: serene slowly rotating 8-lobe M3 scalloped cookie
    rot = (f.now * 0.35) if f.moving else 0.15
    cookie = _scallop_path(c, r * (0.94 + 0.06 * f.glow), 8, 0.11, rot)
    grad = QRadialGradient(QPointF(c.x() - r * 0.2, c.y() - r * 0.2), r * 1.35)
    grad.setColorAt(0.0, QColor(f.color).lighter(135))
    grad.setColorAt(0.65, f.color)
    grad.setColorAt(1.0, QColor(f.color).darker(125))
    painter.fillPath(cookie, grad)
    inner = QColor("#ffffff")
    inner.setAlphaF(0.28 + 0.22 * f.glow)
    painter.setBrush(inner)
    painter.drawEllipse(c, r * 0.32, r * 0.32)


orbs.PAINTERS["material"] = _paint_orb


def _qss(p: theme.Palette, t: theme.Tokens) -> str:
    return f"""
    QTabBar::tab {{ border-radius: {t.button_radius}px; padding: 6px 14px; font-weight: 500; }}
    QTabBar::tab:selected {{ background: {p.accent_soft}; color: {p.text}; font-weight: 700; }}
    QPushButton#Tab:checked {{ background: {p.accent_soft}; font-weight: 700; }}
    QSlider::groove:horizontal {{ height: 8px; border-radius: 4px; background: {p.border}; }}
    QSlider::sub-page:horizontal {{ border-radius: 4px; background: {p.accent_fill}; }}
    QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -5px 0;
        border-radius: 9px; background: {p.accent_fill}; border: 2px solid {p.surface}; }}
    """


def _palette(dark: bool, accent: str) -> theme.Palette:
    fill, fill_text = theme.accent_pair(accent)
    if dark:
        bg = tinted("#121318", accent, 0.08)
        surface_c = tinted("#1b1d24", accent, 0.10)
        surface2 = tinted("#252832", accent, 0.12)
        hover = tinted("#2f3340", accent, 0.14)
        pressed = tinted("#393e4e", accent, 0.16)
        surfaces = (bg, surface_c, surface2, hover)
        focus = ensure_contrast(accent, surfaces, 3.0, prefer_light=True)
        outline = ensure_contrast(tinted("#888d9c", accent, 0.15), surfaces, 3.0, prefer_light=True)
        text = ensure_contrast(tinted("#f2f0f7", accent, 0.06), surfaces, 4.5, prefer_light=True)
        secondary = ensure_contrast(tinted("#cac6d6", accent, 0.08), surfaces, 4.5,
                                    prefer_light=True)
        muted = ensure_contrast(tinted("#a7a2b5", accent, 0.08), surfaces, 4.5, prefer_light=True)
        return theme.Palette(
            dark=True, bg=bg, surface=surface_c, surface2=surface2, hover=hover, pressed=pressed,
            text=text, secondary=secondary, muted=muted,
            border=tinted("#444757", accent, 0.14), hairline=theme.rgba(text, 0.12),
            accent=accent, accent_fill=fill, accent_text=fill_text,
            accent_soft=mix(surface2, accent, 0.28),
            danger="#ffb4ab", success="#7de29d", warning="#f7c85c",
            scrim=theme.rgba("#000000", 0.48), shadow_alpha=115,
            focus=focus, outline=outline, on_danger="#410002",
        )
    bg = tinted("#f8f7fc", accent, 0.05)
    surface_c = tinted("#f1eff8", accent, 0.08)
    surface2 = tinted("#e8e5f2", accent, 0.11)
    hover = tinted("#dfdbe9", accent, 0.13)
    pressed = tinted("#d4cfe2", accent, 0.16)
    surfaces = (bg, surface_c, surface2, hover)
    focus = ensure_contrast(accent, surfaces, 3.0, prefer_light=False)
    outline = ensure_contrast(tinted("#686475", accent, 0.14), surfaces, 3.0, prefer_light=False)
    text = ensure_contrast(tinted("#1a1922", accent, 0.08), surfaces, 4.5, prefer_light=False)
    secondary = ensure_contrast(tinted("#3c3948", accent, 0.10), surfaces, 4.5, prefer_light=False)
    muted = ensure_contrast(tinted("#524f60", accent, 0.10), surfaces, 4.5, prefer_light=False)
    return theme.Palette(
        dark=False, bg=bg, surface=surface_c, surface2=surface2, hover=hover, pressed=pressed,
        text=text, secondary=secondary, muted=muted,
        border=tinted("#c7c2d4", accent, 0.12), hairline=theme.rgba(text, 0.11),
        accent=accent, accent_fill=fill, accent_text=fill_text,
        accent_soft=mix(surface2, accent, 0.22),
        danger="#ba1a1a", success="#146c2e", warning="#8a4f00",
        scrim=theme.rgba("#1a1922", 0.30), shadow_alpha=48,
        focus=focus, outline=outline,
    )


def build(dark: bool, accent: str, reduce_transparency: bool) -> theme.Tokens:
    del reduce_transparency  # Material 3 Expressive uses solid tonal elevation surfaces
    p = _palette(dark, accent)
    shadow_col = "#000000" if dark else "#1c1b26"
    raised = (theme.Shadow(0, 2, 6, shadow_col, 0.26 if dark else 0.12),)
    pressed = (theme.Shadow(0, 1, 2, shadow_col, 0.22 if dark else 0.08),)
    glow = (theme.Shadow(0, 3, 10, accent, 0.26 if dark else 0.20),
            theme.Shadow(0, 2, 6, shadow_col, 0.22 if dark else 0.12))
    return theme.Tokens(
        style="material",
        palette=p,
        island=p,
        text_fonts=FONTS,
        display_fonts=FONTS,
        body_weight=400,
        title_weight=700,
        sizes=((theme.CAPTION, 12), (theme.BODY, 14), (theme.TITLE, 16), (theme.DISPLAY, 22)),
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
        expand=theme.SpringTokens(420.0, 0.72),  # lively M3 Expressive spatial bounce
        collapse=theme.SpringTokens(560.0, 1.0),
        small=theme.SpringTokens(640.0, 0.78),
        orb="material",
        island_fill=p.surface,
        island_border=p.hairline,
        island_highlight=36 if dark else 50,
        island_shadow=(theme.Shadow(0, 8, 22, shadow_col, 0.45 if dark else 0.20),),
        caption=True,
        qss=_qss,
    )
