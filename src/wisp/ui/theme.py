"""Design tokens and the one stylesheet every Wisp window uses (Appearance slot; D-043, D-063).

Tokens: colours (a near-black, slightly cool base; two elevated surfaces; three text levels;
one accent used sparingly), type (Segoe UI Variable → Segoe UI, scale 12/13/15/20 px, weights
400/600), spacing (4/8 px grid), radii (8 px controls, 12 px panels), shadows and motion
(``motion.py``). Text colours meet WCAG AA (4.5:1) on every surface, which a test checks.

Styles (D-063): a :class:`Tokens` set per style and mode, built by ``wisp.ui.themes``. Classic is
the look above; the others change colours, fonts, radii, borders, shadows, backdrops, the orb
and the island's springs, never the layout grid. ``current_tokens()`` is the active set.
"""

from __future__ import annotations

import functools
import re
import winreg
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QAbstractScrollArea, QWidget

THEMES = ["dark", "light", "system"]
ACCENTS = {
    "Violet": "#7c5cff",
    "Teal": "#14b8a6",
    "Amber": "#f59e0b",
    "Rose": "#f43f5e",
    "Sky": "#38bdf8",
    "Lime": "#84cc16",
}

# ----- type ---------------------------------------------------------------------------------------
FONT_SMALL = ["Segoe UI Variable Small", "Segoe UI"]
FONT_TEXT = ["Segoe UI Variable Text", "Segoe UI"]
FONT_DISPLAY = ["Segoe UI Variable Display", "Segoe UI"]
FONT_MONO = ["Cascadia Mono", "Consolas", "Courier New"]  # code in answers (D-052)
CAPTION, BODY, TITLE, DISPLAY = 12, 13, 15, 20  # px
REGULAR, SEMIBOLD = 400, 600  # Semibold only for titles (TITLE and up)
LINE_HEIGHT = 1.45  # transcript and long text


def families(size: int, t: Tokens | None = None) -> list[str]:
    """The Segoe UI Variable optical cut Windows' type ramp uses at this size: Small for captions,
    Text for body, Display from 20 px. Segoe UI where Segoe UI Variable is missing (Windows 10).
    A style with its own fonts (bundled, ``ui/fonts.py``) uses them instead."""
    t = t or current_tokens()
    if t.text_fonts:
        return list(t.display_fonts if size >= TITLE and t.display_fonts else t.text_fonts)
    if size <= CAPTION:
        return FONT_SMALL
    return FONT_DISPLAY if size >= DISPLAY else FONT_TEXT


def font_css(size: int, t: Tokens | None = None) -> str:
    """CSS for a font at one of the shared sizes (CAPTION…DISPLAY), in this style's family and
    its size for that step."""
    t = t or current_tokens()
    family = ", ".join(f"'{f}'" for f in families(size, t))
    return f"font-family: {family}; font-size: {t.px(size)}px;"

# ----- spacing and shape ------------------------------------------------------------------------
SPACE = {"xs": 4, "s": 8, "m": 12, "l": 16, "xl": 24}
RADIUS_CONTROL = 8
RADIUS_PANEL = 12
ICON_SM, ICON_MD = 16, 20

# ----- elevation ---------------------------------------------------------------------------------
SHADOW_BLUR, SHADOW_Y = 24, 4  # fits the 10 px margin around frameless popups


# ----- the island (D-045) ------------------------------------------------------------------------
@dataclass(frozen=True)
class SpringTokens:
    stiffness: float  # k, with unit mass: angular frequency ω = √k
    damping_ratio: float  # ζ: < 1 may overshoot, 1 = critically damped (never overshoots)


