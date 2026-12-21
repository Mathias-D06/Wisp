"""The Settings window: a tab per page, OK/Apply/Cancel."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
)

from wisp.settings import SettingsStore
from wisp.ui import chrome, motion, theme
from wisp.ui.settings.base import SettingsPage
from wisp.ui.widgets import name_controls

log = logging.getLogger(__name__)


class SettingsDialog(QDialog):
    def __init__(self, store: SettingsStore, pages: list[SettingsPage], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Wisp settings")
        self.setMinimumSize(780, 620)
        chrome.prepare(self)
        self._store = store
        self._pages = pages
        layout = QVBoxLayout(self)
        layout.setContentsMargins(theme.SPACE["l"], theme.SPACE["m"], theme.SPACE["l"],
                                  theme.SPACE["l"])
        layout.setSpacing(theme.SPACE["m"])
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        for page in pages:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            scroll.setWidget(page)
            scroll.viewport().setAutoFillBackground(False)
            self.tabs.addTab(scroll, page.title)
        self._last_tab = 0
        self.tabs.currentChanged.connect(self._on_tab_changed)
        layout.addWidget(self.tabs)
        self.error = QLabel()
        self.error.setProperty("error", True)
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Apply
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setProperty("primary", True)
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply)
        layout.addWidget(buttons)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        theme.reveal_scrollbars(self)
        name_controls(self)

    def open_page(self, title: str | None = None) -> None:
        settings = self._store.get()
        for page in self._pages:
            page.load(settings)
        if title:
            for index, page in enumerate(self._pages):
                if page.title == title:
                    self.tabs.setCurrentIndex(index)
        self.error.clear()
        appearing = not self.isVisible()
        self.show()
        chrome.apply(self)
        if appearing:
            motion.window_slide_fade(self, show=True, offset_y=12)
        self.raise_()
        self.activateWindow()

    def _on_tab_changed(self, index: int) -> None:
        widget = self.tabs.widget(index)
        if widget is not None:
            dx = 14 if index > self._last_tab else -14
            motion.slide_fade_in(widget, offset_x=dx, offset_y=0, duration=motion.FAST_MS,
                                 category="tabs")
        self._last_tab = index

    def apply(self) -> bool:
        settings = self._store.get()
        try:
            for page in self._pages:
                page.apply(settings)
            self._store.save(settings)
        except ValueError as exc:
            self.error.setText(str(exc))
            return False
        except OSError as exc:
            log.exception("Saving settings failed")
            self.error.setText(f"Could not save settings: {exc}")
            return False
        self.error.clear()
        saved = self._store.get()
        for page in self._pages:  # another page may have changed its values (Safety → skills)
            if page.reload_after_apply:
                page.load(saved)
        return True

    def _ok(self) -> None:
        if self.apply():
            self.accept()
