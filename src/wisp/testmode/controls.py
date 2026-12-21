"""The "Wisp test controls" window (test mode only, D-063): voice states on demand, a fake sound
level, every style and its switches, and a button per window, so a UI test (Cua Driver) can reach
each screen and state by clicking inside Wisp's own windows."""

from __future__ import annotations

import logging
import math
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from wisp.tools.base import Origin
from wisp.ui import chrome, theme, themes
from wisp.ui.widgets import name_controls

log = logging.getLogger(__name__)
STATES = {
    "idle": "Ready",
    "listening": "Listening…",
    "thinking": "Thinking…",
    "speaking": "Speaking",
    "error": "Something went wrong (test)",
    "offline": "Offline",
}


def _button(text: str, name: str, accessible: str | None = None) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(name)
    button.setAccessibleName(accessible or text)
    return button


class TestControls(QWidget):
    def __init__(self, wisp_app) -> None:
        super().__init__(None)
        self.app = wisp_app
        self.setObjectName("Window")
        self.setWindowTitle("Wisp test controls")
        self.setMinimumWidth(460)
        chrome.prepare(self)
        layout = QVBoxLayout(self)
        s = theme.SPACE
        layout.setContentsMargins(s["l"], s["l"], s["l"], s["l"])
        layout.setSpacing(s["m"])
        note = QLabel("Test mode: no hotkeys, microphone, API calls or system changes.")
        note.setProperty("secondary", True)
        note.setWordWrap(True)
        layout.addWidget(note)

        voice_box = QGroupBox("Voice state")
        voice = QGridLayout(voice_box)
        self.states = QButtonGroup(self)
        for index, (state, _text) in enumerate(STATES.items()):
            button = _button(state.capitalize(), f"State_{state}", f"Voice state {state}")
            button.setCheckable(True)
            button.clicked.connect(lambda _c=False, st=state: self.force(st))
            self.states.addButton(button)
            voice.addWidget(button, index // 3, index % 3)
        self.level = QSlider(Qt.Orientation.Horizontal)
        self.level.setObjectName("Level")
        self.level.setAccessibleName("Sound level")
        self.level.setRange(0, 100)
        self.level.setValue(60)
        self.wobble = QCheckBox("Wobble the level")
        self.wobble.setObjectName("Wobble")
        self.wobble.setAccessibleName("Wobble the sound level")
        self.wobble.setChecked(True)
        voice.addWidget(QLabel("Level"), 2, 0)
        voice.addWidget(self.level, 2, 1)
        voice.addWidget(self.wobble, 2, 2)
        layout.addWidget(voice_box)

        style_box = QGroupBox("Style")
        styles = QGridLayout(style_box)
        for index, (key, label) in enumerate(themes.LABELS.items()):
            button = _button(label, f"Style_{key}", f"Style {label}")
            button.clicked.connect(lambda _c=False, k=key: self.app.choose_look(style=k))
            styles.addWidget(button, index // 3, index % 3)
        row = (len(themes.LABELS) + 2) // 3
        for column, mode in enumerate(("dark", "light")):
            button = _button(mode.capitalize(), f"Mode_{mode}", f"Mode {mode}")
            button.clicked.connect(lambda _c=False, m=mode: self.app.choose_look(mode=m))
            styles.addWidget(button, row, column)
        self.reduce_motion = QCheckBox("Reduce motion")
        self.reduce_motion.setObjectName("ReduceMotion")
        self.reduce_motion.setAccessibleName("Reduce motion")
        self.reduce_transparency = QCheckBox("Reduce transparency")
        self.reduce_transparency.setObjectName("ReduceTransparency")
        self.reduce_transparency.setAccessibleName("Reduce transparency")
        loadout = wisp_app.settings_store.peek().loadout
        self.reduce_motion.setChecked(loadout.reduce_motion)
        self.reduce_transparency.setChecked(loadout.reduce_transparency)
        self.reduce_motion.toggled.connect(lambda on: self.app.choose_look(reduce_motion=on))
        self.reduce_transparency.toggled.connect(
            lambda on: self.app.choose_look(reduce_transparency=on))
        switches = QHBoxLayout()
        switches.addWidget(self.reduce_motion)
        switches.addWidget(self.reduce_transparency)
        styles.addLayout(switches, row + 1, 0, 1, 3)
        layout.addWidget(style_box)

        windows_box = QGroupBox("Windows")
        windows = QGridLayout(windows_box)
        actions = [
            ("Open settings", "OpenSettings", lambda: self.app.open_settings("Appearance")),
            ("Open console", "OpenConsole", self.app.console.open),
            ("Expand island", "ExpandIsland", self.app.island.expand),
            ("Collapse island", "CollapseIsland", self.app.island.collapse),
            ("Show confirm card", "ShowConfirm", self.show_confirm),
            ("Show banner", "ShowBanner", self.show_banner),
        ]
        for index, (text, name, action) in enumerate(actions):
            button = _button(text, name)
            button.clicked.connect(action)
            windows.addWidget(button, index // 2, index % 2)
        layout.addWidget(windows_box)
        name_controls(self)
        self.force("idle")

    # ----- voice states ------------------------------------------------------------------------
    def _level(self, state: str) -> float:
        if state not in ("listening", "speaking"):
            return 0.0
        level = self.level.value() / 100
        if self.wobble.isChecked():
            level *= 0.55 + 0.45 * math.sin(time.monotonic() * 7.0)
        return max(0.0, level)

    def force(self, state: str) -> None:
        """Show ``state`` everywhere the voice state shows (island, console, tray)."""
        log.info("Test mode: voice state %s", state)
        self.app.voice.compute_visual = lambda: (state, self._level(state), STATES[state])
        for button in self.states.buttons():
            button.setChecked(button.objectName() == f"State_{state}")

    # ----- windows -----------------------------------------------------------------------------
    def show_confirm(self) -> None:
        """A made-up destructive action: approving or declining it runs nothing."""
        self.app.confirmations.create("delete_file", {"path": "C:/test/report.docx"},
                                      "Move report.docx to the Recycle Bin", Origin.VOICE)

    def show_banner(self) -> None:
        self.app.island.machine.post("Routine done", "Weekly review finished", "check",
                                     "success")

    def open(self) -> None:
        self.show()
        chrome.apply(self)
        self.raise_()
