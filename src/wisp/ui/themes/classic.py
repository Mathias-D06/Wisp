"""Classic: Wisp's look before the redesign (D-042…D-045), as a token set. The app follows the
mode; the island is black in either. Mica sits behind framed windows unless transparency is
reduced."""

from __future__ import annotations

from wisp.ui import theme


def build(dark: bool, accent: str, reduce_transparency: bool) -> theme.Tokens:
    return theme.Tokens(
        style="classic",
        palette=theme.palette("dark" if dark else "light", accent),
        island=theme.palette("dark", accent),
        mica=not reduce_transparency,
    )
