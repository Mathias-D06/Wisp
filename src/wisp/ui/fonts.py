"""Bundled fonts (D-063): OFL families from Google Fonts in ``wisp/assets/fonts``, each with its
licence beside it. Registered for this process only (QFontDatabase.addApplicationFont), never
installed on the PC. Classic uses Windows' own Segoe UI Variable and needs none of them."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtGui import QFontDatabase

log = logging.getLogger(__name__)
FOLDER = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_loaded: dict[str, list[str]] = {}


def load() -> dict[str, list[str]]:
    """Register every bundled font once; returns file name → family names."""
    if _loaded:
        return _loaded
    for path in sorted(FOLDER.glob("*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            log.warning("Could not load the font %s", path.name)
            continue
        _loaded[path.name] = QFontDatabase.applicationFontFamilies(font_id)
    log.info("Fonts loaded: %s", ", ".join(sorted({f[0] for f in _loaded.values() if f})))
    return _loaded