@dataclass(frozen=True)
class IslandTokens:
    """Every size, spring and timing of the island, in logical px and milliseconds."""

    top: int = 6  # gap between the screen's top edge and the pill
    idle: tuple[int, int] = (180, 32)
    activity_height: int = 36
    activity_widths: tuple[tuple[str, int], ...] = (
        ("listening", 300), ("thinking", 280), ("speaking", 380), ("dictation", 300),
        ("status", 320), ("music", 300), ("countdown", 280))
    split_diameter: int = 36  # the detached circle of the split state
    split_gap: int = 8
    banner: tuple[int, int] = (400, 76)
    expanded: tuple[int, int] = (720, 580)
    expanded_radius: int = 26  # compact shapes are capsules: radius = height / 2
    hover_scale: float = 1.04
    shadow_margin: int = 40  # canvas room around the largest shape for the soft shadow
    shadow_blur: int = 28
    shadow_alpha: int = 110
    highlight_alpha: int = 28  # the 1 px inner highlight on the black fill
    content_scale: float = 0.96  # outgoing content shrinks to this, incoming grows from it
    expand: SpringTokens = SpringTokens(450.0, 0.82)  # ~1 % overshoot, settles in ~0.45 s
    collapse: SpringTokens = SpringTokens(600.0, 1.0)  # critically damped, clamped
    small: SpringTokens = SpringTokens(700.0, 0.9)  # width/height changes under small_px
    small_px: int = 60
    content_out_ms: int = 120
    content_in_ms: int = 180
    content_delay_ms: int = 40  # incoming content starts slightly after the shape moves
    row_stagger_ms: int = 20  # expanded panel rows
    crossfade_ms: int = 100  # replaces springs when motion is off
    hover_hold_ms: int = 300  # hover this long (or click) to expand
    collapse_delay_ms: int = 500  # after the pointer leaves the expanded panel
    banner_hold_ms: int = 3000
    banner_hover_extra_ms: int = 1500  # banner stays this long after the pointer leaves it
    banner_max_age_ms: int = 30000  # a queued banner older than this is dropped
    banner_queue: int = 5
    autohide_ms: int = 6000  # idle this long → slides away (Settings: 3–15 s; D-049)
    away_lift: int = 10  # px above the screen edge the hidden shape rests at
    reveal_margin: int = 40  # the reveal hot zone: the idle pill's width plus this each side…
    reveal_height: int = 3  # …and this many px from the screen's top edge
    reveal_dwell_ms: int = 150  # the pointer must rest in the zone this long
    reveal_poll_ms: int = 33  # cursor polling while hidden (~30 Hz)
    # Discreet mode (D-053): a thin line or a small dot, grey, in the top centre or a corner
    discreet_line: tuple[int, int] = (44, 4)
    discreet_dot: tuple[int, int] = (10, 10)
    discreet_corner_margin: int = 28
    discreet_hit_margin: int = 6  # the tiny shape takes the pointer this far around it
    discreet_pulse_ms: int = 1400  # a notification in Discreet mode: a short brightening
    countdown_window_s: int = 600  # show a countdown for reminders due within 10 minutes
    idle_frame_ms: int = 125  # the orb's slow glow (8 fps); everything else is 16 ms
    meter_frame_ms: int = 50  # music equaliser (20 fps)
    fullscreen_poll_ms: int = 1000

    def activity_width(self, kind: str) -> int:
        return dict(self.activity_widths).get(kind, 300)


ISLAND = IslandTokens()


@dataclass(frozen=True)
class Palette:
    dark: bool
    bg: str  # window base
    surface: str  # panels, cards
    surface2: str  # controls, raised
    hover: str
    pressed: str
    text: str  # primary
    secondary: str
    muted: str
    border: str  # solid hairline (painted)
    hairline: str  # low-opacity hairline (stylesheets)
    accent: str
    accent_fill: str  # accent shade that carries text at AA contrast
    accent_text: str
    accent_soft: str  # selection / active backgrounds
    danger: str
    success: str
    warning: str
    scrim: str
    shadow_alpha: int
    focus: str = ""  # focus ring; "" = the accent
    outline: str = ""  # control outlines at ≥ 3:1 (WCAG 1.4.11); "" = the hairline
    on_danger: str = "#ffffff"  # text on a filled danger button


@dataclass(frozen=True)
class Shadow:
    """One shadow of a painted surface: offset, blur (0 = a hard edge) and colour at alpha."""

    dx: float
    dy: float
    blur: float
    color: str
    alpha: float = 1.0


