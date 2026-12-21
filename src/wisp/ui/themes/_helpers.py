"""Shared colour helpers for style modules (D-063): blending, tonal derivation and guaranteed
contrast against every surface (including translucent panels over a painted backdrop)."""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtGui import QColor

from wisp.ui import theme


def mix(color_a: str, color_b: str, weight_b: float) -> str:
    """Linear RGB blend from ``color_a`` (0.0) towards ``color_b`` (1.0)."""
    a, b = theme.qcolor(color_a), theme.qcolor(color_b)
    w = max(0.0, min(1.0, weight_b))
    return QColor(
        round(a.red() * (1 - w) + b.red() * w),
        round(a.green() * (1 - w) + b.green() * w),
        round(a.blue() * (1 - w) + b.blue() * w),
    ).name()


def tinted(base: str, accent: str, amount: float) -> str:
    """Nudge a neutral ``base`` subtly towards ``accent``'s hue (for tonal surfaces)."""
    return mix(base, accent, amount)


def worst_surfaces(surfaces: Iterable[str], bg: str, backdrop_colors: tuple[str, ...] = (),
                   translucent: bool = False) -> list[str]:
    """Every opaque colour text or a focus ring can sit on (matches ``test_themes._surfaces``)."""
    behind = ([theme.solid(bg, c) for c in (*backdrop_colors, "#000000")]
              if translucent else [theme.solid(bg, "#000000")])
    return [theme.solid(surface, under) for surface in surfaces for under in behind]


def ensure_contrast(fg: str, backgrounds: Iterable[str], minimum: float = 3.0,
                    prefer_light: bool | None = None) -> str:
    """Return ``fg`` or a lightened/darkened shade of it that reaches ``minimum`` contrast on
    every colour in ``backgrounds``."""
    bgs = list(backgrounds)
    if not bgs:
        return theme.qcolor(fg).name()

    def worst(candidate: str) -> float:
        return min(theme.contrast(candidate, bg) for bg in bgs)

    start = theme.qcolor(fg).name()
    if worst(start) >= minimum:
        return start
    avg_lum = sum(theme.luminance(bg) for bg in bgs) / len(bgs)
    go_light = (avg_lum < 0.35) if prefer_light is None else prefer_light
    target = "#ffffff" if go_light else "#080a0f"
    for step in range(1, 41):
        candidate = mix(start, target, step / 40)
        if worst(candidate) >= minimum:
            return candidate
    other = "#080a0f" if go_light else "#ffffff"
    for step in range(1, 41):
        candidate = mix(start, other, step / 40)
        if worst(candidate) >= minimum:
            return candidate
    return target


def accent_fill_for(accent: str, backgrounds: Iterable[str],
                    prefer_light_text: bool | None = None) -> tuple[str, str]:
    """(fill, text) for primary buttons at ≥ 4.5:1, matching ``theme.accent_pair``."""
    fill, text = theme.accent_pair(accent)
    if prefer_light_text is True and text != "#ffffff":
        fill = ensure_contrast("#ffffff", [fill], 4.5, prefer_light=False)
        return accent, "#101216"
    return fill, text
