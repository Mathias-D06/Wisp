"""Confirmation card: Yes/No for confirm-tier actions, shown near the top of the screen.

The summary is shown whole, as plain text (never rich text), and scrolls past
``SUMMARY_MAX_HEIGHT``: what a voice note's card shows is exactly what is written (D-062).
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QTextOption
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from wisp.tools.base import Origin
from wisp.tools.confirm import ConfirmationManager, PendingAction
from wisp.ui import motion, theme

CARD_WIDTH = 420
SUMMARY_MAX_HEIGHT = 320


class _Bridge(QObject):
    event = Signal(str, object)


class ConfirmCard(QWidget):
    showing = Signal(bool)  # a confirmation is waiting (the island stays visible meanwhile)

    def __init__(self, confirmations: ConfirmationManager):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._confirmations = confirmations
        self._items: list[PendingAction] = []
        self._bridge = _Bridge()
        self._bridge.event.connect(self._on_event)
        confirmations.subscribe(lambda kind, item: self._bridge.event.emit(kind, item))

        frame = QFrame(self)
        frame.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.addWidget(frame)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(theme.SPACE["l"], theme.SPACE["m"], theme.SPACE["l"],
                                  theme.SPACE["m"])
        layout.setSpacing(theme.SPACE["s"])
        self.title = QLabel("Wisp needs your OK")
        self.title.setProperty("heading", True)
        self.summary = QTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setAcceptRichText(False)
        self.summary.setFrameShape(QFrame.Shape.NoFrame)
        self.summary.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.summary.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.summary.setStyleSheet("QTextEdit { background: transparent; }")
        self.summary.setAccessibleName("What Wisp will do")
        self.hint = QLabel()
        self.hint.setProperty("muted", True)
        self.hint.setProperty("caption", True)
        self.hint.setWordWrap(True)
        buttons = QHBoxLayout()
        self.yes = QPushButton("Yes, do it")
        self.yes.setProperty("primary", True)
        self.no = QPushButton("No")
        self.yes.clicked.connect(self._approve)
        self.no.clicked.connect(self._reject)
        buttons.addStretch(1)
        buttons.addWidget(self.no)
        buttons.addWidget(self.yes)
        layout.addWidget(self.title)
        layout.addWidget(self.summary)
        layout.addWidget(self.hint)
        layout.addLayout(buttons)
        self.setFixedWidth(CARD_WIDTH)
        self._expiry = QTimer(self)
        self._expiry.timeout.connect(self._prune)
        self._expiry.start(1000)

    def apply_palette(self, surface: str, border: str) -> None:
        self.setStyleSheet(f"#Card {{ background: {surface}; border: 1px solid {border}; "
                           f"border-radius: {theme.current_tokens().radius_panel}px; }}")

    def _on_event(self, kind: str, item: PendingAction) -> None:
        if kind == "created":
            self._items.append(item)
        else:
            self._items = [i for i in self._items if i.id != item.id]
        self._render()

    def _prune(self) -> None:
        live = {i.id for i in self._confirmations.pending()}
        before = len(self._items)
        self._items = [i for i in self._items if i.id in live]
        if len(self._items) != before:
            self._render()

    def _render(self) -> None:
        self.showing.emit(bool(self._items))
        if not self._items:
            self.hide()
            return
        item = self._items[-1]
        self.summary.setPlainText(item.summary)
        self._fit_summary()
        if item.origin == Origin.SCHEDULE:
            self.title.setText("A scheduled task needs your OK")
            self.hint.setText("Click Yes to run this step or No to skip it.")
        else:
            self.title.setText("Wisp needs your OK")
            self.hint.setText("Say “yes” or “no”, or click.")
        self.adjustSize()
        screen = QGuiApplication.primaryScreen().availableGeometry()
        # Top-right aligned so the card clears Dynamic Edge at top-centre (D-064)
        self.move(screen.x() + screen.width() - self.width() - 20, screen.y() + 64)
        appearing = not self.isVisible()
        self.show()
        self.raise_()
        if appearing:
            motion.window_slide_fade(self, show=True, offset_y=-10)

    def _fit_summary(self) -> None:
        """As tall as the text up to SUMMARY_MAX_HEIGHT, then it scrolls."""
        margins = self.layout().contentsMargins()
        width = CARD_WIDTH - margins.left() - margins.right() - 2 * theme.SPACE["l"] - 2
        document = self.summary.document()
        document.setTextWidth(width - 2 * document.documentMargin())
        height = int(document.size().height()) + 2
        self.summary.setFixedHeight(min(height, SUMMARY_MAX_HEIGHT))
        self.summary.verticalScrollBar().setValue(0)

    def _approve(self) -> None:
        if self._items:
            self._confirmations.approve_click(self._items[-1].id)

    def _reject(self) -> None:
        if self._items:
            self._confirmations.reject_click(self._items[-1].id)