@dataclass(frozen=True)
class Tokens:
    """Everything a style decides (D-063). Layout (SPACE, the type steps used to size widgets,
    the island's geometry) is shared by every style; ``px`` maps a shared type step to this
    style's size."""

    style: str
    palette: Palette  # the app's windows
    island: Palette  # the island and its panel
    text_fonts: tuple[str, ...] = ()  # () = Segoe UI Variable's optical cuts
    display_fonts: tuple[str, ...] = ()  # TITLE and up; () = text_fonts
    body_weight: int = 400
    title_weight: int = 600
    heading_caps: bool = False  # QSS has no text-transform: applied as a font capitalization
    sizes: tuple[tuple[int, int], ...] = ()  # (shared step, this style's px)
    radius_control: int = 8
    radius_panel: int = 12
    radius_button: int = 0  # 0 = radius_control
    border: int = 1
    focus_width: int = 1
    raised: tuple[Shadow, ...] = ()  # painted under cards, group boxes and buttons
    pressed: tuple[Shadow, ...] = ()  # the same, while a button is down
    glow: tuple[Shadow, ...] = ()  # painted under primary buttons
    backdrop: str = "none"  # none | glass | aurora | bauhaus (painted behind each window)
    backdrop_colors: tuple[str, ...] = ()
    translucent: bool = False  # surfaces are see-through over the backdrop
    mica: bool = False  # Windows 11 Mica behind framed windows (Classic)
    acrylic: bool = False  # Windows 11 Acrylic behind framed windows (Liquid Glass)
    expand: SpringTokens = ISLAND.expand
    collapse: SpringTokens = ISLAND.collapse
    small: SpringTokens = ISLAND.small
    orb: str = "sphere"  # the orb painter (ui/themes/orbs.py)
    island_fill: str = "#000000"
    island_border: str = ""  # "" = only the soft top highlight
    island_highlight: int = 28  # alpha of the 1 px top highlight
    island_shadow: tuple[Shadow, ...] = ()  # () = the classic soft drop shadow
    caption: bool = False  # colour the title bar to match (DWMWA_CAPTION_COLOR)
    qss: Callable[[Palette, Tokens], str] | None = None  # extra rules QSS can do

    def px(self, size: int) -> int:
        return dict(self.sizes).get(size, size)

    @property
    def button_radius(self) -> int:
        return self.radius_button or self.radius_control


def qcolor(color: str) -> QColor:
    """A QColor from a token: ``#rrggbb``, a name, or ``rgba(r, g, b, a)`` as QSS writes it."""
    match = re.fullmatch(r"rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)", color.strip())
    if match:
        r, g, b, a = match.groups()
        result = QColor(int(r), int(g), int(b))
        result.setAlphaF(float(a))
        return result
    return QColor(color)


def solid(color: str, behind: str) -> str:
    """The colour the eye sees: a translucent token flattened over ``behind``."""
    c = qcolor(color)
    return composite(c.name(), c.alphaF(), behind) if c.alphaF() < 1 else c.name()


