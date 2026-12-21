"""Windows 11 window chrome through documented DWM attributes (DwmSetWindowAttribute,
learn.microsoft.com dwmapi DWMWINDOWATTRIBUTE / DWM_SYSTEMBACKDROP_TYPE; D-042):

* ``DWMWA_USE_IMMERSIVE_DARK_MODE`` (20, BOOL, Windows 11 build 22000+): dark title bar.
* ``DWMWA_WINDOW_CORNER_PREFERENCE`` (33, build 22000+): ``DWMWCP_ROUND`` (2) corners.
* ``DWMWA_SYSTEMBACKDROP_TYPE`` (38, build 22621+): ``DWMSBT_MAINWINDOW`` (2) = Mica.

On older builds nothing is set and the window keeps its solid theme colours (Windows 10
fallback). Every call is best-effort: a failure never stops a window from showing.
"""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

log = logging.getLogger(__name__)

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWCP_ROUND = 2
DWMSBT_NONE = 1
DWMSBT_MAINWINDOW = 2
DWMSBT_TRANSIENTWINDOW = 3
BUILD_ROUNDED = 22000
BUILD_BACKDROP = 22621


def windows_build() -> int:
    try:
        return sys.getwindowsversion().build
    except AttributeError:  # not Windows
        return 0


def _set(hwnd: int, attribute: int, value: int) -> bool:
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
        data = ctypes.c_int(value)
        result = dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), ctypes.c_uint(attribute),
                                              ctypes.byref(data), ctypes.sizeof(data))
    except OSError as exc:
        log.debug("DwmSetWindowAttribute(%d) unavailable: %s", attribute, exc)
        return False
    if result != 0:
        log.debug("DwmSetWindowAttribute(%d) failed: 0x%08x", attribute, result & 0xFFFFFFFF)
    return result == 0


def style_window(hwnd: int, dark: bool, backdrop: bool = True,
                 acrylic: bool = False) -> dict[str, bool]:
    """Apply dark title bar, rounded corners and Mica/Acrylic where the build supports them."""
    build = windows_build()
    applied = {"dark_title": False, "rounded": False, "mica": False}
    if build >= BUILD_ROUNDED:
        applied["dark_title"] = _set(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, int(dark))
        applied["rounded"] = _set(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)
    if build >= BUILD_BACKDROP:
        kind = (DWMSBT_TRANSIENTWINDOW if (backdrop and acrylic)
                else (DWMSBT_MAINWINDOW if backdrop else DWMSBT_NONE))
        applied["mica"] = _set(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, kind)
    return applied


DWMWA_CAPTION_COLOR = 35  # COLORREF, build 22000+
DWMWA_TEXT_COLOR = 36
DWMWA_COLOR_DEFAULT = 0xFFFFFFFF  # "reset the window back to using the system's default"


def colorref(color: str) -> int:
    """COLORREF (0x00BBGGRR) from ``#rrggbb``."""
    value = color.lstrip("#")
    r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    return r | (g << 8) | (b << 16)


def set_caption(hwnd: int, caption: str | None, text: str | None) -> bool:
    """Colour the title bar and its text (D-063); None restores Windows' own colours.
    Windows 10 has no such attribute and keeps its title bar."""
    if windows_build() < BUILD_ROUNDED:
        return False
    ok = _set(hwnd, DWMWA_CAPTION_COLOR, colorref(caption) if caption else DWMWA_COLOR_DEFAULT)
    return _set(hwnd, DWMWA_TEXT_COLOR, colorref(text) if text else DWMWA_COLOR_DEFAULT) and ok


class MARGINS(ctypes.Structure):
    _fields_ = [("cxLeftWidth", ctypes.c_int), ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int), ("cyBottomHeight", ctypes.c_int)]


def extend_frame(hwnd: int) -> bool:
    """DwmExtendFrameIntoClientArea with -1 margins ("sheet of glass"), so the backdrop shows
    through the transparent parts of the client area."""
    try:
        margins = MARGINS(-1, -1, -1, -1)
        result = ctypes.WinDLL("dwmapi").DwmExtendFrameIntoClientArea(wintypes.HWND(hwnd),
                                                                     ctypes.byref(margins))
    except OSError:
        return False
    return result == 0


def mica_supported() -> bool:
    return windows_build() >= BUILD_BACKDROP
