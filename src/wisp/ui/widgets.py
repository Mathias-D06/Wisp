"""Small shared widgets built on the theme tokens: icon buttons and toggle switches."""

from __future__ import annotations

from PySide6.QtCore import Property, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSlider,
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QToolButton,
    QWidget,
)

from wisp.ui import iconset, motion, theme


class IconButton(QToolButton):
    """A borderless icon button (optionally checkable, with a second icon when checked)."""

    def __init__(self, icon: str, tooltip: str, size: int = theme.ICON_SM, *,
                 checked_icon: str | None = None, checkable: bool = False, text: str = "",
                 parent=None):
        super().__init__(parent)
        self.setObjectName("IconButton")
        self._icon, self._checked_icon = icon, checked_icon
        self._hover = 0.0
        self.setIconSize(QSize(size, size))
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if text:
            self.setText(text)
            self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggled.connect(self.refresh)
        theme.signals.changed.connect(self.refresh)  # bound: dropped when the button is deleted
        self.refresh()

    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hover = Property(float, _get_hover, _set_hover)

    def enterEvent(self, event) -> None:
        motion.animate(self, b"hover", self._hover, 1.0, motion.FAST_MS)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        motion.animate(self, b"hover", self._hover, 0.0, motion.FAST_MS)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        if self._hover > 0.01:
            p = theme.palette_for(self)
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            bg = theme.qcolor(p.hover)
            bg.setAlphaF(bg.alphaF() * self._hover)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            r = min(theme.current_tokens().button_radius, min(self.width(), self.height()) / 2)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), r, r)
            painter.end()
        super().paintEvent(event)

    def set_icon_name(self, name: str) -> None:
        self._icon = name
        self.refresh()

    def refresh(self, *_args) -> None:
        p = theme.palette_for(self)
        name = self._checked_icon if self.isChecked() and self._checked_icon else self._icon
        color = p.accent if self.isChecked() else p.secondary
        self.setIcon(iconset.icon(name, color, disabled=p.muted))


class ToggleSwitch(QCheckBox):
    """A switch with the QCheckBox API (checked/toggled); the knob slides with a spring feel."""

    WIDTH, HEIGHT = 36, 20

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._offset = 0.0
        self._hover = 0.0
        self.toggled.connect(self._slide)
        theme.signals.changed.connect(self._restyle)

    def _restyle(self, _palette) -> None:
        self.update()

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, value: float) -> None:
        self._offset = value
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hover = Property(float, _get_hover, _set_hover)

    def enterEvent(self, event) -> None:
        motion.animate(self, b"hover", self._hover, 1.0, motion.FAST_MS)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        motion.animate(self, b"hover", self._hover, 0.0, motion.FAST_MS)
        super().leaveEvent(event)

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        self._offset = 1.0 if checked else 0.0
        self.update()

    def _slide(self, checked: bool) -> None:
        motion.animate(self, b"offset", self._offset, 1.0 if checked else 0.0,
                       motion.NORMAL_MS, easing=motion.EASING_SPRING)

    def sizeHint(self) -> QSize:
        text_width = self.fontMetrics().horizontalAdvance(self.text()) + 10 if self.text() else 0
        return QSize(self.WIDTH + text_width, max(self.HEIGHT, self.fontMetrics().height()) + 4)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, _event) -> None:
        p = theme.palette_for(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        top = (self.height() - self.HEIGHT) / 2
        track = QRectF(0.5, top + 0.5, self.WIDTH - 1, self.HEIGHT - 1)
        off, on = theme.qcolor(p.surface2), theme.qcolor(p.accent_fill)
        mix = max(0.0, min(1.0, self._offset))
        fill = QColor.fromRgbF(off.redF() + (on.redF() - off.redF()) * mix,
                               off.greenF() + (on.greenF() - off.greenF()) * mix,
                               off.blueF() + (on.blueF() - off.blueF()) * mix)
        painter.setBrush(fill)
        border = QColor(p.accent if self._hover > 0.2 and mix < 0.5 else p.muted)
        painter.setPen(border if mix < 0.5 else fill)
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        knob = self.HEIGHT - 8
        travel = self.WIDTH - 8 - knob
        x = max(2.0, min(float(self.WIDTH - 2 - knob), 4 + travel * self._offset))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p.accent_text) if mix >= 0.5 else QColor(p.secondary))
        painter.drawEllipse(QRectF(x, top + 4, knob, knob))
        if self.text():
            painter.setPen(QColor(p.text) if self.isEnabled() else QColor(p.muted))
            painter.drawText(QRectF(self.WIDTH + 10, 0, self.width() - self.WIDTH - 10,
                                    self.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                             self.text())
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QColor(p.accent))
            painter.drawRoundedRect(track.adjusted(-2, -2, 2, 2), track.height() / 2 + 2,
                                    track.height() / 2 + 2)
        painter.end()


INPUTS = (QAbstractButton, QLineEdit, QComboBox, QAbstractSlider, QAbstractSpinBox)


def _label_text(label: QWidget | None) -> str:
    return label.text().replace("&", "").rstrip(": ").strip() if isinstance(label, QLabel) else ""


def name_controls(root: QWidget) -> None:
    """Give each unnamed control in ``root`` an accessible name from what a sighted user sees
    beside it: its form label, else its placeholder, else its tooltip's first line (screen
    readers and UI tests read the name; D-063). Call once a window is built."""
    for form in root.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            label = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
            field = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
            name = _label_text(label.widget() if label is not None else None)
            if not name or field is None:
                continue
            widgets = [field.widget()] if field.widget() is not None else [
                field.layout().itemAt(i).widget() for i in range(field.layout().count())
            ] if field.layout() is not None else []
            inputs = [w for w in widgets if isinstance(w, INPUTS) and not w.accessibleName()]
            for widget in inputs:
                if not (isinstance(widget, QAbstractButton) and widget.text().strip()):
                    widget.setAccessibleName(name)
    for widget in root.findChildren(QWidget):
        if not isinstance(widget, INPUTS) or widget.accessibleName():
            continue
        if isinstance(widget, QAbstractButton) and widget.text().strip():
            continue
        hint = widget.placeholderText() if isinstance(widget, QLineEdit) else ""
        if not hint and widget.toolTip():
            hint = widget.toolTip().splitlines()[0]
        if hint:
            widget.setAccessibleName(hint.rstrip("…."))