def system_prefers_dark() -> bool:
    """Read the per-user app theme. A missing value means light (Windows default)."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return value == 0
    except OSError:
        return False


# ----- contrast (WCAG 2.x relative luminance) ---------------------------------------------------
def luminance(color: str) -> float:
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    c = QColor(color)
    return 0.2126 * channel(c.redF()) + 0.7152 * channel(c.greenF()) + 0.0722 * channel(c.blueF())


def contrast(foreground: str, background: str) -> float:
    a, b = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (a + 0.05) / (b + 0.05)


# Discreet mode colours (D-053): neutral and quiet. The card's text stays fully opaque and only
# its background follows the opacity setting, so at the default (92 %) the text keeps WCAG AA
# contrast (4.5:1) even over a white window behind it (tested).
DISCREET_GREY = "#9aa0a6"
DISCREET_CARD = "#1e1f22"
DISCREET_CARD_TEXT = "#c8cbd0"
DISCREET_CARD_MUTED = "#a9adb4"
BADGE_RING = "rgba(0, 0, 0, 0.78)"  # ring round the tray icon's Watch-mode dot (D-052)
CIRCLE_SCRIM = "rgba(0, 0, 0, 0.27)"  # Circle to Ask dims the frozen screen this much
PRIVACY_MASK = "#202020"  # fills blocked windows in a screenshot before it is sent (D-052)


def composite(color: str, alpha: float, behind: str) -> str:
    """``color`` at ``alpha`` over ``behind`` (what the eye sees through a translucent card)."""
    top, back = QColor(color), QColor(behind)
    mix = QColor(round(top.red() * alpha + back.red() * (1 - alpha)),
                 round(top.green() * alpha + back.green() * (1 - alpha)),
                 round(top.blue() * alpha + back.blue() * (1 - alpha)))
    return mix.name()


def rgba(color: str, alpha: float) -> str:
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha:.2f})"


def accent_pair(accent: str) -> tuple[str, str]:
    """(fill, text) for filled accent buttons at ≥ 4.5:1: light accents get dark text, others
    get white text on a fill darkened just enough."""
    dark_text, white = "#101216", "#ffffff"
    if luminance(accent) > 0.3:
        return accent, dark_text
    fill = QColor(accent)
    while contrast(white, fill.name()) < 4.5 and fill.lightness() > 20:
        fill = fill.darker(106)
    return fill.name(), white


def palette(theme: str, accent: str) -> Palette:
    dark = system_prefers_dark() if theme == "system" else theme != "light"
    if not QColor(accent).isValid():
        accent = ACCENTS["Violet"]
    fill, fill_text = accent_pair(accent)
    if dark:
        return Palette(
            dark=True, bg="#0e0f13", surface="#16181d", surface2="#1f2128", hover="#262932",
            pressed="#2c303a", text="#eceef2", secondary="#b6bac4", muted="#9196a3",
            border="#2a2d36", hairline=rgba("#ffffff", 0.08), accent=accent, accent_fill=fill,
            accent_text=fill_text, accent_soft=rgba(accent, 0.18), danger="#f87171",
            success="#4ade80", warning="#fbbf24", scrim=rgba("#000000", 0.45), shadow_alpha=110,
        )
    return Palette(
        dark=False, bg="#f4f5f8", surface="#ffffff", surface2="#eef0f4", hover="#e6e9ef",
        pressed="#dde1e8", text="#14161b", secondary="#3d424d", muted="#596070",
        border="#d9dce3", hairline=rgba("#000000", 0.09), accent=accent, accent_fill=fill,
        accent_text=fill_text, accent_soft=rgba(accent, 0.14), danger="#c42121",
        success="#136c33", warning="#8f4f05", scrim=rgba("#000000", 0.30), shadow_alpha=45,
    )


def ui_font(size: int = BODY, weight: int = REGULAR) -> QFont:
    """A pixel-sized font for widgets and painters that set their own font, in the current
    style's family, its size for this step and its body/title weight."""
    t = current_tokens()
    font = QFont()
    font.setFamilies(families(size, t))
    font.setPixelSize(t.px(size))
    font.setWeight(QFont.Weight(t.title_weight if weight >= SEMIBOLD else t.body_weight))
    if t.heading_caps and (weight >= SEMIBOLD or size >= TITLE):
        font.setCapitalization(QFont.Capitalization.AllUppercase)
    return font


def app_font(size: int = BODY, t: Tokens | None = None) -> QFont:
    """The application's default font, sized in points. A pixel-sized font reports a point size
    of -1, and Qt widgets that copy the default font's point size (QCalendarWidget, behind
    QDateTimeEdit's calendar popup) would pass that on: "QFont::setPointSize: Point size <= 0".
    The point size comes from the screen's logical DPI (QScreen: "used to convert font point
    sizes to pixel sizes"), so the text is exactly ``size`` px, as with ui_font."""
    from PySide6.QtGui import QGuiApplication

    screen = QGuiApplication.primaryScreen() if QGuiApplication.instance() else None
    dpi = screen.logicalDotsPerInchY() if screen is not None else 96.0
    t = t or current_tokens()
    font = QFont()
    font.setFamilies(families(size, t))
    font.setPointSizeF(t.px(size) * 72.0 / (dpi or 96.0))
    return font


