"""General settings: Antigravity CLI (``agy``) status, model dropdowns (including dictation),
language, idle timeout, Island position (avoiding Dynamic Edge), start-up, and Uninstall."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from wisp import startup, uninstall
from wisp.ai import agy
from wisp.settings import LANGUAGE_CODES, Settings, SettingsStore
from wisp.ui.settings.base import SettingsPage, hint

LANGUAGES = [name for name in LANGUAGE_CODES if name != "English"]
POSITION_LABELS = [
    ("top-right", "Top right (avoids Dynamic Edge)"),
    ("top-left", "Top left"),
    ("bottom-centre", "Bottom centre"),
    ("top-centre-offset", "Below top centre"),
    ("top-centre", "Top centre"),
]


def model_id_of(combo: QComboBox) -> str:
    """Return the selected or typed model ID from an editable model dropdown."""
    text = combo.currentText().strip()
    if not text:
        return ""
    index = combo.findText(text)
    if index >= 0:
        data = combo.itemData(index)
        return str(data) if data is not None else text
    return text


def fallback_name(combo: QComboBox) -> str:
    """The fallback model chosen ("" for Off), whether picked from the list or typed."""
    text = combo.currentText().strip()
    if text == combo.itemText(0):  # "Off"
        return ""
    index = combo.findText(text)
    return (combo.itemData(index) or "") if index >= 0 else text


def _fill_model_combo(combo: QComboBox, models: list[tuple[str, str]],
                      current: str, *, allow_off: bool = False) -> None:
    combo.blockSignals(True)
    combo.clear()
    if allow_off:
        combo.addItem("Off", "")
    seen: set[str] = set()
    for model_id, label in models:
        display = f"{label} ({model_id})" if label and label != model_id else model_id
        combo.addItem(display, model_id)
        seen.add(model_id)
    if current and current not in seen:
        combo.addItem(current, current)
    index = combo.findData(current)
    if index >= 0:
        combo.setCurrentIndex(index)
    else:
        combo.setEditText(current)
    combo.blockSignals(False)


class _CliCheckBridge(QObject):
    finished = Signal(bool, str, object)  # ok, message, models list


class GeneralPage(SettingsPage):
    title = "General"

    def __init__(self, store: SettingsStore, keystore=None,
                 uninstall_app: Callable[[], None] | None = None,
                 uninstaller: Callable[[], object] = uninstall.uninstaller_path):
        """``uninstall_app`` closes Wisp and starts its uninstaller (D-061); the button shows
        only when ``uninstaller()`` finds one, i.e. in an installed copy."""
        super().__init__()
        self._store = store
        self._keystore = keystore  # kept optional for callers/tests
        self._uninstall_app = uninstall_app
        self._models: list[tuple[str, str]] = list(agy.DEFAULT_MODELS)
        self._bridge = _CliCheckBridge()
        self._bridge.finished.connect(self._on_cli_checked)

        layout = QVBoxLayout(self)

        cli_box = QGroupBox("Antigravity CLI (agy)")
        cli_layout = QVBoxLayout(cli_box)
        self.cli_status = QLabel()
        self.cli_status.setWordWrap(True)
        cli_layout.addWidget(self.cli_status)
        row = QHBoxLayout()
        self.check_cli_button = QPushButton("Check CLI && refresh models")
        self.check_cli_button.setProperty("primary", True)
        self.check_cli_button.clicked.connect(self._check_cli)
        row.addWidget(self.check_cli_button)
        row.addStretch(1)
        cli_layout.addLayout(row)
        self.cli_message = QLabel()
        self.cli_message.setWordWrap(True)
        cli_layout.addWidget(self.cli_message)
        cli_layout.addWidget(hint(
            "Wisp uses your installed Antigravity CLI (agy) for voice, chat, dictation and "
            "Screen Assist — no Gemini API key is required. Sign in once with "
            "<b>agy login</b> in a terminal if prompted."
        ))
        layout.addWidget(cli_box)

        ai_box = QGroupBox("Assistant")
        form = QFormLayout(ai_box)
        self.live_model = QComboBox()
        self.live_model.setObjectName("LiveModel")
        self.live_model.setEditable(True)
        self.dictation_model = QComboBox()
        self.dictation_model.setObjectName("DictationModel")
        self.dictation_model.setAccessibleName("Dictation model")
        self.dictation_model.setEditable(True)
        self.dictation_model.setToolTip(
            "Model used by the Antigravity CLI to transcribe and clean up dictation.")
        self.text_model = QComboBox()
        self.text_model.setObjectName("TextModel")
        self.text_model.setEditable(True)
        self.fallback_model = QComboBox()
        self.fallback_model.setObjectName("FallbackModel")
        self.fallback_model.setEditable(True)
        self.fallback_model.setToolTip(
            "Used only when the Screen Assist model is still busy after retrying. "
            "Screen Assist then says which model answered.")
        self.language = QComboBox()
        self.language.setEditable(True)
        self.language.addItems(LANGUAGES)
        self.idle_timeout = QSpinBox()
        self.idle_timeout.setRange(1, 240)
        self.idle_timeout.setSuffix(" min")
        form.addRow("Voice / chat model", self.live_model)
        form.addRow("Dictation model", self.dictation_model)
        form.addRow("Screen Assist model", self.text_model)
        form.addRow("Fallback model (when busy)", self.fallback_model)
        form.addRow("Language", self.language)
        form.addRow("Close idle voice session after", self.idle_timeout)
        layout.addWidget(ai_box)

        app_box = QGroupBox("App")
        app_form = QFormLayout(app_box)
        self.start_with_windows = QCheckBox("Start Wisp when I sign in to Windows")
        self.show_island = QCheckBox("Show the Island on screen")
        self.island_position = QComboBox()
        self.island_position.setObjectName("IslandPosition")
        self.island_position.setAccessibleName("Island position")
        for key, label in POSITION_LABELS:
            self.island_position.addItem(label, key)
        self.island_top_offset = QSpinBox()
        self.island_top_offset.setObjectName("IslandTopOffset")
        self.island_top_offset.setRange(0, 240)
        self.island_top_offset.setSuffix(" px")
        self.island_position.currentIndexChanged.connect(self._sync_offset_enabled)
        self.island_monitor = QComboBox()
        self.island_monitor.addItem("Main display", "primary")
        self.island_monitor.addItem("The display with the pointer", "cursor")
        self.island_hide = QCheckBox("Hide the Island when nothing is happening")
        self.island_hide.setToolTip("It slides out of view; move the pointer to the screen edge "
                                    "where it was to bring it back")
        self.island_hide_after = QSpinBox()
        self.island_hide_after.setRange(3, 15)
        self.island_hide_after.setSuffix(" s")
        self.island_hide.toggled.connect(self.island_hide_after.setEnabled)
        self.island_keep_music = QCheckBox("Keep it visible while music plays")
        self.clipboard_size = QSpinBox()
        self.clipboard_size.setRange(5, 500)
        self.typing_wpm = QSpinBox()
        self.typing_wpm.setRange(10, 200)
        self.typing_wpm.setSuffix(" words/min")
        app_form.addRow(self.start_with_windows)
        app_form.addRow(self.show_island)
        app_form.addRow("Island position", self.island_position)
        app_form.addRow("Top offset (below top centre)", self.island_top_offset)
        app_form.addRow("Island on", self.island_monitor)
        app_form.addRow(self.island_hide)
        app_form.addRow("Hide after", self.island_hide_after)
        app_form.addRow(self.island_keep_music)
        app_form.addRow("Clipboard history items", self.clipboard_size)
        app_form.addRow("Your typing speed (for Stats)", self.typing_wpm)
        self.uninstall_button = QPushButton("Uninstall Wisp…")
        self.uninstall_button.setToolTip(
            "Closes Wisp and starts its uninstaller, which asks before removing anything and "
            "whether to delete your data too")
        self.uninstall_button.clicked.connect(self._confirm_uninstall)
        installed = uninstall_app is not None and uninstaller() is not None
        self.uninstall_button.setVisible(installed)
        app_form.addRow(self.uninstall_button)
        layout.addWidget(app_box)
        layout.addStretch(1)
        self._show_cli_status()

    def _sync_offset_enabled(self) -> None:
        self.island_top_offset.setEnabled(
            self.island_position.currentData() == "top-centre-offset")

    def _show_cli_status(self) -> None:
        found = agy.find_agy()
        if found:
            self.cli_status.setText(f"Ready: {found}")
        else:
            self.cli_status.setText(
                "Not found — install Antigravity CLI (agy) and run 'agy login'.")

    def _set_message(self, text: str, kind: str) -> None:
        self.cli_message.setText(text)
        self.cli_message.setProperty("error", kind == "error")
        self.cli_message.setProperty("ok", kind == "ok")
        self.cli_message.style().unpolish(self.cli_message)
        self.cli_message.style().polish(self.cli_message)

    def _check_cli(self) -> None:
        self.check_cli_button.setEnabled(False)
        self._set_message("Checking Antigravity CLI and available models…", "info")

        def worker() -> None:
            ok, message = agy.check_cli()
            models = agy.list_models() if ok else list(agy.DEFAULT_MODELS)
            self._bridge.finished.emit(ok, message, models)

        threading.Thread(target=worker, name="agy-check", daemon=True).start()

    def _on_cli_checked(self, ok: bool, message: str, models: list[tuple[str, str]]) -> None:
        self.check_cli_button.setEnabled(True)
        self._show_cli_status()
        self._set_message(message, "ok" if ok else "error")
        if ok and models:
            self._models = list(models)
            self._refresh_model_combos()

    def _refresh_model_combos(self) -> None:
        live = model_id_of(self.live_model)
        dictation = model_id_of(self.dictation_model)
        text = model_id_of(self.text_model)
        fallback = fallback_name(self.fallback_model)
        _fill_model_combo(self.live_model, self._models, live)
        _fill_model_combo(self.dictation_model, self._models, dictation)
        _fill_model_combo(self.text_model, self._models, text)
        _fill_model_combo(self.fallback_model, self._models, fallback, allow_off=True)

    def _confirm_uninstall(self) -> None:
        answer = QMessageBox.question(
            self, "Uninstall Wisp",
            "Wisp will close and its uninstaller will start. The uninstaller asks once more "
            "before removing anything, and whether to delete your Wisp data (settings, "
            "memories, logs) too.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes and self._uninstall_app is not None:
            self._uninstall_app()

    def load(self, settings: Settings) -> None:
        _fill_model_combo(self.live_model, self._models, settings.ai.live_model)
        _fill_model_combo(self.dictation_model, self._models, settings.ai.dictation_model)
        _fill_model_combo(self.text_model, self._models, settings.ai.text_model)
        _fill_model_combo(self.fallback_model, self._models, settings.ai.fallback_text_model,
                          allow_off=True)
        self.language.setCurrentText(settings.ai.language)
        self.idle_timeout.setValue(settings.ai.idle_timeout_min)
        self.start_with_windows.setChecked(startup.is_enabled())
        self.show_island.setChecked(settings.general.show_island)
        index = self.island_position.findData(settings.general.island_position)
        self.island_position.setCurrentIndex(max(0, index))
        self.island_top_offset.setValue(settings.general.island_top_offset)
        self._sync_offset_enabled()
        index = self.island_monitor.findData(settings.general.island_monitor)
        self.island_monitor.setCurrentIndex(max(0, index))
        self.island_hide.setChecked(settings.general.island_hide_when_idle)
        self.island_hide_after.setValue(settings.general.island_hide_after_s)
        self.island_hide_after.setEnabled(settings.general.island_hide_when_idle)
        self.island_keep_music.setChecked(settings.general.island_keep_for_music)
        self.clipboard_size.setValue(settings.general.clipboard_history_size)
        self.typing_wpm.setValue(settings.general.typing_wpm)
        self._show_cli_status()

    def apply(self, settings: Settings) -> None:
        settings.ai.live_model = model_id_of(self.live_model)
        settings.ai.dictation_model = model_id_of(self.dictation_model)
        settings.ai.text_model = model_id_of(self.text_model)
        settings.ai.fallback_text_model = fallback_name(self.fallback_model)
        settings.ai.language = self.language.currentText().strip() or "English (UK)"
        settings.ai.idle_timeout_min = self.idle_timeout.value()
        settings.general.start_with_windows = self.start_with_windows.isChecked()
        settings.general.show_island = self.show_island.isChecked()
        settings.general.island_position = self.island_position.currentData() or "top-right"
        settings.general.island_top_offset = self.island_top_offset.value()
        settings.general.island_monitor = self.island_monitor.currentData() or "primary"
        settings.general.island_hide_when_idle = self.island_hide.isChecked()
        settings.general.island_hide_after_s = self.island_hide_after.value()
        settings.general.island_keep_for_music = self.island_keep_music.isChecked()
        settings.general.clipboard_history_size = self.clipboard_size.value()
        settings.general.typing_wpm = self.typing_wpm.value()
