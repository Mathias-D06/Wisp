"""Liquid Glass (D-064): Apple iOS 26 / macOS Tahoe-inspired optical glass — neutral
crystalline translucency, real Windows 11 Acrylic where supported, native QPainter convex
meniscus gloss and diagonal dual-corner specular refraction rims, full capsule geometry,
mode-following floating glass Island, and a crystal-clear optical lens orb."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

from wisp.ui import theme
from wisp.ui.themes import orbs, surface
from wisp.ui.themes._helpers import ensure_contrast, mix, worst_surfaces

TEXT_FONTS = ("SF Pro Text", "Segoe UI Variable Text", "Manrope", "Segoe UI")
DISPLAY_FONTS = ("SF Pro Display", "Segoe UI Variable Display", "Manrope", "Segoe UI")
DARK_BACKDROP = ("#0d1016", "#1c2636", "#233142", "#282d38")
LIGHT_BACKDROP = ("#dce7f2", "#c8ddf2", "#dce9f5", "#eaeff6")


def _paint_backdrop(painter: QPainter, rect: QRectF, t: theme.Tokens, _now: float) -> None:
    """macOS Tahoe-inspired soft optical atmosphere for non-Acrylic windows and screenshots."""
    colors = t.backdrop_colors or (DARK_BACKDROP if t.palette.dark else LIGHT_BACKDROP)
    base, c1, c2, c3 = (colors + (colors[-1],) * 4)[:4]
    w, h = rect.width(), rect.height()
    dark = t.palette.dark

    # Clean vertical atmospheric base (cool silver-ice / obsidian-graphite, zero purple)
    grad = QLinearGradient(QPointF(0, 0), QPointF(0, h))
    grad.setColorAt(0.0, QColor(mix(base, c1, 0.36 if dark else 0.50)))
    grad.setColorAt(0.48, QColor(mix(base, c2, 0.24 if dark else 0.28)))
    grad.setColorAt(1.0, QColor(mix(base, c3, 0.42 if dark else 0.65)))
    painter.fillRect(rect, grad)

    # Soft diffused ambient lens depth pools
    painter.setPen(Qt.PenStyle.NoPen)
    pools = (
        (QPointF(w * 0.20, h * 0.14), max(w, h) * 0.58,
         "#b6d4f2" if not dark else "#496582", 0.55 if not dark else 0.26),
        (QPointF(w * 0.84, h * 0.24), max(w, h) * 0.52,
         "#ffffff" if not dark else "#647a96", 0.68 if not dark else 0.16),
        (QPointF(w * 0.42, h * 0.88), max(w, h) * 0.60,
         "#c0d8ee" if not dark else "#283649", 0.48 if not dark else 0.32),
    )
    for center, radius, col, alpha in pools:
        radial = QRadialGradient(center, max(1.0, radius))
        inner = QColor(col)
        inner.setAlphaF(alpha)
        outer = QColor(col)
        outer.setAlphaF(0.0)
        radial.setColorAt(0.0, inner)
        radial.setColorAt(1.0, outer)
        painter.setBrush(radial)
        painter.drawRect(rect)

    # Large frosted curved glass-lens discs inspired by WWDC25 Tahoe key art
    arcs = (
        (QPointF(w * 0.78, h * 0.76), max(w, h) * 0.42, 0.08 if dark else 0.30),
        (QPointF(w * 0.16, h * 0.30), max(w, h) * 0.32, 0.06 if dark else 0.24),
    )
    for center, radius, fill_alpha in arcs:
        lens_grad = QRadialGradient(
            QPointF(center.x() - radius * 0.25, center.y() - radius * 0.28),
            max(1.0, radius * 1.35),
        )
        top = QColor("#ffffff")
        top.setAlphaF(fill_alpha)
        mid = QColor(c2)
        mid.setAlphaF(fill_alpha * 0.35)
        lens_grad.setColorAt(0.0, top)
        lens_grad.setColorAt(0.65, mid)
        lens_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(lens_grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(center, radius, radius)

        # Delicate refracted rim on the glass disc
        rim = QLinearGradient(
            QPointF(center.x() - radius, center.y() - radius),
            QPointF(center.x() + radius, center.y() + radius),
        )
        bright = QColor("#ffffff")
        bright.setAlphaF(0.18 if dark else 0.62)
        mid_edge = QColor("#ffffff")
        mid_edge.setAlphaF(0.02 if dark else 0.12)
        bounce = QColor("#d6ecff" if dark else "#ffffff")
        bounce.setAlphaF(0.12 if dark else 0.42)
        rim.setColorAt(0.0, bright)
        rim.setColorAt(0.5, mid_edge)
        rim.setColorAt(1.0, bounce)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rim, 1.3))
        painter.drawEllipse(center, radius, radius)

    # Subtle diagonal specular horizon veil
    veil = QLinearGradient(QPointF(0, 0), QPointF(w, h * 0.55))
    v1 = QColor("#ffffff")
    v1.setAlphaF(0.05 if dark else 0.28)
    v2 = QColor("#ffffff")
    v2.setAlphaF(0.0)
    veil.setColorAt(0.0, v1)
    veil.setColorAt(0.55, v2)
    veil.setColorAt(1.0, v2)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(veil)
    painter.drawRect(rect)


def _paint_acrylic_veil(painter: QPainter, rect: QRectF, t: theme.Tokens) -> None:
    """Whisper-thin optical glaze for real live Windows 11 Acrylic desktop blur."""
    dark = t.palette.dark
    tint = QColor("#0d1016" if dark else "#ffffff")
    tint.setAlphaF(0.24 if dark else 0.22)
    painter.fillRect(rect, tint)

    # Delicate top specular wash matching curved glass catching ambient overhead light
    wash = QLinearGradient(QPointF(0, rect.top()), QPointF(0, rect.top() + rect.height() * 0.35))
    hi = QColor("#ffffff")
    hi.setAlphaF(0.06 if dark else 0.22)
    zero = QColor(0, 0, 0, 0)
    wash.setColorAt(0.0, hi)
    wash.setColorAt(1.0, zero)
    painter.fillRect(rect, wash)


def _draw_optical_glass(
    painter: QPainter,
    path: QPainterPath,
    rect: QRectF,
    dark: bool,
    *,
    is_button: bool = False,
    is_primary: bool = False,
    down: bool = False,
    hover_boost: float = 0.0,
) -> None:
    """Paint Apple Liquid Glass convex upper meniscus gloss, subtle chromatic inner hairline,
    and diagonal dual-corner specular refraction rim."""
    if rect.width() < 4 or rect.height() < 4:
        return

    # 1. Convex upper specular meniscus gloss (clipped to rounded shape)
    painter.save()
    painter.setClipPath(path)
    gloss_h = rect.height() * (0.42 if is_button else 0.24)
    gloss = QLinearGradient(QPointF(0, rect.top()), QPointF(0, rect.top() + max(1.0, gloss_h)))
    if is_button:
        top_a = (0.14 if dark else 0.28) * (0.45 if down else 1.0)
        if is_primary:
            top_a = 0.22 * (0.45 if down else 1.0)
    else:
        top_a = (0.09 if dark else 0.26) + hover_boost * 0.05
    g0 = QColor("#ffffff")
    g0.setAlphaF(min(0.55, top_a))
    g1 = QColor("#ffffff")
    g1.setAlphaF(min(0.28, top_a * 0.30))
    g2 = QColor(0, 0, 0, 0)
    gloss.setColorAt(0.0, g0)
    gloss.setColorAt(0.45, g1)
    gloss.setColorAt(1.0, g2)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gloss)
    painter.drawRect(QRectF(rect.left(), rect.top(), rect.width(), gloss_h + 1.0))

    # Subtle bottom internal caustic bounce on compact cards / Island only
    if not is_button and 36 <= rect.height() <= 140:
        bounce_h = min(18.0, rect.height() * 0.22)
        bounce_grad = QLinearGradient(
            QPointF(0, rect.bottom() - bounce_h), QPointF(0, rect.bottom())
        )
        b_col = QColor("#d9f0ff" if dark else "#ffffff")
        b_col.setAlphaF((0.05 if dark else 0.16) + hover_boost * 0.03)
        bounce_grad.setColorAt(0.0, QColor(0, 0, 0, 0))
        bounce_grad.setColorAt(1.0, b_col)
        painter.setBrush(bounce_grad)
        painter.drawRect(
            QRectF(rect.left(), rect.bottom() - bounce_h, rect.width(), bounce_h + 1.0)
        )
    painter.restore()

    # 2. Whisper-thin chromatic prism inner edge on compact cards & Island
    if not is_button and 24 < rect.height() <= 140 and rect.width() > 24:
        inset_rect = rect.adjusted(1.0, 1.0, -1.0, -1.0)
        r_in = max(0.0, min(inset_rect.width(), inset_rect.height()) / 2.0)
        prism = QLinearGradient(inset_rect.topLeft(), inset_rect.bottomRight())
        p_tl = QColor("#bce8ff" if dark else "#d8ecff")
        p_tl.setAlphaF(0.16 if dark else 0.36)
        p_mid = QColor(0, 0, 0, 0)
        p_br = QColor("#f2f6ff" if dark else "#e9e6ff")
        p_br.setAlphaF(0.12 if dark else 0.26)
        prism.setColorAt(0.0, p_tl)
        prism.setColorAt(0.45, p_mid)
        prism.setColorAt(1.0, p_br)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(prism, 1.0))
        if rect.height() <= 64:
            painter.drawRoundedRect(inset_rect, r_in, r_in)
        else:
            painter.drawPath(path)

    # 3. Apple's signature diagonal dual-corner optical specular rim
    tl_a = (0.62 if dark else 0.96) + hover_boost * 0.14
    q1_a = (0.18 if dark else 0.36) + hover_boost * 0.06
    mid_a = (0.05 if dark else 0.14) + hover_boost * 0.04
    q3_a = (0.16 if dark else 0.34) + hover_boost * 0.05
    br_a = (0.42 if dark else 0.80) + hover_boost * 0.10
    if is_primary:
        tl_a = min(1.0, tl_a + 0.16)
        br_a = min(1.0, br_a + 0.12)
    if down:
        tl_a *= 0.65
        br_a *= 0.65

    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    for stop, alpha, tint in (
        (0.00, tl_a, "#ffffff"),
        (0.24, q1_a, "#f2f8ff"),
        (0.50, mid_a, "#ffffff"),
        (0.78, q3_a, "#e5f2ff"),
        (1.00, br_a, "#ffffff"),
    ):
        col = QColor(tint)
        col.setAlphaF(min(1.0, alpha))
        rim.setColorAt(stop, col)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(rim, 1.25))
    painter.drawPath(path)


def _paint_glass_overlay(
    painter: QPainter,
    rect: QRectF,
    radius: float,
    t: theme.Tokens,
    is_button: bool,
    is_primary: bool,
    down: bool,
) -> None:
    path = QPainterPath()
    r = min(radius, rect.width() / 2.0, rect.height() / 2.0)
    path.addRoundedRect(rect, r, r)
    _draw_optical_glass(
        painter,
        path,
        rect,
        t.palette.dark,
        is_button=is_button,
        is_primary=is_primary,
        down=down,
    )


def _paint_island_glass(
    painter: QPainter,
    main: QRectF,
    radius: float,
    t: theme.Tokens,
    circle: QRectF | None,
    hover_t: float,
) -> None:
    if not t.island.dark:
        # Delicate outer slate hairline so light-mode clear glass reads crisply over pure white.
        outer_path = QPainterPath()
        outer_path.addRoundedRect(main, radius, radius)
        edge = QColor("#3a4a63")
        edge.setAlphaF(0.16 + hover_t * 0.06)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(edge, 1.0))
        painter.drawPath(outer_path)
    inner = main.adjusted(0.6, 0.6, -0.6, -0.6)
    r = max(0.0, radius - 0.6)
    path = QPainterPath()
    path.addRoundedRect(inner, r, r)
    _draw_optical_glass(
        painter,
        path,
        inner,
        t.island.dark,
        is_button=False,
        is_primary=False,
        down=False,
        hover_boost=hover_t,
    )
    if circle is not None and circle.width() > 4:
        c_rect = circle.adjusted(0.6, 0.6, -0.6, -0.6)
        c_path = QPainterPath()
        c_path.addEllipse(c_rect)
        _draw_optical_glass(
            painter,
            c_path,
            c_rect,
            t.island.dark,
            is_button=False,
            is_primary=False,
            down=False,
            hover_boost=hover_t,
        )


def _droplet_path(c: QPointF, base_r: float, f: orbs.OrbFrame) -> QPainterPath:
    """Smooth spherical optical lens contour with gentle liquid ripple when active."""
    steps = 48
    amp = 0.0
    if f.moving and f.state != "offline":
        if f.state in ("listening", "speaking"):
            amp = 0.04 + 0.07 * f.level
        elif f.state == "thinking":
            amp = 0.036
        else:
            amp = 0.02
    pts: list[QPointF] = []
    for i in range(steps):
        theta = (2.0 * math.pi * i) / steps
        if amp > 0:
            wobble = (
                math.sin(3.0 * theta + f.now * 2.1) * 0.6
                + math.cos(2.0 * theta - f.now * 1.6) * 0.4
            )
            r = base_r * (1.0 + amp * wobble)
        else:
            r = base_r
        pts.append(QPointF(c.x() + math.cos(theta) * r, c.y() + math.sin(theta) * r))
    path = QPainterPath()
    first = (pts[-1] + pts[0]) * 0.5
    path.moveTo(first)
    for i in range(steps):
        nxt = pts[(i + 1) % steps]
        mid = (pts[i] + nxt) * 0.5
        path.quadTo(pts[i], mid)
    path.closeSubpath()
    return path


def _paint_orb(painter: QPainter, f: orbs.OrbFrame) -> None:
    """Crystal-clear optical glass lens orb with dome window highlight, internal caustic focus,
    subtle chromatic prism rim, and 6 distinct voice states."""
    s = f.size
    c = QPointF(s / 2, s / 2)
    r = s * 0.34 * f.scale
    drop = _droplet_path(c, r, f)
    painter.setPen(Qt.PenStyle.NoPen)

    # Soft optical halo
    if f.glow > 0.01:
        halo = QRadialGradient(c, s * 0.5)
        inner = QColor(f.color)
        inner.setAlphaF(min(0.75, 0.40 * f.glow))
        outer = QColor(f.color)
        outer.setAlphaF(0.0)
        halo.setColorAt(0.26, inner)
        halo.setColorAt(1.0, outer)
        painter.setBrush(halo)
        painter.drawEllipse(c, s * 0.49, s * 0.49)

    # Clear crystal lens body tinted delicately by state colour
    body = QRadialGradient(QPointF(c.x() - r * 0.28, c.y() - r * 0.30), r * 1.48)
    pearl = QColor("#ffffff")
    pearl.setAlphaF(0.84 if f.state != "offline" else 0.40)
    tint = QColor(f.color).lighter(118)
    tint.setAlphaF(0.56 if f.state != "offline" else 0.28)
    edge = QColor(f.color).darker(145)
    edge.setAlphaF(0.78 if f.state != "offline" else 0.44)
    body.setColorAt(0.0, pearl)
    body.setColorAt(0.42, tint)
    body.setColorAt(1.0, edge)
    painter.setBrush(body)
    painter.drawPath(drop)

    # Internal caustic focus & subtle chromatic edge dispersion
    painter.save()
    painter.setClipPath(drop)
    caustic_c = QPointF(c.x() + r * 0.34, c.y() + r * 0.38)
    caustic = QRadialGradient(caustic_c, r * 0.70)
    b_col = QColor("#e3f6ff" if f.state != "error" else "#ffe0e6")
    b_col.setAlphaF(0.58 if f.state != "offline" else 0.20)
    caustic.setColorAt(0.0, b_col)
    caustic.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.setBrush(caustic)
    painter.drawEllipse(caustic_c, r * 0.70, r * 0.70)

    # Subtle dome window reflection across top
    dome_c = QPointF(c.x() - r * 0.24, c.y() - r * 0.44)
    dome = QRadialGradient(dome_c, r * 0.62)
    d_hi = QColor("#ffffff")
    d_hi.setAlphaF(0.65 if f.state != "offline" else 0.26)
    dome.setColorAt(0.0, d_hi)
    dome.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.setBrush(dome)
    painter.drawEllipse(dome_c, r * 0.62, r * 0.42)
    painter.restore()

    # Chromatic prism inner edge
    prism = QLinearGradient(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
    c_cyan = QColor("#b8ebff")
    c_cyan.setAlphaF(0.42 if f.state != "offline" else 0.16)
    c_clear = QColor(0, 0, 0, 0)
    c_pearl = QColor("#fff1fa")
    c_pearl.setAlphaF(0.32 if f.state != "offline" else 0.12)
    prism.setColorAt(0.0, c_cyan)
    prism.setColorAt(0.5, c_clear)
    prism.setColorAt(1.0, c_pearl)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(prism, max(1.1, s * 0.022)))
    painter.drawPath(_droplet_path(c, r * 0.91, f))

    # Crisp diagonal optical outer rim
    rim = QLinearGradient(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
    top_rim = QColor("#ffffff")
    top_rim.setAlphaF(0.96 if f.state != "offline" else 0.46)
    mid_rim = QColor("#ffffff")
    mid_rim.setAlphaF(0.20)
    bot_rim = QColor("#ebf6ff")
    bot_rim.setAlphaF(0.76 if f.state != "offline" else 0.26)
    rim.setColorAt(0.0, top_rim)
    rim.setColorAt(0.5, mid_rim)
    rim.setColorAt(1.0, bot_rim)
    painter.setPen(QPen(rim, max(1.3, s * 0.028)))
    painter.drawPath(drop)

    # Top-left meniscus highlight arc
    meniscus = QColor("#ffffff")
    meniscus.setAlphaF(0.86 if f.state != "offline" else 0.30)
    painter.setPen(
        QPen(meniscus, max(1.1, s * 0.022), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    )
    arc_box = QRectF(c.x() - r * 0.72, c.y() - r * 0.72, r * 1.44, r * 1.44)
    painter.drawArc(arc_box, 102 * 16, 54 * 16)

    # State-distinct geometry (legible without colour)
    if f.state == "listening":
        for ring in range(2):
            phase = ((f.now * 1.2 + ring * 0.5) % 1.0) if f.moving else (0.3 + ring * 0.35)
            rad = r * (0.45 + 0.72 * phase + 0.12 * f.level)
            col = QColor("#ffffff")
            col.setAlphaF(max(0.18, (1.0 - phase) * 0.84))
            painter.setPen(QPen(col, max(1.2, s * 0.024)))
            painter.drawEllipse(c, min(rad, s * 0.47), min(rad, s * 0.47))
    elif f.state == "thinking":
        painter.setPen(Qt.PenStyle.NoPen)
        base_ang = (f.now * 2.6) if f.moving else 0.6
        for idx in range(3):
            ang = base_ang + idx * (2.0 * math.pi / 3.0)
            orbit_r = r * 0.50
            pt = QPointF(c.x() + math.cos(ang) * orbit_r, c.y() + math.sin(ang) * orbit_r)
            dot_r = max(1.6, s * (0.044 + 0.012 * idx))
            col = QColor("#ffffff")
            col.setAlphaF(0.70 + 0.14 * idx)
            painter.setBrush(col)
            painter.drawEllipse(pt, dot_r, dot_r)
    elif f.state == "speaking":
        painter.save()
        painter.setClipPath(drop)
        wave = QPainterPath()
        amp = r * (0.14 + 0.32 * (0.35 + 0.65 * f.level))
        phase = f.now * 9.0 if f.moving else 0.4
        left = c.x() - r * 0.84
        span = r * 1.68
        for step in range(25):
            t_x = step / 24.0
            x = left + span * t_x
            env = math.sin(math.pi * t_x)
            y = c.y() + math.sin(t_x * math.pi * 3.0 + phase) * amp * env
            if step == 0:
                wave.moveTo(x, y)
            else:
                wave.lineTo(x, y)
        painter.setPen(
            QPen(
                QColor("#ffffff"),
                max(1.5, s * 0.036),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(wave)
        painter.restore()
    elif f.state == "error":
        painter.setPen(
            QPen(QColor("#ffffff"), max(2.0, s * 0.056), Qt.PenStyle.SolidLine,
                 Qt.PenCapStyle.RoundCap)
        )
        painter.drawLine(QPointF(c.x(), c.y() - r * 0.38), QPointF(c.x(), c.y() + r * 0.10))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff"))
        dot = max(1.5, s * 0.038)
        painter.drawEllipse(QPointF(c.x(), c.y() + r * 0.35), dot, dot)
    elif f.state == "offline":
        col = QColor("#ffffff")
        col.setAlphaF(0.52)
        painter.setPen(QPen(col, max(1.3, s * 0.028)))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(c, r * 0.38, r * 0.38)
    else:
        # Idle: luminous pearl lens core
        core_r = r * (0.32 + 0.07 * f.glow)
        core = QRadialGradient(QPointF(c.x() - core_r * 0.16, c.y() - core_r * 0.16), core_r)
        white = QColor("#ffffff")
        white.setAlphaF(0.95)
        fade = QColor(f.color).lighter(165)
        fade.setAlphaF(0.0)
        core.setColorAt(0.0, white)
        core.setColorAt(1.0, fade)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(core)
        painter.drawEllipse(c, core_r, core_r)


def _qss(p: theme.Palette, t: theme.Tokens) -> str:
    if not t.translucent:
        return f"""
        QGroupBox, QFrame#Card {{ border: 1px solid {p.border}; }}
        QPushButton {{ border: 1px solid {p.border}; }}
        """
    # Clean uniform borders in QSS — diagonal specular rims & convex sheen are painted natively
    # via SurfaceLayer's GLASS_OVERLAYS so pill corners have zero Qt QSS border artifacts.
    tab_fill = theme.rgba("#ffffff", 0.16 if p.dark else 0.80)
    tab_border = theme.rgba("#ffffff", 0.28 if p.dark else 0.90)
    btn_border = theme.rgba("#ffffff", 0.18) if p.dark else theme.rgba("#3a4a63", 0.22)
    groove = theme.rgba("#ffffff", 0.20) if p.dark else theme.rgba("#3a4a63", 0.20)
    handle_border = theme.rgba("#ffffff", 0.65) if p.dark else theme.rgba("#3a4a63", 0.35)
    return f"""
    QGroupBox, QFrame#Card {{
        background: {p.surface};
        border: 1px solid {p.hairline};
    }}
    QPushButton {{
        border: 1px solid {btn_border};
        min-height: 18px;
    }}
    QPushButton:focus {{
        border: 2px solid {p.focus or p.accent};
    }}
    QTabBar::tab {{
        border-radius: 12px;
    }}
    QTabBar::tab:selected {{
        background: {tab_fill};
        border: 1px solid {tab_border};
    }}
    QSlider::groove:horizontal {{
        background: {groove};
        height: 6px;
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: {p.accent};
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: #ffffff;
        border: 1px solid {handle_border};
        width: 18px;
        height: 18px;
        margin: -6px 0;
        border-radius: 9px;
    }}
    """


surface.BACKDROPS["liquid_glass"] = _paint_backdrop
surface.ACRYLIC_VEILS["liquid_glass"] = _paint_acrylic_veil
surface.GLASS_OVERLAYS["liquid_glass"] = _paint_glass_overlay
surface.ISLAND_GLASS["liquid_glass"] = _paint_island_glass
orbs.PAINTERS["liquid_glass"] = _paint_orb


def _palette(
    dark: bool, accent: str, solid_mode: bool, backdrop: tuple[str, ...]
) -> theme.Palette:
    fill, fill_text = theme.accent_pair(accent)
    translucent = not solid_mode
    if dark:
        bg = "#0d1016"
        surface_c = "#161a22" if solid_mode else theme.rgba("#161a22", 0.56)
        surface2 = "#212630" if solid_mode else theme.rgba("#262c38", 0.64)
        hover = "#2c3340" if solid_mode else theme.rgba("#333b4a", 0.74)
        pressed = "#363e4e" if solid_mode else theme.rgba("#3e4759", 0.84)
        worst = worst_surfaces((bg, surface_c, surface2, hover), bg, backdrop, translucent)
        focus = ensure_contrast(accent, worst, 3.0, prefer_light=True)
        outline = ensure_contrast("#96a1b5", worst, 3.0, prefer_light=True)
        return theme.Palette(
            dark=True,
            bg=bg,
            surface=surface_c,
            surface2=surface2,
            hover=hover,
            pressed=pressed,
            text="#f8fafc",
            secondary="#d4dae6",
            muted="#a8b2c4",
            border="#444d5e",
            hairline=theme.rgba("#ffffff", 0.16),
            accent=accent,
            accent_fill=fill,
            accent_text=fill_text,
            accent_soft=mix("#161a22", accent, 0.28)
            if solid_mode
            else theme.rgba(mix("#1a202c", accent, 0.34), 0.76),
            danger="#fb7185",
            success="#4ade80",
            warning="#fbbf24",
            scrim=theme.rgba("#06080c", 0.44),
            shadow_alpha=120,
            focus=focus,
            outline=outline,
        )
    bg = "#dce7f2"
    surface_c = "#f6f9fc" if solid_mode else theme.rgba("#ffffff", 0.58)
    surface2 = "#ffffff" if solid_mode else theme.rgba("#ffffff", 0.76)
    hover = "#eef4fa" if solid_mode else theme.rgba("#ffffff", 0.88)
    pressed = "#e0eaf5" if solid_mode else theme.rgba("#edf4fc", 0.94)
    worst = worst_surfaces((bg, surface_c, surface2, hover), bg, backdrop, translucent)
    focus = ensure_contrast(accent, worst, 3.0, prefer_light=False)
    outline = ensure_contrast("#5b6678", worst, 3.0, prefer_light=False)
    return theme.Palette(
        dark=False,
        bg=bg,
        surface=surface_c,
        surface2=surface2,
        hover=hover,
        pressed=pressed,
        text="#0f131a",
        secondary="#2c3442",
        muted="#465063",
        border="#b7c4d4",
        hairline=theme.rgba("#ffffff", 0.72),
        accent=accent,
        accent_fill=fill,
        accent_text=fill_text,
        accent_soft=mix("#f6f9fc", accent, 0.16)
        if solid_mode
        else theme.rgba(mix("#ffffff", accent, 0.20), 0.84),
        danger="#be123c",
        success="#157347",
        warning="#9a5200",
        scrim=theme.rgba("#0f1520", 0.22),
        shadow_alpha=44,
        focus=focus,
        outline=outline,
    )


def build(dark: bool, accent: str, reduce_transparency: bool) -> theme.Tokens:
    backdrop = () if reduce_transparency else (DARK_BACKDROP if dark else LIGHT_BACKDROP)
    p = _palette(dark, accent, reduce_transparency, backdrop)
    # Island follows dark/light mode in Liquid Glass
    island_p = _palette(dark, accent, reduce_transparency, backdrop)
    shadow_col = "#000000" if dark else "#1f324d"
    raised = (
        theme.Shadow(0, 10, 22, shadow_col, 0.36 if dark else 0.12),
        theme.Shadow(0, 2, 6, shadow_col, 0.22 if dark else 0.06),
    )
    pressed = (theme.Shadow(0, 2, 6, shadow_col, 0.28 if dark else 0.08),)
    glow = (
        theme.Shadow(0, 6, 16, accent, 0.32 if dark else 0.22),
        theme.Shadow(0, 4, 10, shadow_col, 0.26 if dark else 0.10),
    )
    island_fill = (
        ("#12151c" if dark else "#f4f7fb")
        if reduce_transparency
        else (theme.rgba("#141820", 0.82) if dark else theme.rgba("#ffffff", 0.78))
    )
    return theme.Tokens(
        style="liquid_glass",
        palette=p,
        island=island_p,
        text_fonts=TEXT_FONTS,
        display_fonts=DISPLAY_FONTS,
        body_weight=400,
        title_weight=600,
        sizes=((theme.CAPTION, 12), (theme.BODY, 13), (theme.TITLE, 16), (theme.DISPLAY, 21)),
        radius_control=14,
        radius_panel=22,
        radius_button=14,
        border=1,
        focus_width=2,
        raised=raised,
        pressed=pressed,
        glow=glow,
        backdrop="none" if reduce_transparency else "liquid_glass",
        backdrop_colors=backdrop,
        translucent=not reduce_transparency,
        mica=False,
        acrylic=not reduce_transparency,
        expand=theme.SpringTokens(330.0, 0.74),
        collapse=theme.SpringTokens(460.0, 0.96),
        small=theme.SpringTokens(540.0, 0.82),
        orb="liquid_glass",
        island_fill=island_fill,
        # When translucent, the painted diagonal specular rim is the Island's crisp edge.
        island_border=p.border if reduce_transparency else "",
        island_highlight=0 if not reduce_transparency else 60,
        island_shadow=(
            theme.Shadow(0, 14, 30, shadow_col, 0.50 if dark else 0.20),
            theme.Shadow(0, 2, 8, shadow_col, 0.24 if dark else 0.08),
        ),
        caption=True,
        qss=_qss,
    )