# ----- stylesheet ---------------------------------------------------------------------------------
def _icon_url(name: str, color: str, folder: Path) -> str:
    from wisp.ui.iconset import write_tinted

    return write_tinted(name, color, folder).as_posix()


def icon_cache_dir() -> Path:
    from wisp import paths

    return paths.data_dir() / "cache" / "icons"


def stylesheet(p: Palette, t: Tokens | None = None) -> str:
    """The app-wide stylesheet for palette ``p`` in style ``t`` (default: the current style).
    Built once per (palette, style) and cached: a style switch sets it once (D-063)."""
    return _stylesheet(p, t or current_tokens(), icon_cache_dir())


@functools.lru_cache(maxsize=32)
def _stylesheet(p: Palette, t: Tokens, cache: Path) -> str:
    check = _icon_url("check", p.accent_text, cache)
    down = _icon_url("chevron-down", p.secondary, cache)
    up = _icon_url("chevron-up", p.secondary, cache)
    rc, rp, rb = t.radius_control, t.radius_panel, t.button_radius
    b = t.border
    line = p.outline or p.hairline  # control outlines
    focus = p.focus or p.accent
    fw = max(t.focus_width, b)
    grow = fw - b  # the focus ring is wider than the border: padding gives the extra back
    popup = solid(p.surface2, p.bg)  # menus, tooltips and combo lists are separate windows
    window_bg = "transparent" if t.backdrop != "none" else p.bg
    mica_bg = "transparent" if t.mica or t.acrylic or t.backdrop != "none" else p.bg
    heading_weight = t.title_weight
    sheet = f"""
    QWidget {{ color: {p.text}; {font_css(BODY, t)} }}
    QDialog, QMainWindow, QWidget#Window {{ background: {window_bg}; }}
    QDialog[mica="true"], QWidget#Window[mica="true"] {{ background: {mica_bg}; }}
    QToolTip {{ background: {popup}; color: {p.text}; border: {b}px solid {line};
        border-radius: {min(rc, 6)}px; padding: 4px 8px; }}

    QTabWidget::pane {{ border: {b}px solid {p.hairline}; border-radius: {rp}px;
        background: {p.surface}; top: -1px; }}
    QTabBar {{ background: transparent; qproperty-drawBase: 0; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget#SettingsPage {{ background: transparent; }}
    QScrollArea > QWidget > QWidget#ScrollList {{ background: transparent; }}
    QTabBar::tab {{ background: transparent; color: {p.secondary}; padding: 6px 12px;
        margin: 0 2px 6px 0; border: none; border-radius: {rb}px; }}
    QTabBar::tab:hover {{ color: {p.text}; background: {p.hover}; }}
    QTabBar::tab:selected {{ color: {p.text}; background: {p.surface2}; }}

    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox, QTimeEdit, QDateTimeEdit {{
        background: {p.surface2}; border: {b}px solid {line}; border-radius: {rc}px;
        padding: 6px 10px; selection-background-color: {p.accent_fill};
        selection-color: {p.accent_text};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus,
    QTimeEdit:focus, QDateTimeEdit:focus {{ border: {fw}px solid {focus};
        padding: {6 - grow}px {10 - grow}px; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {p.muted}; }}
    QLineEdit[invalid="true"] {{ border: {fw}px solid {p.danger}; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow {{ image: url({down}); width: 14px; height: 14px; }}
    QComboBox QAbstractItemView {{ background: {popup}; border: {b}px solid {line};
        border-radius: {rc}px; padding: 4px; outline: none;
        selection-background-color: {p.accent_soft}; selection-color: {p.text}; }}
    QSpinBox::up-button, QSpinBox::down-button, QTimeEdit::up-button, QTimeEdit::down-button,
    QDateTimeEdit::up-button, QDateTimeEdit::down-button {{ border: none; width: 20px; }}
    QSpinBox::up-arrow, QTimeEdit::up-arrow, QDateTimeEdit::up-arrow {{ image: url({up});
        width: 12px; height: 12px; }}
    QSpinBox::down-arrow, QTimeEdit::down-arrow, QDateTimeEdit::down-arrow {{
        image: url({down}); width: 12px; height: 12px; }}

    QListWidget, QTableWidget, QTreeView, QListView {{ background: {p.surface};
        border: {b}px solid {p.hairline}; border-radius: {rc}px; outline: none;
        selection-background-color: {p.accent_soft}; selection-color: {p.text}; }}
    QListWidget::item, QTableWidget::item {{ padding: 4px; }}
    QHeaderView::section {{ background: {p.surface}; color: {p.secondary}; border: none;
        border-bottom: {b}px solid {p.hairline}; padding: 6px; {font_css(CAPTION, t)} }}
    QTableCornerButton::section {{ background: {p.surface}; border: none; }}

    QPushButton {{ background: {p.surface2}; border: {b}px solid {line};
        border-radius: {rb}px; padding: 6px 14px; }}
    QPushButton:hover {{ background: {p.hover}; }}
    QPushButton:pressed {{ background: {p.pressed}; }}
    QPushButton:focus {{ border: {fw}px solid {focus}; padding: {6 - grow}px {14 - grow}px; }}
    QPushButton:disabled {{ color: {p.muted}; }}
    QPushButton[primary="true"] {{ background: {p.accent_fill}; color: {p.accent_text};
        border: none; }}
    QPushButton[primary="true"]:hover {{ background: {qcolor(p.accent_fill).lighter(110).name()}; }}
    QPushButton[primary="true"]:pressed {{ background: {qcolor(p.accent_fill).darker(110).name()}; }}
    QPushButton[primary="true"]:focus {{ border: {max(fw, 2)}px solid {p.text};
        padding: {6 - max(fw, 2)}px {14 - max(fw, 2)}px; }}
    QPushButton[danger="true"][primary="true"] {{ background: {p.danger}; color: {p.on_danger}; }}
    QPushButton[danger="true"] {{ color: {p.danger}; }}
    QToolButton#IconButton {{ background: transparent; border: {fw}px solid transparent;
        border-radius: {rb}px; padding: {6 - fw}px; }}
    QToolButton#IconButton:hover {{ background: {p.hover}; }}
    QToolButton#IconButton:pressed {{ background: {p.pressed}; }}
    QToolButton#IconButton:checked {{ background: {p.accent_soft}; }}
    QToolButton#IconButton:focus {{ border: {fw}px solid {focus}; }}

    QLabel[muted="true"] {{ color: {p.muted}; }}
    QLabel[secondary="true"] {{ color: {p.secondary}; }}
    QLabel[error="true"] {{ color: {p.danger}; }}
    QLabel[ok="true"] {{ color: {p.success}; }}
    QLabel[caption="true"] {{ {font_css(CAPTION, t)} }}
    QLabel[heading="true"] {{ {font_css(TITLE, t)} font-weight: {heading_weight}; }}

    QGroupBox {{ background: {p.surface}; border: {b}px solid {p.hairline};
        border-radius: {rp}px; margin-top: 22px; padding: 12px; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 2px; top: 0; color: {p.secondary};
        {font_css(CAPTION, t)} }}

    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator, QAbstractItemView::indicator {{ width: 16px; height: 16px;
        border: {b}px solid {p.muted}; border-radius: {min(rc, 4)}px; background: transparent; }}
    QCheckBox::indicator:hover {{ border-color: {p.secondary}; }}
    QCheckBox::indicator:focus {{ border: {fw}px solid {focus}; }}
    QCheckBox::indicator:checked, QAbstractItemView::indicator:checked {{
        background: {p.accent_fill}; border: {b}px solid {p.accent_fill}; image: url({check}); }}

    QSlider::groove:horizontal {{ height: 4px; background: {p.border}; border-radius: 2px; }}
    QSlider::sub-page:horizontal {{ background: {p.accent}; border-radius: 2px; }}
    QSlider::handle:horizontal {{ background: {p.text}; width: 14px; height: 14px;
        margin: -5px 0; border-radius: 7px; }}
    QSlider::handle:horizontal:focus {{ background: {focus}; }}

    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle {{ background: transparent; border-radius: 3px; min-height: 28px;
        min-width: 28px; }}
    QScrollBar[hovered="true"]::handle {{ background: {rgba(p.text, 0.22)}; }}
    QScrollBar[hovered="true"]::handle:hover {{ background: {rgba(p.text, 0.35)}; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page,
    QScrollBar::sub-page {{ background: none; height: 0; width: 0; }}

    QMenu {{ background: {popup}; border: {b}px solid {line}; border-radius: {rc}px;
        padding: 4px; }}
    QMenu::item {{ padding: 6px 18px; border-radius: {min(rc, 6)}px; }}
    QMenu::item:selected {{ background: {p.accent_soft}; color: {p.text}; }}
    QMenu::separator {{ height: 1px; background: {p.hairline}; margin: 4px 8px; }}
    """
    return sheet + (t.qss(p, t) if t.qss else "")


