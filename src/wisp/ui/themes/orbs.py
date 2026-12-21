"""Each style's orb (D-063): the voice indicator in the console, Settings and the island.

Every painter gets the same :class:`OrbFrame` (state, time, smoothed 0–1 sound level) and must
make each voice state (idle, listening, thinking, speaking, offline, error) distinct by shape or
motion as well as colour, so the state reads without colour vision. Listening and speaking follow
the level; with motion off (``moving`` False) a painter draws a still frame of its state.
Classic's shaded sphere stays in ``orb.paint_orb``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtGui import QColor, QPainter


@dataclass(frozen=True)
class OrbFrame:
    size: float  # the square the mark is centred in
    color: QColor  # the state colour (orb.state_color)
    glow: float  # 0–1, from orb.orb_look
    scale: float  # core scale, from orb.orb_look
    state: str
    now: float  # seconds (monotonic)
    level: float  # smoothed 0–1 sound level (0 when still)
    moving: bool  # motion on


PAINTERS: dict[str, Callable[[QPainter, OrbFrame], None]] = {}
"""Orb kind (``Tokens.orb``) → painter. Styles add theirs."""
