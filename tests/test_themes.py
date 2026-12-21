"""D-063: styles as token sets, the live switcher, reduce transparency, --theme, test mode."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSlider,
    QAbstractSpinBox,
    QComboBox,
    QLineEdit,
    QScrollBar,
    QWidget,
)

from wisp.settings import STYLES, THEMES, SettingsStore
from wisp.ui import theme, themes
from wisp.ui.orb import orb_look, paint_orb, state_color

pytestmark = pytest.mark.qt
ROOT = Path(__file__).resolve().parent.parent
VOICE_STATES = ("idle", "listening", "thinking", "speaking", "error", "offline")
CASES = [(style, mode) for style in STYLES for mode in ("dark", "light")]


def _behind(t: theme.Tokens, p: theme.Palette) -> list[str]:
    """What a translucent surface can sit over: the window colour and each backdrop colour."""
    return [theme.solid(p.bg, c) for c in (*t.backdrop_colors, "#000000")] if t.translucent \
        else [theme.solid(p.bg, "#000000")]


def _surfaces(t: theme.Tokens, p: theme.Palette) -> dict[str, str]:
    """Every surface text sits on, flattened over the worst backdrop colour behind it."""
    seen = {}
    for name in ("bg", "surface", "surface2", "hover"):
        for index, under in enumerate(_behind(t, p)):
            seen[f"{name}@{index}"] = theme.solid(getattr(p, name), under)
    return seen


@pytest.mark.parametrize(("style", "mode"), CASES)
def test_every_style_builds_tokens_stylesheet_and_orbs(qapp, style, mode):
    t = theme.tokens(style, mode, theme.ACCENTS["Teal"])
    assert t.style == style
    assert t.palette.dark == (mode == "dark" or style in themes.DARK_ONLY)
    sheet = theme.stylesheet(t.palette, t)
    assert "QPushButton" in sheet and "{" in sheet
    theme.set_current(t.palette, t)
    image = QImage(96, 96, QImage.Format.Format_ARGB32_Premultiplied)
    for state in VOICE_STATES:
        image.fill(0)
        painter = QPainter(image)
        for moving in (True, False):
            glow, scale = orb_look(state, 1.3, 0.6, moving)
            paint_orb(painter, 96, state_color(state, t.palette.accent, t.palette), glow,
                      scale, state, 1.3, 0.6)
        painter.end()
        assert QColor(image.pixel(48, 48)).alpha() > 0, f"{style}: the {state} orb is empty"


@pytest.mark.parametrize(("style", "mode"), CASES)
def test_text_meets_wcag_aa_in_every_style(qapp, style, mode):
    t = theme.tokens(style, mode, theme.ACCENTS["Violet"])
    for label, p in (("app", t.palette), ("island", t.island)):
        for surface, colour in _surfaces(t, p).items():
            for text in ("text", "secondary", "muted"):
                ratio = theme.contrast(theme.solid(getattr(p, text), colour), colour)
                assert ratio >= 4.5, f"{style}/{mode} {label}: {text} on {surface} {ratio:.2f}"
            accent_text = theme.contrast(theme.solid(p.accent_text, p.accent_fill),
                                         theme.solid(p.accent_fill, colour))
            assert accent_text >= 4.5, f"{style}/{mode} {label}: accent button {accent_text:.2f}"


@pytest.mark.parametrize(("style", "mode"), CASES)
def test_controls_and_focus_meet_three_to_one(qapp, style, mode):
    """WCAG 1.4.11: a control's outline (where the style relies on it) and the focus ring stand
    out at 3:1 from the surface they sit on."""
    t = theme.tokens(style, mode, theme.ACCENTS["Violet"])
    p = t.palette
    for surface, colour in _surfaces(t, p).items():
        focus = theme.contrast(theme.solid(p.focus or p.accent, colour), colour)
        assert focus >= 3.0, f"{style}/{mode}: focus ring on {surface} {focus:.2f}"
        if p.outline:
            outline = theme.contrast(theme.solid(p.outline, colour), colour)
            assert outline >= 3.0, f"{style}/{mode}: outline on {surface} {outline:.2f}"


@pytest.mark.parametrize("style", STYLES)
def test_reduce_transparency_makes_every_surface_solid(qapp, style):
    t = theme.tokens(style, "dark", theme.ACCENTS["Violet"], reduce_transparency=True)
    assert not t.translucent and not t.mica and not t.acrylic
    for p in (t.palette, t.island):
        for name in ("bg", "surface", "surface2", "hover", "pressed"):
            assert theme.qcolor(getattr(p, name)).alphaF() == 1.0, (style, name)
    assert theme.qcolor(t.island_fill).alphaF() == 1.0


def test_liquid_glass_enables_acrylic_when_transparent(qapp):
    t = theme.tokens("liquid_glass", "dark", theme.ACCENTS["Violet"], reduce_transparency=False)
    assert t.translucent and t.acrylic and not t.mica
    assert t.island_border == ""


def test_tokens_are_cached_and_the_stylesheet_is_built_once(qapp):
    a = theme.tokens("classic", "dark", "#14b8a6")
    assert theme.tokens("classic", "dark", "#14b8a6") is a
    assert theme.stylesheet(a.palette, a) is theme.stylesheet(a.palette, a)


def test_classic_is_the_old_look(qapp):
    t = theme.tokens("classic", "light", theme.ACCENTS["Violet"])
    assert t.palette == theme.palette("light", theme.ACCENTS["Violet"])
    assert t.island == theme.palette("dark", theme.ACCENTS["Violet"])  # the island stays black
    assert (t.radius_control, t.radius_panel, t.border, t.orb) == (8, 12, 1, "sphere")
    assert t.mica and t.expand == theme.ISLAND.expand


def test_theme_flags_override_for_one_run():
    from wisp.app import theme_override

    assert theme_override(["wisp", "--theme", STYLES[-1], "--mode", "light"]) == (STYLES[-1],
                                                                                 "light")
    assert theme_override(["wisp", "--theme", "nonsense"]) == (None, None)
    assert theme_override(["wisp", "--theme"]) == (None, None)
    assert theme_override(["wisp"]) == (None, None)


def test_switching_applies_live_and_persists(wisp_app, isolated_data_dir):
    style = STYLES[-1]
    wisp_app.choose_look(style=style, mode="light", reduce_transparency=True)
    t = theme.current_tokens()
    assert t.style == style and not t.translucent
    assert wisp_app.qt_app.styleSheet() == theme.stylesheet(t.palette, t)
    assert wisp_app.island.look.palette == t.island  # the island restyled itself
    saved = SettingsStore(isolated_data_dir / "settings.json").get().loadout
    assert (saved.style, saved.theme, saved.reduce_transparency) == (style, "light", True)


def test_theme_flag_wins_until_a_style_is_chosen(wisp_app):
    wisp_app.theme_override = (STYLES[0], "light")
    wisp_app.restore_look()
    assert not theme.current().dark
    wisp_app.choose_look(mode="dark")
    assert theme.current().dark
    assert wisp_app.settings_store.peek().loadout.theme == "dark"


def test_loadout_preview_shows_unsaved_choices_and_cancel_puts_them_back(wisp_app, qtbot):
    wisp_app.open_settings("Loadout")
    dialog = wisp_app._settings_dialog
    page = next(p for p in dialog._pages if p.title == "Loadout")
    page.theme.setCurrentIndex(page.theme.findData("light"))
    assert not theme.current().dark  # previewed at once
    assert wisp_app.settings_store.peek().loadout.theme == "dark"  # not saved
    dialog.reject()
    assert theme.current().dark


def test_appearance_page_previews_syncs_with_loadout_and_persists(wisp_app, isolated_data_dir):
    wisp_app.open_settings("Appearance")
    dialog = wisp_app._settings_dialog
    appearance = next(p for p in dialog._pages if p.title == "Appearance")
    loadout = next(p for p in dialog._pages if p.title == "Loadout")

    appearance.style.setCurrentIndex(appearance.style.findData("glass"))
    appearance.animation_preset.setCurrentIndex(appearance.animation_preset.findData("snappy"))
    appearance.animation_speed.setValue(150)
    appearance.animate_tabs.setChecked(False)

    assert theme.current_tokens().style == "glass"
    assert loadout.style.currentData() == "glass"
    assert loadout._anim_fields["animation_preset"] == "snappy"
    assert loadout._anim_fields["animation_speed"] == 150
    assert loadout._anim_fields["animate_tabs"] is False

    # Cancel restores saved look
    dialog.reject()
    assert theme.current_tokens().style == "classic"

    # Re-open, change, and Apply -> persisted cleanly without Loadout overwriting it
    wisp_app.open_settings("Appearance")
    appearance.style.setCurrentIndex(appearance.style.findData("material"))
    appearance.animation_preset.setCurrentIndex(appearance.animation_preset.findData("expressive"))
    appearance.animation_speed.setValue(120)
    appearance.animate_lists_charts.setChecked(False)
    assert dialog.apply()
    saved = SettingsStore(isolated_data_dir / "settings.json").get().loadout
    assert saved.style == "material"
    assert saved.animation_preset == "expressive"
    assert saved.animation_speed == 120
    assert saved.animate_lists_charts is False

    # Reduce motion disables speed + category switches and sets preset to "off"
    appearance.reduce_motion.setChecked(True)
    assert appearance.animation_preset.currentData() == "off"
    assert not appearance.animation_speed.isEnabled()
    assert not appearance.animate_windows.isEnabled()
    appearance.reduce_motion.setChecked(False)
    assert appearance.animation_preset.currentData() == "normal"
    assert appearance.animation_speed.isEnabled()


def test_an_unknown_saved_style_falls_back_to_classic(isolated_data_dir):
    path = isolated_data_dir / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"loadout": {"style": "gone"}}', encoding="utf-8")
    store = SettingsStore(path)
    assert store.get().loadout.style == "classic"
    store.save(store.get())  # still saves (an unknown style would fail validation)


def test_every_control_has_an_accessible_name(wisp_app):
    from wisp.testmode.controls import TestControls

    wisp_app.open_settings("General")
    windows = [wisp_app.island.panel, wisp_app.console, wisp_app._settings_dialog,
               wisp_app.confirm_card, TestControls(wisp_app)]
    kinds = (QAbstractButton, QLineEdit, QComboBox, QAbstractSlider, QAbstractSpinBox)
    unnamed = []
    for window in windows:
        for widget in window.findChildren(QWidget):
            if not isinstance(widget, kinds) or widget.parent() is None:
                continue
            if isinstance(widget.parent(), (QComboBox, QAbstractSpinBox, QLineEdit)):
                continue  # inner parts (a combo's line edit, a clear button): the parent's name
            if isinstance(widget, QScrollBar) or widget.objectName().startswith("qt_"):
                continue  # Qt's own parts: scroll bars, a table's corner button
            text = widget.text() if isinstance(widget, QAbstractButton) else ""
            if not (widget.accessibleName() or text.strip()):
                unnamed.append(f"{type(window).__name__}: {type(widget).__name__} "
                               f"{widget.objectName()!r} tooltip={widget.toolTip()!r}")
    assert unnamed == []


def test_test_mode_switches_every_real_side_effect_off(tmp_path):
    """In a separate process: test mode patches modules for the whole process."""
    code = f"""
