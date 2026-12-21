"""Bringing the auto-hidden island back (D-049): a small hot zone at the top-centre edge of its
display, and a short dwell so a pointer passing over browser tabs doesn't trigger it.

Coordinates are Qt's device-independent pixels (QScreen.geometry, QCursor.pos; Qt reads the
cursor with GetCursorPos and maps it per display), so the zone is the same size on screen at any
scaling and follows each display's own scale factor.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect

from wisp.ui.theme import ISLAND, IslandTokens


def hot_zone(screen: QRect, tokens: IslandTokens = ISLAND, centre_x: int | None = None,
             shape_width: int | None = None, position: str = "top-centre") -> QRect:
    """The idle pill's width plus ``reveal_margin`` on each side, at the edge where the island
    sits (top edge for top positions, bottom edge for ``bottom-centre``). Discreet mode passes
    its line's or dot's width and where it sits (``centre_x``, D-053)."""
    width = (shape_width or tokens.idle[0]) + 2 * tokens.reveal_margin
    if centre_x is None:
        if position == "top-left":
            middle = screen.x() + width // 2
        elif position == "top-right":
            middle = screen.x() + screen.width() - width // 2
        else:
            middle = screen.x() + screen.width() // 2
    else:
        middle = centre_x
    left = max(screen.x(), min(middle - width // 2, screen.x() + screen.width() - width))
    y = (screen.y() + screen.height() - tokens.reveal_height
         if position == "bottom-centre" else screen.y())
    return QRect(left, y, width, tokens.reveal_height)


def in_zone(point: QPoint, zone: QRect) -> bool:
    return zone.contains(point)


class Dwell:
    """True once the pointer has stayed inside for ``ms`` without leaving."""

    def __init__(self, ms: int = ISLAND.reveal_dwell_ms):
        self.ms = ms
        self._since: float | None = None

    def update(self, inside: bool, now: float) -> bool:
        if not inside:
            self._since = None
            return False
        if self._since is None:
            self._since = now
        return (now - self._since) * 1000 >= self.ms

    def reset(self) -> None:
        self._since = None