class ScrollbarReveal(QObject):
    """Thin scrollbars that only appear while the pointer is over their scroll area."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        kind = event.type()
        if kind in (QEvent.Type.Enter, QEvent.Type.Leave) and isinstance(watched,
                                                                          QAbstractScrollArea):
            shown = kind == QEvent.Type.Enter
            for bar in (watched.verticalScrollBar(), watched.horizontalScrollBar()):
                if bar.property("hovered") != shown:
                    bar.setProperty("hovered", shown)
                    bar.style().unpolish(bar)
                    bar.style().polish(bar)
        return False


_reveal = ScrollbarReveal()


def reveal_scrollbars(root: QWidget) -> None:
    """Install the hover reveal on every scroll area in ``root`` (call after building it)."""
    areas = root.findChildren(QAbstractScrollArea)
    if isinstance(root, QAbstractScrollArea):
        areas.append(root)
    for area in areas:
        if not area.property("_reveal"):
            area.setProperty("_reveal", True)
            area.installEventFilter(_reveal)


# ----- current palette (widgets re-tint their icons when it changes) ----------------------------
class _ThemeSignals(QObject):
    changed = Signal(object)  # Palette


signals = _ThemeSignals()
_tokens: Tokens | None = None


def tokens(style: str = "classic", mode: str = "dark", accent: str = ACCENTS["Violet"],
           reduce_transparency: bool = False) -> Tokens:
    """The token set for ``style`` in ``mode`` (dark | light | system) with ``accent``."""
    dark = system_prefers_dark() if mode == "system" else mode != "light"
    if not QColor(accent).isValid():
        accent = ACCENTS["Violet"]
    return _build(style, dark, QColor(accent).name(), reduce_transparency)


@functools.lru_cache(maxsize=64)
def _build(style: str, dark: bool, accent: str, reduce_transparency: bool) -> Tokens:
    from wisp.ui import themes

    return themes.build(style, dark, accent, reduce_transparency)


def current_tokens() -> Tokens:
    global _tokens
    if _tokens is None:
        _tokens = tokens()
    return _tokens


def current() -> Palette:
    return current_tokens().palette


def set_current(p: Palette, t: Tokens | None = None) -> None:
    """Make ``t`` (or the current style with palette ``p``) current and tell every widget."""
    global _tokens
    if t is None:
        from dataclasses import replace

        island = p if p.dark else palette("dark", p.accent)
        t = replace(current_tokens(), palette=p, island=island)
    _tokens = t
    signals.changed.emit(t.palette)


DARK_SURFACE_PROPERTY = "darkSurface"  # set on the island: its own palette (D-045, D-063)


def palette_for(widget: QWidget | None) -> Palette:
    """The palette a widget is drawn with: the app's, or the style's island palette inside a
    widget marked with DARK_SURFACE_PROPERTY (the island)."""
    while widget is not None:
        if widget.property(DARK_SURFACE_PROPERTY):
            return current_tokens().island
        widget = widget.parentWidget()
    return current()
