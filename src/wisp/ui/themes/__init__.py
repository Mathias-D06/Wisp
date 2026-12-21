"""The style registry (D-063): one module per style, each with ``build(dark, accent,
reduce_transparency) -> Tokens``. Settings stores the key; ``theme.tokens`` builds the set."""

from __future__ import annotations

import importlib

from wisp.ui.theme import Tokens

LABELS = {
    "classic": "Classic",
    "glass": "Glassmorphism",
    "liquid_glass": "Liquid Glass",
    "neumorphism": "Neumorphism",
    "bauhaus": "Bauhaus",
    "material": "Material 3 Expressive",
    "aurora": "Aurora",
}
"""Style key → name in Settings, in menu order. A key the registry lacks falls back to Classic."""
DARK_ONLY: set[str] = {"aurora"}  # styles with no light mode
FIXED_ACCENT: set[str] = {"bauhaus"}  # styles that ignore the accent colour


def build(style: str, dark: bool, accent: str, reduce_transparency: bool) -> Tokens:
    if style not in LABELS:
        style = "classic"
    module = importlib.import_module(f"wisp.ui.themes.{style}")
    return module.build(dark or style in DARK_ONLY, accent, reduce_transparency)