import os, webbrowser
from pathlib import Path
from wisp import testmode, startup
from wisp.ai import agy
from wisp.system import controls, power, wallpaper
folder = testmode.activate(data_dir=Path({str(tmp_path)!r}) / "t")
assert os.environ["WISP_DATA_DIR"] == str(folder)
os.startfile("C:/nothing-should-open.txt")
assert webbrowser.open("https://example.org")
power.shutdown(); power.restart()
assert controls.set_volume(5) == 5 and controls.volume() == (5, False)
assert startup.is_enabled() is False
startup.set_enabled(True)
assert wallpaper.current() == ""
try:
    agy.run_prompt("hi")
    raise SystemExit("agy CLI was called")
except PermissionError:
    pass
print("ok")
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                            cwd=ROOT, timeout=120)
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_modes_cover_the_settings_list():
    assert set(THEMES) == {"system", "dark", "light"}
    assert list(themes.LABELS) == STYLES  # every saved style key has a module
    assert set(STYLES) == {"classic", "glass", "liquid_glass", "neumorphism", "bauhaus",
                           "material", "aurora"}


def test_dark_only_and_fixed_accent_styles(wisp_app):
    aurora = theme.tokens("aurora", "light", theme.ACCENTS["Teal"])
    assert aurora.palette.dark and aurora.island.dark
    bauhaus_a = theme.tokens("bauhaus", "light", theme.ACCENTS["Teal"])
    bauhaus_b = theme.tokens("bauhaus", "light", theme.ACCENTS["Violet"])
    assert bauhaus_a.palette.accent == bauhaus_b.palette.accent
    assert bauhaus_a.heading_caps
    theme.set_current(bauhaus_a.palette, bauhaus_a)
    from PySide6.QtGui import QFont

    assert theme.ui_font(theme.TITLE, theme.SEMIBOLD).capitalization() == (
        QFont.Capitalization.AllUppercase)
    wisp_app.open_settings("Loadout")
    dialog = wisp_app._settings_dialog
    page = next(p for p in dialog._pages if p.title == "Loadout")
    page.style.setCurrentIndex(page.style.findData("aurora"))
    assert not page.theme.isEnabled() and "dark only" in page.style_note.text().lower()
    page.style.setCurrentIndex(page.style.findData("bauhaus"))
    assert page.theme.isEnabled() and not page.custom_accent.isEnabled()
    dialog.reject()


