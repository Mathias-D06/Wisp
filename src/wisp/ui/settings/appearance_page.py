"""Settings → Appearance: dedicated live switcher for styles, themes, accents, transparency,
and granular animation presets, speed, and per-category toggles (D-063, D-064)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from wisp.settings import STYLES, THEMES, LoadoutSettings, Settings
from wisp.ui import theme, themes
from wisp.ui.settings.base import SettingsPage, hint
from wisp.ui.theme import ACCENTS
from wisp.ui.widgets import ToggleSwitch

ANIMATION_LABELS = [
    ("off", "Off (reduced motion)"),
    ("subtle", "Subtle"),
    ("normal", "Normal"),
    ("snappy", "Snappy"),
    ("expressive", "Expressive"),
]


class AppearancePage(SettingsPage):
    title = "Appearance"

    def __init__(self, open_wallpaper=None, preview=None):
        super().__init__()
        self._open_wallpaper = open_wallpaper
        self._preview = preview
        self._loading = False
        self.accent = ACCENTS["Violet"]
        layout = QVBoxLayout(self)

        layout.addWidget(hint(
            "Changes preview live as you pick them. Click Apply or OK to save them, or Cancel "
            "to go back to your previous look."
        ))

        style_box = QGroupBox("Style and theme")
        style_form = QFormLayout(style_box)
        self.style = QComboBox()
        self.style.setObjectName("AppearanceStyle")
        self.style.setAccessibleName("Style")
        for key in STYLES:
            self.style.addItem(themes.LABELS.get(key, key), key)
        self.style_note = hint("")
        self.theme = QComboBox()
        self.theme.setObjectName("AppearanceMode")
        self.theme.setAccessibleName("Mode")
        for name in THEMES:
            self.theme.addItem({"system": "Match Windows"}.get(name, name.capitalize()), name)
        accents = QHBoxLayout()
        self.accent_group = QButtonGroup(self)
        self.accent_buttons: dict[str, QPushButton] = {}
        for name, color in ACCENTS.items():
            button = self._swatch(color, name)
            self.accent_group.addButton(button)
            self.accent_buttons[color] = button
            accents.addWidget(button)
        self.custom_accent = QPushButton("Custom…")
        self.custom_accent.clicked.connect(self._pick_accent)
        accents.addWidget(self.custom_accent)
        accents.addStretch(1)
        self.reduce_transparency = ToggleSwitch("Reduce transparency")
        self.reduce_transparency.setObjectName("AppearanceReduceTransparency")
        self.reduce_transparency.setAccessibleName("Reduce transparency")
        self.reduce_transparency.setToolTip(
            "Solid colours instead of blur and see-through panels")
        style_form.addRow("Style", self.style)
        style_form.addRow("", self.style_note)
        style_form.addRow("Mode", self.theme)
        style_form.addRow("Accent colour", accents)
        style_form.addRow("", self.reduce_transparency)
        if open_wallpaper is not None:
            wallpaper_row = QHBoxLayout()
            self.wallpaper = QLabel()
            self.wallpaper.setProperty("secondary", True)
            change = QPushButton("Change…")
            change.clicked.connect(self._change_wallpaper)
            wallpaper_row.addWidget(self.wallpaper, 1)
            wallpaper_row.addWidget(change)
            style_form.addRow("Wallpaper", wallpaper_row)
        layout.addWidget(style_box)

        anim_box = QGroupBox("Animations")
        anim_form = QFormLayout(anim_box)
        self.animation_preset = QComboBox()
        self.animation_preset.setObjectName("AnimationPreset")
        self.animation_preset.setAccessibleName("Animation style")
        for key, label in ANIMATION_LABELS:
            self.animation_preset.addItem(label, key)
        speed_row = QHBoxLayout()
        self.animation_speed = QSlider(Qt.Orientation.Horizontal)
        self.animation_speed.setObjectName("AnimationSpeed")
        self.animation_speed.setAccessibleName("Animation speed")
        self.animation_speed.setRange(50, 200)
        self.animation_speed.setSingleStep(10)
        self.animation_speed.setPageStep(20)
        self.animation_speed.setValue(100)
        self.speed_label = QLabel("100 %")
        self.speed_label.setMinimumWidth(48)
        self.speed_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        speed_row.addWidget(self.animation_speed, 1)
        speed_row.addWidget(self.speed_label)
        self.reduce_motion = ToggleSwitch("Reduce motion")
        self.reduce_motion.setObjectName("AppearanceReduceMotion")
        self.reduce_motion.setAccessibleName("Reduce motion")
        self.reduce_motion.setToolTip(
            "Turn off all animations (Wisp also follows Windows' Animation effects setting)")
        self.animate_windows = ToggleSwitch("Window & popup transitions")
        self.animate_windows.setObjectName("AnimateWindows")
        self.animate_windows.setAccessibleName("Window and popup transitions")
        self.animate_tabs = ToggleSwitch("Tab indicator & tab glides")
        self.animate_tabs.setObjectName("AnimateTabs")
        self.animate_tabs.setAccessibleName("Tab indicator and tab glides")
        self.animate_lists_charts = ToggleSwitch("Chat rows, smooth scroll & charts")
        self.animate_lists_charts.setObjectName("AnimateListsCharts")
        self.animate_lists_charts.setAccessibleName("Chat rows, smooth scroll and charts")
        self.animate_island_springs = ToggleSwitch("Island spring morphing & hover glow")
        self.animate_island_springs.setObjectName("AnimateIslandSprings")
        self.animate_island_springs.setAccessibleName("Island spring morphing and hover glow")
        anim_form.addRow("Animation style", self.animation_preset)
        anim_form.addRow("Animation speed", speed_row)
        anim_form.addRow("", self.reduce_motion)
        anim_form.addRow("", self.animate_windows)
        anim_form.addRow("", self.animate_tabs)
        anim_form.addRow("", self.animate_lists_charts)
        anim_form.addRow("", self.animate_island_springs)
        anim_form.addRow(hint(
            "Wisp also respects Windows' Animation effects setting. Higher speed percentages "
            "make transitions quicker; lower percentages slow them down."
        ))
        layout.addWidget(anim_box)
        layout.addStretch(1)

        for combo in (self.style, self.theme):
            combo.currentIndexChanged.connect(self._changed)
        self.animation_preset.currentIndexChanged.connect(self._on_preset_changed)
        self.animation_speed.valueChanged.connect(self._on_speed_changed)
        self.reduce_motion.toggled.connect(self._on_reduce_toggled)
        for switch in (self.reduce_transparency, self.animate_windows, self.animate_tabs,
                       self.animate_lists_charts, self.animate_island_springs):
            switch.toggled.connect(self._changed)

    def _swatch(self, color: str, name: str) -> QPushButton:
        button = QPushButton()
        button.setCheckable(True)
        button.setFixedSize(28, 28)
        button.setProperty("depth", "none")
        button.setToolTip(name)
        button.setAccessibleName(f"{name} accent")
        button.setStyleSheet(
            f"QPushButton {{ background: {color}; border-radius: 14px; border: 2px solid "
            f"transparent; }} QPushButton:checked {{ border: 2px solid "
            f"{theme.current().text}; }}")
        button.clicked.connect(lambda _c=False, c=color: self._set_accent(c))
        return button

    def _set_accent(self, color: str) -> None:
        self.accent = QColor(color).name()
        known = self.accent_buttons.get(self.accent)
        self.accent_group.setExclusive(False)
        for button in self.accent_buttons.values():
            button.setChecked(button is known)
        self.accent_group.setExclusive(True)
        self.custom_accent.setText("Custom…" if known else f"Custom {self.accent}")
        self._changed()

    def _pick_accent(self) -> None:
        color = QColorDialog.getColor(QColor(self.accent), self, "Accent colour")
        if color.isValid():
            self._set_accent(color.name())

    def _on_speed_changed(self, value: int) -> None:
        self.speed_label.setText(f"{value} %")
        self._changed()

    def _on_preset_changed(self, *_args) -> None:
        if self._loading:
            return
        preset = self.animation_preset.currentData() or "normal"
        self._loading = True
        self.reduce_motion.setChecked(preset == "off")
        self._loading = False
        self._sync_anim_enabled()
        self._changed()

    def _on_reduce_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        self._loading = True
        if checked:
            self.animation_preset.setCurrentIndex(max(0, self.animation_preset.findData("off")))
        elif self.animation_preset.currentData() == "off":
            self.animation_preset.setCurrentIndex(max(0, self.animation_preset.findData("normal")))
        self._loading = False
        self._sync_anim_enabled()
        self._changed()

    def _sync_anim_enabled(self) -> None:
        active = not self.reduce_motion.isChecked() and self.animation_preset.currentData() != "off"
        for widget in (self.animation_speed, self.speed_label, self.animate_windows,
                       self.animate_tabs, self.animate_lists_charts,
                       self.animate_island_springs):
            widget.setEnabled(active)

    def _sync_style_notes(self) -> None:
        style = self.style.currentData()
        dark_only, fixed = style in themes.DARK_ONLY, style in themes.FIXED_ACCENT
        self.theme.setEnabled(not dark_only)
        for button in [*self.accent_buttons.values(), self.custom_accent]:
            button.setEnabled(not fixed)
        notes = []
        if dark_only:
            notes.append(f"{self.style.currentText()} is dark only.")
        if fixed:
            notes.append(f"{self.style.currentText()} uses its own colours, not the accent.")
        self.style_note.setText(" ".join(notes))
        self.style_note.setVisible(bool(notes))

    def _look(self) -> LoadoutSettings:
        return LoadoutSettings(
            style=self.style.currentData(),
            theme=self.theme.currentData(),
            accent=self.accent,
            reduce_motion=self.reduce_motion.isChecked(),
            reduce_transparency=self.reduce_transparency.isChecked(),
            animation_preset=self.animation_preset.currentData() or "normal",
            animation_speed=self.animation_speed.value(),
            animate_windows=self.animate_windows.isChecked(),
            animate_tabs=self.animate_tabs.isChecked(),
            animate_lists_charts=self.animate_lists_charts.isChecked(),
            animate_island_springs=self.animate_island_springs.isChecked(),
        )

    def _changed(self, *_args) -> None:
        if self._loading:
            return
        self._sync_style_notes()
        self._sync_anim_enabled()
        if self._preview is not None:
            try:
                self._preview(self._look(), self)
            except TypeError:
                self._preview(self._look())

    def sync_look(self, lo: LoadoutSettings) -> None:
        """Mirror appearance/animation changes made on another Settings page without looping."""
        self._loading = True
        self.style.setCurrentIndex(max(0, self.style.findData(lo.style)))
        self.theme.setCurrentIndex(max(0, self.theme.findData(lo.theme)))
        self._set_accent(lo.accent)
        self.reduce_transparency.setChecked(lo.reduce_transparency)
        preset = "off" if lo.reduce_motion else lo.animation_preset
        self.animation_preset.setCurrentIndex(max(0, self.animation_preset.findData(preset)))
        self.animation_speed.setValue(lo.animation_speed)
        self.speed_label.setText(f"{lo.animation_speed} %")
        self.reduce_motion.setChecked(lo.reduce_motion or preset == "off")
        self.animate_windows.setChecked(lo.animate_windows)
        self.animate_tabs.setChecked(lo.animate_tabs)
        self.animate_lists_charts.setChecked(lo.animate_lists_charts)
        self.animate_island_springs.setChecked(lo.animate_island_springs)
        self._loading = False
        self._sync_style_notes()
        self._sync_anim_enabled()

    def load(self, settings: Settings) -> None:
        self.sync_look(settings.loadout)
        self._show_wallpaper()

    def apply(self, settings: Settings) -> None:
        lo = settings.loadout
        lo.style = self.style.currentData()
        lo.theme = self.theme.currentData()
        lo.accent = self.accent
        lo.reduce_transparency = self.reduce_transparency.isChecked()
        lo.animation_preset = self.animation_preset.currentData() or "normal"
        lo.reduce_motion = self.reduce_motion.isChecked() or lo.animation_preset == "off"
        lo.animation_speed = self.animation_speed.value()
        lo.animate_windows = self.animate_windows.isChecked()
        lo.animate_tabs = self.animate_tabs.isChecked()
        lo.animate_lists_charts = self.animate_lists_charts.isChecked()
        lo.animate_island_springs = self.animate_island_springs.isChecked()

    def _change_wallpaper(self) -> None:
        self._open_wallpaper(self)
        self._show_wallpaper()

    def _show_wallpaper(self) -> None:
        if self._open_wallpaper is None:
            return
        from wisp.system import wallpaper

        self.wallpaper.setText(Path(wallpaper.current()).name or "a solid colour")
