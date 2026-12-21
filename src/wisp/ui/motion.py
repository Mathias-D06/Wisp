"""Motion: short, purposeful animations that respect the user's choice (D-044, D-064).

Only state changes animate (windows and panels opening/closing, Island expand/collapse, tab
switches, new transcript rows, charts, toggles, hover states); nothing loops while idle except
the orb's slow glow. Motion is off when Windows' "Animation effects" is off
(SystemParametersInfoW SPI_GETCLIENTAREAANIMATION, 0x1042, BOOL), when Settings → Appearance →
"Reduce motion" is on, or when the animation style is "off"; then every helper jumps straight to
the end state.
"""

from __future__ import annotations

import contextlib
import ctypes
from collections.abc import Callable
from ctypes import wintypes

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QObject,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

FAST_MS = 120
NORMAL_MS = 180
SLOW_MS = 250
EASING = QEasingCurve.Type.OutCubic
EASING_SMOOTH = QEasingCurve.Type.OutQuint
EASING_SPRING = QEasingCurve.Type.OutBack
EASING_IN = QEasingCurve.Type.InCubic
SPI_GETCLIENTAREAANIMATION = 0x1042

_DURATION_FACTORS = {"off": 0.0, "subtle": 1.10, "normal": 1.0, "snappy": 0.70, "expressive": 1.15}
_OFFSET_FACTORS = {"off": 0.0, "subtle": 0.5, "normal": 1.0, "snappy": 0.8, "expressive": 1.35}

_reduce_motion = False
_preset = "normal"
_speed_pct = 100
_categories: dict[str, bool] = {
    "windows": True,
    "tabs": True,
    "lists_charts": True,
    "island_springs": True,
}
_forced: bool | None = None  # tests pin motion on or off


def system_animations_enabled() -> bool:
    try:
        value = wintypes.BOOL(True)
        ok = ctypes.windll.user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0,
                                                        ctypes.byref(value), 0)
        return bool(value.value) if ok else True
    except (AttributeError, OSError):
        return True


def configure(
    reduce_motion: bool,
    *,
    preset: str = "normal",
    speed_pct: int = 100,
    windows: bool = True,
    tabs: bool = True,
    lists_charts: bool = True,
    island_springs: bool = True,
) -> None:
    global _reduce_motion, _preset, _speed_pct
    _reduce_motion = bool(reduce_motion)
    _preset = preset if preset in _DURATION_FACTORS else "normal"
    _speed_pct = max(50, min(200, int(speed_pct)))
    _categories["windows"] = bool(windows)
    _categories["tabs"] = bool(tabs)
    _categories["lists_charts"] = bool(lists_charts)
    _categories["island_springs"] = bool(island_springs)


def preset() -> str:
    return _preset


def force(enabled: bool | None) -> None:
    """Tests only: pin motion on/off (None = follow settings and Windows)."""
    global _forced
    _forced = enabled


def enabled(category: str | None = None) -> bool:
    if _forced is not None:
        return _forced
    if _reduce_motion or _preset == "off" or not system_animations_enabled():
        return False
    if category is not None:
        return bool(_categories.get(category, True))
    return True


def scale_duration(ms: int) -> int:
    """Scale a base animation duration by the active preset and speed percentage."""
    factor = _DURATION_FACTORS.get(_preset, 1.0)
    if factor <= 0.0:
        return 0
    return max(40, round(ms * factor * (100.0 / max(50, min(200, _speed_pct)))))


def scale_offset(px: int) -> int:
    """Scale a slide offset distance by the active animation preset."""
    return round(px * _OFFSET_FACTORS.get(_preset, 1.0))


def spring_tokens(tokens):
    """Adjust an Island ``SpringTokens`` pair for the active animation preset and speed."""
    speed = max(50, min(200, _speed_pct)) / 100.0
    k = tokens.stiffness * (speed * speed)
    zeta = tokens.damping_ratio
    if _preset == "subtle":
        k *= 0.9
        zeta = max(zeta, 1.0)
    elif _preset == "snappy":
        k *= 1.45
        zeta = max(zeta, 0.94)
    elif _preset == "expressive":
        k *= 0.95
        zeta = max(0.58, zeta * 0.82)
    return type(tokens)(k, zeta)


def _stop_tagged(target: QObject, attr: str) -> None:
    existing = getattr(target, attr, None)
    if existing is not None:
        with contextlib.suppress(RuntimeError):
            existing.stop()
        setattr(target, attr, None)


def animate(target: QObject, prop: bytes, start, end, duration: int = NORMAL_MS,
            finished: Callable[[], None] | None = None,
            easing: QEasingCurve.Type = EASING,
            category: str | None = None) -> QPropertyAnimation | None:
    """Animate ``target.prop`` from ``start`` to ``end``; with motion off, jump to ``end``."""
    if not enabled(category):
        target.setProperty(prop.decode(), end)
        if finished is not None:
            finished()
        return None
    animation = QPropertyAnimation(target, prop, target)
    animation.setDuration(scale_duration(duration))
    animation.setStartValue(start)
    animation.setEndValue(end)
    animation.setEasingCurve(easing)
    if finished is not None:
        animation.finished.connect(finished)
    animation.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
    return animation


