from __future__ import annotations

import pytest

from wisp.settings import SettingsStore

pytestmark = [pytest.mark.qt, pytest.mark.windows]


def test_general_page_round_trip(qtbot, tmp_path, monkeypatch):
    from wisp import startup
    from wisp.ui.settings.dialog import SettingsDialog
    from wisp.ui.settings.general_page import GeneralPage

    monkeypatch.setattr(startup, "is_enabled", lambda: False)
    store = SettingsStore(tmp_path / "s.json")
    page = GeneralPage(store)
    dialog = SettingsDialog(store, [page])
    qtbot.addWidget(dialog)
    dialog.open_page("General")
    assert page.cli_status.text()
    page.idle_timeout.setValue(17)
    page.live_model.setEditText("gemini-4-neon-low")
    idx = page.dictation_model.findData("gemini-4-carbon-low")
    assert idx >= 0
    page.dictation_model.setCurrentIndex(idx)
    pos_idx = page.island_position.findData("bottom-centre")
    assert pos_idx >= 0
    page.island_position.setCurrentIndex(pos_idx)
    assert dialog.apply()
    saved = SettingsStore(tmp_path / "s.json").get()
    assert saved.ai.idle_timeout_min == 17
    assert saved.ai.live_model == "gemini-4-neon-low"
    assert saved.ai.dictation_model == "gemini-4-carbon-low"
    assert saved.general.island_position == "bottom-centre"


def test_general_page_top_offset_enabled_only_for_offset_mode(qtbot, tmp_path, monkeypatch):
    from wisp import startup
    from wisp.ui.settings.general_page import GeneralPage

    monkeypatch.setattr(startup, "is_enabled", lambda: False)
    store = SettingsStore(tmp_path / "s.json")
    page = GeneralPage(store)
    qtbot.addWidget(page)
    page.load(store.get())
    assert not page.island_top_offset.isEnabled()
    page.island_position.setCurrentIndex(page.island_position.findData("top-centre-offset"))
    assert page.island_top_offset.isEnabled()


def test_invalid_settings_show_error(qtbot, tmp_path, monkeypatch):
    from wisp import startup
    from wisp.ui.settings.dialog import SettingsDialog
    from wisp.ui.settings.general_page import GeneralPage

    monkeypatch.setattr(startup, "is_enabled", lambda: False)
    store = SettingsStore(tmp_path / "s.json")
    page = GeneralPage(store)
    dialog = SettingsDialog(store, [page])
    qtbot.addWidget(dialog)
    dialog.open_page()
    page.live_model.setEditText("   ")
    assert not dialog.apply()
    assert "Voice model" in dialog.error.text()