@pytest.mark.parametrize("style", STYLES)
def test_painted_backdrops_and_distinct_orbs(qapp, style):
    from PySide6.QtCore import QRectF

    from wisp.ui.themes import surface

    t = theme.tokens(style, "dark", theme.ACCENTS["Sky"])
    theme.set_current(t.palette, t)
    if t.backdrop != "none":
        canvas = QImage(160, 120, QImage.Format.Format_ARGB32_Premultiplied)
        canvas.fill(0)
        painter = QPainter(canvas)
        assert surface.paint_backdrop(painter, QRectF(0, 0, 160, 120), t, 1.0)
        painter.end()
        assert QColor(canvas.pixel(80, 60)).alpha() == 255

    # Distinct voice states must produce distinct orb images (not identical shapes/colours)
    frames = {}
    for state in ("idle", "listening", "thinking", "speaking", "error", "offline"):
        img = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        level = 0.75 if state in ("listening", "speaking") else 0.0
        glow, scale = orb_look(state, 1.2, level, True)
        paint_orb(p, 64, state_color(state, t.palette.accent, t.palette), glow, scale, state,
                  1.2, level)
        p.end()
        frames[state] = img.constBits().tobytes()
    assert len(set(frames.values())) == len(frames), f"{style}: duplicate orb states"