def fade_in(widget: QWidget, duration: int = NORMAL_MS,
            category: str | None = None) -> None:
    """Fade a child widget in; the opacity effect is removed afterwards (no lasting cost)."""
    if not enabled(category):
        return
    _stop_tagged(widget, "_wisp_anim")
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    anim = animate(effect, b"opacity", 0.0, 1.0, duration,
                   finished=lambda: (widget.setGraphicsEffect(None),
                                     setattr(widget, "_wisp_anim", None)),
                   category=category)
    widget._wisp_anim = anim


def slide_fade_in(widget: QWidget, offset_x: int = 0, offset_y: int = 8,
                  duration: int = FAST_MS, category: str | None = None) -> None:
    """Slide a child widget gently into its resting position while fading in."""
    if not enabled(category):
        _stop_tagged(widget, "_wisp_anim")
        widget.setGraphicsEffect(None)
        return
    _stop_tagged(widget, "_wisp_anim")
    dur = scale_duration(duration)
    dx, dy = scale_offset(offset_x), scale_offset(offset_y)
    end_pos = widget.pos()
    start_pos = QPoint(end_pos.x() + dx, end_pos.y() + dy)
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    widget.move(start_pos)

    group = QParallelAnimationGroup(widget)
    fade = QPropertyAnimation(effect, b"opacity", group)
    fade.setDuration(dur)
    fade.setStartValue(0.0)
    fade.setEndValue(1.0)
    fade.setEasingCurve(EASING)

    slide = QPropertyAnimation(widget, b"pos", group)
    slide.setDuration(dur)
    slide.setStartValue(start_pos)
    slide.setEndValue(end_pos)
    slide.setEasingCurve(EASING_SMOOTH)

    group.addAnimation(fade)
    group.addAnimation(slide)

    def done() -> None:
        widget.move(end_pos)
        widget.setGraphicsEffect(None)
        if getattr(widget, "_wisp_anim", None) is group:
            widget._wisp_anim = None

    group.finished.connect(done)
    widget._wisp_anim = group
    group.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)


def window_fade(window: QWidget, show: bool, duration: int = FAST_MS,
                finished: Callable[[], None] | None = None,
                category: str | None = "windows") -> None:
    """Fade a top-level window in (after show) or out (then ``finished`` hides it)."""
    if not enabled(category):
        window.setWindowOpacity(1.0)
        if finished is not None:
            finished()
        return
    start, end = (0.0, 1.0) if show else (window.windowOpacity(), 0.0)
    window.setWindowOpacity(start)

    def done() -> None:
        if finished is not None:
            finished()
        window.setWindowOpacity(1.0)

    animate(window, b"windowOpacity", start, end, duration, finished=done, category=category)


def window_slide_fade(window: QWidget, show: bool, offset_y: int = 12,
                      duration: int = NORMAL_MS,
                      finished: Callable[[], None] | None = None,
                      category: str | None = "windows") -> None:
    """Fade and glide a top-level window smoothly in or out."""
    if not enabled(category):
        _stop_tagged(window, "_wisp_win_anim")
        window.setWindowOpacity(1.0)
        if finished is not None:
            finished()
        return
    _stop_tagged(window, "_wisp_win_anim")
    dur = scale_duration(duration)
    dy = scale_offset(offset_y)
    rest = window.pos()
    if show:
        start_pos, end_pos = QPoint(rest.x(), rest.y() + dy), rest
        start_op, end_op = 0.0, 1.0
        easing = EASING_SMOOTH
    else:
        start_pos, end_pos = rest, QPoint(rest.x(), rest.y() + dy)
        start_op, end_op = window.windowOpacity(), 0.0
        easing = EASING_IN

    window.move(start_pos)
    window.setWindowOpacity(start_op)
    group = QParallelAnimationGroup(window)

    fade = QPropertyAnimation(window, b"windowOpacity", group)
    fade.setDuration(dur)
    fade.setStartValue(start_op)
    fade.setEndValue(end_op)
    fade.setEasingCurve(easing)

    slide = QPropertyAnimation(window, b"pos", group)
    slide.setDuration(dur)
    slide.setStartValue(start_pos)
    slide.setEndValue(end_pos)
    slide.setEasingCurve(easing)

    group.addAnimation(fade)
    group.addAnimation(slide)

    def done() -> None:
        if getattr(window, "_wisp_win_anim", None) is group:
            window._wisp_win_anim = None
        if finished is not None:
            finished()
        window.move(rest)
        window.setWindowOpacity(1.0)

    group.finished.connect(done)
    window._wisp_win_anim = group
    group.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)


def smooth_scroll(scroll_area, target_value: int, duration: int = FAST_MS,
                  category: str | None = "lists_charts") -> None:
    """Smoothly animate a scroll area's vertical scrollbar to ``target_value``."""
    bar = scroll_area.verticalScrollBar()
    if not enabled(category):
        _stop_tagged(bar, "_wisp_scroll_anim")
        bar.setValue(target_value)
        return
    if bar.value() == target_value:
        return
    _stop_tagged(bar, "_wisp_scroll_anim")
    anim = animate(bar, b"value", bar.value(), target_value, duration,
                   finished=lambda: setattr(bar, "_wisp_scroll_anim", None),
                   easing=EASING, category=category)
    bar._wisp_scroll_anim = anim
