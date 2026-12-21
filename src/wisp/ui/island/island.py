"""The island (D-045): one black, Dynamic Island-style surface at the top centre of the screen
that morphs to show what Wisp is doing: idle pill, live activities (listening, thinking, speaking,
dictation, music, countdown), a split when two run at once, banners for events, and the expanded
panel with the conversation and the tabs.

Window: a fixed transparent canvas big enough for the largest state (the native window is never
resized), frameless, always on top, a tool window (no taskbar button, no Alt+Tab entry), shown
without activating and WS_EX_NOACTIVATE (clicking it never takes focus; the text boxes take it on
purpose when clicked). The shape is painted with QPainter and its input region follows the shape
(QWindow.setMask), so clicks beside it reach the app underneath. The soft shadow lives in a
separate click-through window behind it.

Motion: width, height and the split circle are springs (spring.py) driven by one frame timer
that runs only while something moves; the corner radius follows the height (a capsule while
compact). Content fades and scales between states. With motion off, the shape jumps and the
content crossfades.
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QActionGroup,
    QColor,
    QCursor,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QAbstractSpinBox, QApplication, QLineEdit, QMenu, QTextEdit, QWidget

from wisp.ui import motion, theme
from wisp.ui.island import content, geometry
from wisp.ui.island.common import Chip
from wisp.ui.island.machine import IslandStateMachine, Presentation
from wisp.ui.island.panel import ExpandedPanel, island_stylesheet
from wisp.ui.island.reveal import Dwell, hot_zone, in_zone
from wisp.ui.island.spring import SpringSet
from wisp.ui.theme import ISLAND
from wisp.ui.themes import surface
from wisp.ui.themes.surface import draw_nine_slice, paint_shadows, shadow_extent, shadow_tile
from wisp.ui.widgets import IconButton
from wisp.winapi import fullscreen
from wisp.winapi import windows as win

log = logging.getLogger(__name__)

FLAGS = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
         | Qt.WindowType.WindowStaysOnTopHint)
EDITABLE = (QLineEdit, QTextEdit, QAbstractSpinBox)
COMPACT = ("idle", "activity")
VK_LBUTTON, VK_RBUTTON = 0x01, 0x02
SWIPE_PX = 18
SHADOW_OFFSET = 6
MOVING_KINDS = ("listening", "speaking", "dictation", "thinking")


def ease_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1.0 - (1.0 - t) ** 3


@dataclass
class Layer:
    """One state's content while it fades in or out."""

    p: Presentation
    start: float  # when the fade-in starts (monotonic seconds)
    in_ms: float
    scale_from: float  # incoming content grows from this scale (1.0: no scaling)
    end: float | None = None  # when the fade-out started
    out_ms: float = ISLAND.content_out_ms
    snapshot: QPixmap | None = None  # the expanded panel while the shape morphs
    rows: list[QRect] = field(default_factory=list)

    def alpha(self, now: float, delay_ms: float = 0.0) -> float:
        a = ease_out((now - self.start) * 1000 / self.in_ms - delay_ms / self.in_ms)
        if self.end is not None:
            a *= 1.0 - ease_out((now - self.end) * 1000 / max(1.0, self.out_ms))
        return a

    def scale(self, now: float) -> float:
        grown = self.scale_from + (1.0 - self.scale_from) * ease_out(
            (now - self.start) * 1000 / self.in_ms)
        if self.end is None:
            return grown
        shrink = ease_out((now - self.end) * 1000 / max(1.0, self.out_ms))
        return grown - (1.0 - ISLAND.content_scale) * shrink

    def finished(self, now: float) -> bool:
        return self.end is not None and (now - self.end) * 1000 >= self.out_ms

    def entering(self, now: float) -> bool:
        stagger = ISLAND.row_stagger_ms * max(0, len(self.rows) - 1)
        return (now - self.start) * 1000 < self.in_ms + stagger

# ----- the shadow --------------------------------------------------------------------------------
class ShadowLayer(QWidget):
    """The island's shadow, in its own window that never takes input (WS_EX_TRANSPARENT via
    Qt::WindowTransparentForInput), so it can't catch clicks meant for the app underneath.
    Classic draws one soft drop shadow; a style can set its own list (``Tokens.island_shadow``:
    paired soft shadows, a hard offset block)."""

    def __init__(self, size) -> None:
        super().__init__(None, FLAGS | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Wisp Island shadow")
        self.setFixedSize(size)
        self.rect_ = QRectF()
        self.strength = 0.0
        self._tile = shadow_tile(ISLAND.expanded_radius, ISLAND.shadow_blur, ISLAND.shadow_alpha)

    def outer(self, rect: QRectF) -> QRectF:
        shadows = theme.current_tokens().island_shadow
        if shadows:
            e = shadow_extent(shadows)
            return rect.adjusted(-e, -e, e, e)
        e = 2 * ISLAND.shadow_blur
        return rect.adjusted(-e, -e + SHADOW_OFFSET, e, e + SHADOW_OFFSET)

    def set_shape(self, rect: QRectF, strength: float) -> None:
        strength = round(strength, 3)
        if rect == self.rect_ and strength == self.strength:
            return
        dirty = self.outer(self.rect_).united(self.outer(rect))
        self.rect_, self.strength = QRectF(rect), strength
        self.update(dirty.toAlignedRect().adjusted(-2, -2, 2, 2))

    def paintEvent(self, _event) -> None:
        if self.strength <= 0 or self.rect_.isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(self.strength)
        shadows = theme.current_tokens().island_shadow
        if shadows:
            paint_shadows(painter, self.rect_, geometry.corner_radius(self.rect_.height()),
                          shadows, tile_radius=ISLAND.expanded_radius)
        else:
            draw_nine_slice(painter, self.outer(self.rect_), self._tile)
        painter.end()


# ----- the island --------------------------------------------------------------------------------
class Island(QWidget):
    settings_requested = Signal(str)
    console_requested = Signal()
    quit_requested = Signal()
    files_dropped = Signal(list)  # paths dropped on the island: they go on the shelf (D-051)
    watch_stop_requested = Signal()  # a click on the "Watching" activity's right half (D-052)
    discreet_toggled = Signal(bool)  # the menu's "Discreet mode" (D-053)
    position_changed = Signal(str)  # user picked a position from the context menu (D-064)
    drop_tab = "Files & Share"
    EDGE_MARGIN = 12

    def __init__(self, voice, accent: str, has_key, media_command, tabs: list,
                 machine: IslandStateMachine | None = None, meter=None):
        super().__init__(None, FLAGS)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setProperty(theme.DARK_SURFACE_PROPERTY, True)
        self.setWindowTitle("Wisp Island")
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setAcceptDrops(True)
        self.voice = voice
        self.has_key = has_key
        self.media_command = media_command
        self.meter = meter
        self.machine = machine or IslandStateMachine()
        self.enabled = True
        self.monitor_mode = "primary"
        self.position = "top-right"  # avoids Dynamic Edge at top-centre (D-064)
        self.top_offset = 56
        self.discreet = None  # a DiscreetLook while Discreet mode is on (D-053)
        self._screen = None
        self.setFixedSize(*geometry.canvas_size())
        self.springs = SpringSet(w=ISLAND.idle[0], h=ISLAND.idle[1], split=0.0, gap=0.0,
                                 lift=0.0, vis=1.0, hover_t=0.0)
        self.presentation = self.machine.presentation
        self.look = content.Look(theme.palette_for(self))
        self.look.muted = bool(voice.mic.muted)
        self._layers = [Layer(self.presentation, start=-1.0, in_ms=1.0, scale_from=1.0)]
        self._main, self._circle = self._rects()
        self._mask_key = None
        self._hover = False
        self._press: QPointF | None = None
        self._previous_foreground = 0
        self._level_source = None  # dictation / Circle to Ask level callable
        self._voice_state, self._voice_level = "idle", 0.0
        self._art_key = b""
        self._sampled: dict[str, float] = {}
        self.clock = time.monotonic  # injectable: tests and the recorder step time
        self.wall = time.time  # wall-clock time for countdowns
        self._last_tick = self.clock()
        self._screen_hooked = False
        self._pulse_until = 0.0

        expanded_main = self._expanded_main()
        self.panel = ExpandedPanel(voice, accent, has_key, media_command, tabs, parent=self)
        self.panel.setGeometry(expanded_main.toAlignedRect())
        self.panel.setVisible(False)
        self.panel.settings_requested.connect(self.settings_requested)
        self.panel.console_requested.connect(self.console_requested)
        for child in self.panel.findChildren(QWidget):
            if isinstance(child, EDITABLE):
                child.installEventFilter(self)
        self.shadow = ShadowLayer(self.size())

        self._frame = QTimer(self)
        self._frame.setTimerType(Qt.TimerType.PreciseTimer)
        self._frame.timeout.connect(self._tick)
        self._hold = QTimer(self, singleShot=True, interval=ISLAND.hover_hold_ms)
        self._hold.timeout.connect(self.expand)
        self._leave = QTimer(self, singleShot=True, interval=ISLAND.collapse_delay_ms)
        self._leave.timeout.connect(self._maybe_collapse)
        self._deadline = QTimer(self, singleShot=True)
        self._deadline.timeout.connect(self.machine.update)
        self._poll = QTimer(self, interval=ISLAND.fullscreen_poll_ms)
        self._poll.timeout.connect(self._poll_environment)
        self._outside = QTimer(self, interval=50)
        self._reveal = QTimer(self, interval=ISLAND.reveal_poll_ms)  # only while slid away
        self._reveal.timeout.connect(self._poll_reveal)
        self._dwell = Dwell()
        self._outside.timeout.connect(self._check_outside_click)

        voice.visual.connect(self._on_visual)
        voice.transcript.connect(self._on_transcript)
        voice.message.connect(self._on_message)
        self.machine.subscribe(self._on_presentation)
        self.machine.subscribe_deadline(self._schedule_deadline)
        theme.signals.changed.connect(self.restyle)
        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda _s: self.place())
        app.screenRemoved.connect(lambda _s: self.place())
        app.primaryScreenChanged.connect(lambda _s: self.place())
        self.restyle()
        self.place()

    # ----- appearance --------------------------------------------------------------------------
    def restyle(self, _palette=None) -> None:
        p = theme.palette_for(self)
        self.look.palette = p
        self.panel.setStyleSheet(theme.stylesheet(p) + island_stylesheet(p))
        self.panel.chat.restyle()
        for button in self.panel.findChildren(IconButton):
            button.refresh()  # icons tinted for the island's dark surface
        for chip in self.panel.findChildren(Chip):
            chip._tint()
        self.update()

    def set_accent(self, accent: str) -> None:
        self.panel.set_accent(accent)
        self.restyle()

    def update_key_prompt(self) -> None:
        self.panel.update_key_prompt()
        self.update()

    def configure(self, monitor: str, hide_when_idle: bool = True, hide_after_s: int = 6,
                  keep_for_music: bool = True, position: str = "top-right",
                  top_offset: int = 56) -> None:
        from wisp.settings import ISLAND_POSITIONS

        self.monitor_mode = monitor if monitor in ("primary", "cursor") else "primary"
        new_pos = position if position in ISLAND_POSITIONS else "top-right"
        moved = (new_pos != self.position or top_offset != self.top_offset)
        self.position = new_pos
        self.top_offset = max(0, min(240, int(top_offset)))
        self.machine.set_autohide(hide_when_idle, hide_after_s * 1000, keep_for_music)
        self.place(animate=moved and self.isVisible())

    def set_enabled(self, enabled: bool) -> None:
        """Settings → General → Show the Island."""
        self.enabled = enabled
        if enabled:
            self._poll.start()
            self._poll_environment()
        else:
            self._poll.stop()
        self._apply_visibility()

    def away_done(self) -> bool:
        """Slid away and settled: nothing left on screen."""
        return self.presentation.mode == "away" and self.springs.settled

    def _apply_visibility(self) -> None:
        """Shown unless switched off, behind a full-screen app, or slid away. While slid away
        the window is hidden, so nothing at the top of the screen is blocked, and the reveal
        zone is polled instead."""
        visible = self.enabled and self.presentation.mode != "hidden" and not self.away_done()
        if visible and not self.isVisible():
            if self.monitor_mode == "cursor":
                self.place()
            self.show()
            win.set_no_activate(int(self.winId()))
            self._sync_mask(force=True)
            self._sync_shadow()
            self._wake()
        elif not visible and self.isVisible():
            if self.machine.expanded:
                self.machine.collapse()
            self.hide()
            self.shadow.hide()
            self._frame.stop()
        watching = self.enabled and self.away_done()
        if watching and not self._reveal.isActive():
            self._dwell.reset()
            self._reveal.start()
        elif not watching:
            self._reveal.stop()

    def _poll_reveal(self) -> None:
        """~30 Hz while slid away: has the pointer rested in the edge zone?"""
        pos = QCursor.pos()
        screen = (QGuiApplication.screenAt(pos) if self.monitor_mode == "cursor"
                  else QGuiApplication.primaryScreen())
        if screen is None:
            inside = False
        elif self.discreet is not None:
            width = geometry.discreet_size(self.discreet.style)[0]
            centre = self.x() + round(self._main.center().x()) if screen is self._screen else None
            inside = in_zone(pos, hot_zone(screen.geometry(), centre_x=centre,
                                           shape_width=width,
                                           position=self._effective_position()))
        else:
            centre = self.x() + round(self._main.center().x()) if screen is self._screen else None
            inside = in_zone(pos, hot_zone(screen.geometry(), centre_x=centre,
                                           position=self._effective_position()))
        if self._dwell.update(inside, self.clock()):
            self._dwell.reset()
            self.machine.reveal()

    # ----- placement ---------------------------------------------------------------------------
    def _effective_position(self) -> str:
        if self.discreet is not None:
            return "top-centre"
        return self.position

    def _target_screen(self):
        if self.monitor_mode == "cursor":
            screen = QGuiApplication.screenAt(QCursor.pos())
            if screen is not None:
                return screen
        return QGuiApplication.primaryScreen()

    def place(self, animate: bool = False) -> None:
        """Place the island canvas cleanly at the configured position (avoiding Dynamic Edge)."""
        screen = self._target_screen()
        if screen is None:
            return
        self._screen = screen
        full, work = screen.geometry(), screen.availableGeometry()
        pos_mode = self._effective_position()
        align, v_align = geometry.position_axes(pos_mode)
        if align == "right":
            x = work.x() + work.width() - self.width() - self.EDGE_MARGIN + ISLAND.shadow_margin
        elif align == "left":
            x = work.x() + self.EDGE_MARGIN - ISLAND.shadow_margin
        else:
            x = full.x() + (full.width() - self.width()) // 2
        if v_align == "bottom":
            y = work.y() + work.height() - self.height()
        elif pos_mode == "top-centre-offset":
            y = work.y() + self.top_offset
        else:
            y = work.y()
        corner = self._discreet_corner()
        self._main, self._circle = self._rects()
        if corner is not None:
            width = geometry.discreet_size(self.discreet.style)[0]
            margin = ISLAND.discreet_corner_margin
            centre = (full.x() + margin + width / 2 if corner == "top-left"
                      else full.x() + full.width() - margin - width / 2)
            x = round(centre - self.width() / 2)
        handle = self.windowHandle()
        if handle is not None and handle.screen() is not screen:
            handle.setScreen(screen)
        self.panel.setGeometry(self._expanded_main().toAlignedRect())
        target = QPoint(x, y)
        if animate and self._moving() and self.isVisible() and self.pos() != target:
            motion.animate(self, b"pos", self.pos(), target, motion.NORMAL_MS,
                           easing=motion.EASING_SMOOTH)
            motion.animate(self.shadow, b"pos", self.shadow.pos(), target, motion.NORMAL_MS,
                           easing=motion.EASING_SMOOTH)
        else:
            self.move(target)
            self.shadow.move(target)
        self._mask_key = None
        if self.isVisible():
            self._sync_mask()
        self.update()

    def _discreet_corner(self) -> str | None:
        """Discreet mode in a corner, while compact (the open panel and banners use the
        configured position, where there's room)."""
        look = self.discreet
        if look is None or look.position == "top-centre":
            return None
        if self.presentation.mode in ("expanded", "banner"):
            return None
        return look.position

    # ----- geometry ----------------------------------------------------------------------------
    def _rects(self) -> tuple[QRectF, QRectF | None]:
        s = self.springs
        align, v_align = geometry.position_axes(self._effective_position())
        return geometry.shape_rects(self.width(), ISLAND.top, s["w"], s["h"], s["split"],
                                    s["gap"], s["lift"], align=align, v_align=v_align,
                                    canvas_height=self.height())

    def _expanded_main(self) -> QRectF:
        align, v_align = geometry.position_axes(self._effective_position())
        return geometry.shape_rects(self.width(), ISLAND.top, *ISLAND.expanded,
                                    align=align, v_align=v_align,
                                    canvas_height=self.height())[0]

    def shape_bounds(self) -> QRectF:
        main, circle = self._main, self._circle
        return main.united(circle) if circle is not None else QRectF(main)

    def _cursor_inside(self) -> bool:
        local = QPointF(self.mapFromGlobal(QCursor.pos()))
        return geometry.input_region(self._main, self._circle).contains(local.toPoint())

    def _retarget(self) -> None:
        p = self.presentation
        target = geometry.target_for(p, hover=self._hover and p.mode in COMPACT,
                                     discreet=self.discreet.style if self.discreet else None)
        animate = self._moving() and self.isVisible()
        self.springs.retarget(animate, w=target.width, h=target.height, split=target.split,
                              gap=target.gap, lift=target.lift, vis=target.visible,
                              hover_t=1.0 if self._hover else 0.0)
        if not animate:
            self._main, self._circle = self._rects()
        self._wake()

    # ----- state -------------------------------------------------------------------------------
    def _on_presentation(self, p: Presentation) -> None:
        old, self.presentation = self.presentation, p
        if "hidden" in (p.mode, old.mode) or "away" in (p.mode, old.mode):
            self._apply_visibility()
        if old.content_key != p.content_key:
            self._transition(old, p)
        else:
            for layer in self._layers:
                if layer.end is None:
                    layer.p = p  # same content, newer text
        if old.mode == "expanded" and p.mode != "expanded":
            self._give_back_focus()
            self._outside.stop()
        if p.mode == "expanded" and old.mode != "expanded":
            self.panel.refresh_current()
        wide = ("expanded", "banner")
        if self.discreet is not None and (old.mode in wide) != (p.mode in wide):
            self.place()  # a corner while compact, the top centre while open
        self._retarget()
        self.update()

    def _transition(self, old: Presentation, new: Presentation) -> None:
        now = self.clock()
        moving = self._moving() and self.isVisible()
        leaving_panel = old.mode == "expanded"
        snapshot = self._grab_panel() if leaving_panel and self.panel.isVisible() else None
        if leaving_panel:
            self.panel.setVisible(False)
        for layer in self._layers:
            if layer.end is None:
                layer.end = now
                layer.out_ms = ISLAND.content_out_ms if moving else 0.0
                if snapshot is not None and layer.p.mode == "expanded":
                    layer.snapshot = snapshot
        layer = Layer(new,
                      start=now + (ISLAND.content_delay_ms / 1000 if moving else 0.0),
                      in_ms=ISLAND.content_in_ms if moving else ISLAND.crossfade_ms,
                      scale_from=ISLAND.content_scale if moving else 1.0)
        if new.mode == "expanded":
            layer.snapshot = self._grab_panel()
            layer.rows = self.panel.rows()
        self._layers.append(layer)

    def _grab_panel(self) -> QPixmap:
        self.panel.ensurePolished()
        if self.panel.layout() is not None:
            self.panel.layout().activate()
        return self.panel.grab()

    def _schedule_deadline(self) -> None:
        deadline = self.machine.next_deadline()
        if deadline is None:
            self._deadline.stop()
            return
        self._deadline.start(max(0, int((deadline - self.machine.clock()) * 1000) + 5))

    # ----- reports -----------------------------------------------------------------------------
    def _on_visual(self, state: str, level: float, text: str) -> None:
        self._voice_state, self._voice_level = state, level
        self.look.orb_state = state
        self.look.muted = bool(self.voice.mic.muted)
        self.machine.set_voice(state, text)
        self._wake()

    def _on_transcript(self, role: str, text: str, final: bool, _turn: int = 0) -> None:
        if role == "model":
            self.look.reply = text
        elif role == "user" and not final:
            self.look.reply = ""

    def _on_message(self, text: str) -> None:
        """Voice notices become banners (the transcript has them too). Errors always do; other
        notices only when the conversation isn't on screen and no turn is in progress (a hint
        such as "click Talk again to send" would be stale by the time a queued banner showed)."""
        if self.voice.live_state == "error":
            self.machine.post("Voice problem", text, "error", "danger", action=self.voice.retry)
            return
        main = self.presentation.main
        if self.presentation.mode == "expanded" or (main is not None and main.tier == "voice"):
            return
        self.machine.post(text, "", "info", "accent", action=lambda: self.open_tab("Chat"))

    def show_media(self, state) -> None:
        self.panel.show_media(state)
        art = getattr(state, "art", b"") if state is not None else b""
        if art != self._art_key:
            self._art_key = art
            pixmap = QPixmap()
            self.look.art = pixmap if art and pixmap.loadFromData(art) else None
        self.machine.set_music(state)

    def set_level_source(self, source) -> None:
        """The level shown by a dictation/Circle to Ask activity (a callable, or None)."""
        self._level_source = source
        self._wake()

    def notify(self, title: str, message: str) -> None:
        icon, tone, tab = banner_style(title)
        if self.discreet is not None and icon != "warning":
            self.pulse()  # Discreet mode: only errors (and confirmations) open up (D-053)
            return
        line = message.strip().splitlines()[0] if message.strip() else ""
        action = (lambda: self.open_tab(tab)) if tab else None
        self.machine.post(title, line, icon, tone, action=action)

    # ----- user actions ------------------------------------------------------------------------
    def expand(self) -> None:
        self._hold.stop()
        if self.presentation.mode != "hidden":
            self.machine.expand()

    def collapse(self) -> None:
        self._leave.stop()
        self.machine.collapse()

    def toggle(self) -> None:
        if self.machine.expanded:
            self.collapse()
        else:
            self.expand()

    def escape(self) -> None:
        """Esc (from the keyboard hook or a key press): collapse, or dismiss a banner."""
        if self.machine.expanded:
            self.collapse()
        elif self.presentation.mode == "banner":
            self.machine.dismiss()

    def open_tab(self, name: str) -> None:
        self.panel.open_tab(name)
        self.expand()

    def _maybe_collapse(self) -> None:
        if not self.machine.expanded or self._cursor_inside():
            return
        if QApplication.activePopupWidget() is not None or QApplication.activeModalWidget():
            self._leave.start()
            return
        focus = QApplication.focusWidget()
        if (isinstance(focus, QLineEdit) and self.isAncestorOf(focus) and focus.text()
                and self.isActiveWindow()):
            self._leave.start()  # don't throw away something being typed
            return
        self.collapse()

    def _check_outside_click(self) -> None:
        """While expanded, a click anywhere outside the island collapses it (the click itself
        goes to the app underneath)."""
        if not self.machine.expanded:
            self._outside.stop()
            return
        if self._cursor_inside() or QApplication.activePopupWidget() is not None:
            return
        if win.button_down(VK_LBUTTON) or win.button_down(VK_RBUTTON):
            self.collapse()

    def _take_focus(self) -> None:
        hwnd = int(self.winId())
        current = win.foreground_hwnd()
        if current != hwnd:
            self._previous_foreground = current
            win.set_foreground(hwnd)

    def _give_back_focus(self) -> None:
        previous, self._previous_foreground = self._previous_foreground, 0
        if previous and win.foreground_hwnd() == int(self.winId()):
            win.set_foreground(previous)

    def _set_hover(self, hovered: bool) -> None:
        if hovered == self._hover:
            return
        self._hover = hovered
        self.look.hover = hovered
        self.machine.set_hover(hovered)
        self._retarget()

    # ----- Qt events ---------------------------------------------------------------------------
    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(watched, EDITABLE):
            self._take_focus()  # the one time the island takes focus: a click into a text box
        return False

    def enterEvent(self, event) -> None:
        self._leave.stop()
        self._outside.stop()
        self._set_hover(True)
        if self.presentation.mode in COMPACT:
            self._hold.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hold.stop()
        self._set_hover(False)
        if self.machine.expanded:
            self._leave.start()
            self._outside.start()
        super().leaveEvent(event)

    # ----- files dropped on the island go on the shelf (D-051) ---------------------------------
    @staticmethod
    def _local_files(event) -> list[Path]:
        mime = event.mimeData()
        if not mime.hasUrls():
            return []
        return [Path(url.toLocalFile()) for url in mime.urls() if url.isLocalFile()]

    def dragEnterEvent(self, event) -> None:
        if not self._local_files(event):
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self._leave.stop()
        self._set_hover(True)  # no enter/leave events during a drag: hold it open ourselves
        if not self.machine.expanded:
            self.open_tab(self.drop_tab)

    def dragMoveEvent(self, event) -> None:
        if self._local_files(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._set_hover(False)
        if self.machine.expanded:
            self._leave.start()
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        paths = self._local_files(event)
        if not paths:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.files_dropped.emit(paths)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position()
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        if (self._press is not None and self.presentation.mode == "banner"
                and self._press.y() - event.position().y() > SWIPE_PX):
            self._press = None
            self.machine.dismiss()  # swipe up
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        press, self._press = self._press, None
        if (event.button() == Qt.MouseButton.LeftButton and press is not None
                and (event.position() - press).manhattanLength() <= SWIPE_PX):
            self._click(event.position())
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        event.accept()  # one action per double-click (the press already acted)

    def _click(self, pos: QPointF) -> None:
        p = self.presentation
        main = self._main
        self._hold.stop()
        if p.mode == "banner" and p.banner is not None:
            action = p.banner.action
            self.machine.dismiss()
            if action is not None:
                action()
        elif p.mode == "activity" and p.main is not None and p.main.kind == "music" \
                and pos.x() > main.center().x():
            self.media_command("play_pause")  # compact music: play/pause without expanding
        elif p.mode == "activity" and p.main is not None and p.main.kind == "watching" \
                and pos.x() > main.center().x():
            self.watch_stop_requested.emit()  # one click stops Watch mode
        elif (p.mode in ("idle", "activity") and pos.x() < main.left() + main.height()
              and (p.main is None or p.main.tier == "voice")):
            self.voice.toggle_talk()  # the orb: click to talk, as everywhere in Wisp
        elif p.mode in COMPACT:
            self.expand()

    def wheelEvent(self, event) -> None:
        dy = event.angleDelta().y()
        if dy < 0 and not self.machine.expanded:
            self.expand()  # scroll down
        elif dy > 0:
            if self.presentation.mode == "banner":
                self.machine.dismiss()
            elif self.machine.expanded and self.panel.header.geometry().contains(
                    event.position().toPoint()):
                self.collapse()  # scroll up on the island itself (not inside a list)
        event.accept()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.escape()
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:
        menu = self.context_menu()
        menu.exec(event.globalPos())

    def context_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.addAction("Settings…", lambda: self.settings_requested.emit(""))
        mute = menu.addAction("Mute microphone")
        mute.setCheckable(True)
        mute.setChecked(bool(self.voice.mic.muted))
        mute.toggled.connect(self.voice.set_muted)
        menu.addAction("Open in window", self.console_requested.emit)
        discreet = menu.addAction("Discreet mode")
        discreet.setCheckable(True)
        discreet.setChecked(self.discreet is not None)
        discreet.toggled.connect(self.discreet_toggled.emit)
        pos_menu = menu.addMenu("Position")
        pos_group = QActionGroup(pos_menu)
        pos_group.setExclusive(True)
        for key, label in (
            ("top-right", "Top right"),
            ("top-left", "Top left"),
            ("bottom-centre", "Bottom centre"),
            ("top-centre-offset", "Below top centre"),
            ("top-centre", "Top centre"),
        ):
            action = pos_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.position == key)
            action.triggered.connect(lambda _c=False, k=key: self.position_changed.emit(k))
            pos_group.addAction(action)
        menu.addSeparator()
        menu.addAction("Quit Wisp", self.quit_requested.emit)
        return menu

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.WindowDeactivate and self.machine.expanded:
            self._leave.start()  # typed into the island, then clicked elsewhere
        return super().event(event)

    def showEvent(self, event) -> None:
        win.set_no_activate(int(self.winId()))
        handle = self.windowHandle()
        if handle is not None and not self._screen_hooked:
            handle.screenChanged.connect(self._on_screen_changed)
            self._screen_hooked = True
        self._sync_mask(force=True)
        super().showEvent(event)

    def _on_screen_changed(self, _screen) -> None:
        self._mask_key = None  # new device pixel ratio: rebuild the input region
        self._sync_mask()
        self.update()

    # ----- the frame loop ----------------------------------------------------------------------
    def _wake(self) -> None:
        if self.isVisible() and not self._frame.isActive():
            self._last_tick = self.clock()
            self._frame.start(0)

    def _tick(self) -> None:
        now = self.clock()
        dt = min(0.05, max(0.0, now - self._last_tick))
        self._last_tick = now
        before = self.shape_bounds()
        self.springs.step(dt)
        self._main, self._circle = self._rects()
        self._sample_levels(now)
        self._layers = [layer for layer in self._layers if not layer.finished(now)]
        self._expire_countdown()
        self._sync_panel(now)
        self._sync_mask()
        self._sync_shadow()
        if self.away_done():
            self._apply_visibility()  # slid out of view: hide the window
            return
        if self._hover and not self._cursor_inside() and not self.springs.settled:
            self._set_hover(False)  # the shape shrank away from under a still pointer
        dirty = before.united(self.shape_bounds()).toAlignedRect().adjusted(-3, -3, 3, 3)
        self.update(dirty)
        self._schedule(now)

    def _schedule(self, now: float) -> None:
        interval = self.frame_interval(now)
        if interval is None:
            self._frame.stop()
        elif self._frame.interval() != interval or not self._frame.isActive():
            self._frame.start(interval)

    def frame_interval(self, now: float) -> int | None:
        """How soon the next frame is needed (ms), or None: stop the timer (nothing moves)."""
        if not self.isVisible():
            return None
        if not self.springs.settled or any(
                layer.end is not None or layer.entering(now) for layer in self._layers):
            return 16
        p = self.presentation
        if p.mode == "expanded":
            return None  # the live panel paints itself
        if now < self._pulse_until:
            return 33  # Discreet mode's pulse
        kinds = {a.kind for a in (p.main, p.secondary) if a is not None}
        moving = self._moving()
        if moving and kinds & set(MOVING_KINDS):
            return 33
        if moving and "music" in kinds:
            return ISLAND.meter_frame_ms
        if kinds & {"countdown", "sharing", "watching"} and not self.discreet:
            return 250  # the clock ticks
        if moving and p.mode == "idle":
            return ISLAND.idle_frame_ms  # the orb's slow glow
        return None

    def _sample_levels(self, now: float) -> None:
        def due(name: str, every_ms: float) -> bool:
            if (now - self._sampled.get(name, 0.0)) * 1000 < every_ms:
                return False
            self._sampled[name] = now
            return True

        kinds = {a.kind for a in (self.presentation.main, self.presentation.secondary)
                 if a is not None}
        if "listening" in kinds and due("mic", 33):
            self.look.mic.push(min(1.0, self._voice_level * 1.6))
        if "speaking" in kinds and due("output", 33):
            self.look.output.push(min(1.0, self._voice_level * 1.6))
        if "dictation" in kinds and self._level_source is not None and due("dictation", 33):
            try:
                self.look.dictation.push(min(1.0, float(self._level_source()) * 1.6))
            except Exception:
                self._level_source = None
        if "music" in kinds and self.meter is not None and motion.enabled() \
                and due("media", ISLAND.meter_frame_ms):
            self.look.media.push(min(1.0, self.meter.peak() * 1.3))
        self.look.now, self.look.wall = now, self.wall()
        self.look.moving = motion.enabled()

    def _expire_countdown(self) -> None:
        main = self.presentation.main
        for activity in (main, self.presentation.secondary):
            if activity is not None and activity.kind == "countdown" \
                    and isinstance(activity.data, (int, float)) and activity.data <= self.wall():
                self.machine.set_countdown(None)  # due: the reminder banner takes over
                return

    def _sync_panel(self, now: float) -> None:
        """Show the live panel once the expanded shape has settled and its content is in."""
        if self.presentation.mode != "expanded":
            return
        incoming = next((layer for layer in self._layers if layer.end is None), None)
        ready = self.springs.settled and incoming is not None and not incoming.entering(now)
        if ready and not self.panel.isVisible():
            self.panel.setVisible(True)
            self.panel.raise_()

    def _sync_mask(self, force: bool = False) -> None:
        handle = self.windowHandle()
        if handle is None:
            return
        main, circle = self._main, self._circle
        key = tuple(round(v * 2) for v in (main.x(), main.y(), main.width(), main.height())) + (
            tuple(round(v * 2) for v in (circle.x(), circle.width())) if circle else ())
        if key == self._mask_key and not force:
            return
        self._mask_key = key
        grow = (ISLAND.discreet_hit_margin if self.discreet is not None
                and self.presentation.mode in COMPACT else geometry.AA_MARGIN)
        handle.setMask(geometry.input_region(main, circle, grow=grow))

    def _sync_shadow(self) -> None:
        main = self._main
        visible = max(0.0, min(1.0, self.springs["vis"]))
        strength = max(0.0, min(1.0, (main.height() - 44) / 140)) * visible
        want = strength > 0 and self.isVisible()
        if want and not self.shadow.isVisible():
            self.shadow.move(self.pos())
            self.shadow.show()
            win.place_below(int(self.shadow.winId()), int(self.winId()))
        elif not want and self.shadow.isVisible():
            self.shadow.hide()
        self.shadow.set_shape(main, strength)

    def _poll_environment(self) -> None:
        """Once a second: hide behind full-screen apps, follow the cursor's monitor when idle."""
        try:
            hidden = fullscreen.fullscreen_over(int(self.winId()))
        except Exception as exc:
            log.info("Full-screen check failed: %s", type(exc).__name__)
            hidden = False
        if hidden != self.machine.hidden:
            self.machine.set_hidden(hidden)
        if (self.monitor_mode == "cursor" and not hidden and not self._hover
                and self.presentation.mode == "idle"):
            screen = QGuiApplication.screenAt(QCursor.pos())
            if screen is not None and screen is not self._screen:
                self.place()

    # ----- painting ----------------------------------------------------------------------------
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.paint_island(painter, self.clock())
        painter.end()

    def paint_island(self, painter: QPainter, now: float) -> None:
        self.look.now, self.look.wall, self.look.moving = now, self.wall(), self._moving()
        main, circle = self._main, self._circle
        visible = max(0.0, min(1.0, self.springs["vis"]))  # fades while sliding away
        if visible <= 0.0:
            return
        if self.discreet is not None and self.presentation.mode in (*COMPACT, "away"):
            self._paint_discreet(painter, main, visible, now)
            return
        radius = geometry.corner_radius(main.height())
        path = QPainterPath()
        path.addRoundedRect(main, radius, radius)
        if circle is not None:
            path.addEllipse(circle)
        painter.setOpacity(visible)
        t = theme.current_tokens()
        painter.fillPath(path, theme.qcolor(t.island_fill))
        hover_t = max(0.0, min(1.0, self.springs["hover_t"]))
        if not surface.paint_island_glass(painter, main, radius, t, circle=circle, hover_t=hover_t):
            self._paint_highlight(painter, main, radius, circle)
        if t.island_border:
            painter.setPen(QPen(theme.qcolor(t.island_border), max(1, t.border)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        painter.setOpacity(1.0)
        if self.panel.isVisible():
            return  # the live panel draws the content
        painter.save()
        painter.setClipPath(path)
        for layer in self._layers:
            alpha = layer.alpha(now)
            if alpha <= 0.01 and not layer.rows:
                continue
            painter.save()
            if layer.p.mode == "expanded":
                anchor = QPointF(main.center().x(), main.top())
            else:
                anchor = main.center()
            scale = layer.scale(now)
            if scale != 1.0:
                painter.translate(anchor)
                painter.scale(scale, scale)
                painter.translate(-anchor)
            if layer.p.mode == "expanded":
                self._paint_panel_snapshot(painter, layer, now, main, visible)
            else:
                painter.setOpacity(alpha * visible)
                height = geometry.target_for(layer.p).height
                rect = QRectF(main.left(), main.top(), main.width(), min(main.height(), height))
                content.paint_compact(painter, rect, circle, layer.p, self.look)
            painter.restore()
        painter.restore()

    def _paint_discreet(self, painter: QPainter, main: QRectF, visible: float,
                        now: float) -> None:
        """Discreet mode (D-053): a neutral grey line or dot at the chosen opacity; no glow,
        no accent, no waveform. Voice activity and a notification (the pulse) make it a little
        brighter. The phone link and Watch mode stay visible as a small coloured dot."""
        look = self.discreet
        p = self.presentation
        alpha = look.opacity
        if p.main is not None and p.main.tier == "voice":
            alpha = min(1.0, alpha + 0.3)
        if now < self._pulse_until:
            phase = 1 - (self._pulse_until - now) / (ISLAND.discreet_pulse_ms / 1000)
            alpha = min(1.0, alpha + 0.45 * math.sin(math.pi * max(0.0, min(1.0, phase))))
        radius = geometry.corner_radius(main.height())
        color = QColor(theme.DISCREET_GREY)
        color.setAlphaF(alpha * visible)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(main, radius, radius)
        live = {a.kind: a for a in (p.main, p.secondary) if a is not None}
        indicator = live.get("watching") or live.get("sharing")
        if indicator is not None:  # never hidden: Wisp is looking, or serving files
            tone = content.tone_color(indicator.tone, self.look.palette)
            tone.setAlphaF(visible)
            size = max(6.0, main.height() + 2)
            dot = QRectF(main.right() + 4, main.center().y() - size / 2, size, size)
            if look.style == "dot":
                dot = main.adjusted(-1, -1, 1, 1)
            painter.setBrush(tone)
            painter.drawEllipse(dot)

    def card_anchor(self) -> QPoint:
        """Where Discreet mode's card goes: under (or above, when bottom-anchored) the island."""
        height = (geometry.discreet_size(self.discreet.style)[1] if self.discreet
                  else ISLAND.idle[1])
        _, v_align = geometry.position_axes(self._effective_position())
        cx = self.x() + round(self._main.center().x())
        if v_align == "bottom":
            return QPoint(cx, self.y() + round(self._main.top()) - 10)
        return QPoint(cx, self.y() + ISLAND.top + height + 10)

    def pulse(self) -> None:
        """A notification in Discreet mode: the line or dot brightens briefly."""
        self._pulse_until = self.clock() + ISLAND.discreet_pulse_ms / 1000
        self._wake()

    def set_discreet(self, look) -> None:
        """Discreet mode on (a DiscreetLook) or off (None); off restores the normal island."""
        if look == self.discreet:
            return
        self.discreet = look
        self._pulse_until = 0.0
        self.machine.set_calm(look is not None)
        self.place()
        self._retarget()
        self._mask_key = None
        self._sync_mask(force=True)
        self.update()

    def _moving(self) -> bool:
        """Animated shapes and live content, unless Reduce motion or Discreet mode."""
        return motion.enabled("island_springs") and self.discreet is None

    def _paint_highlight(self, painter: QPainter, main: QRectF, radius: float,
                         circle: QRectF | None) -> None:
        """A very subtle 1 px inner highlight, brightest along the top edge and boosted on hover."""
        base_alpha = theme.current_tokens().island_highlight
        if base_alpha <= 0:
            return
        hover_t = max(0.0, min(1.0, self.springs["hover_t"]))
        alpha = min(255, round(base_alpha + hover_t * 36))
        light = QColor(theme.current_tokens().island.text)
        gradient = QLinearGradient(0, main.top(), 0, main.top() + min(main.height(), 48))
        light.setAlpha(alpha)
        gradient.setColorAt(0.0, light)
        light.setAlpha(0)
        gradient.setColorAt(1.0, light)
        pen = QPen(gradient, 1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        inner = main.adjusted(0.5, 0.5, -0.5, -0.5)
        painter.drawRoundedRect(inner, max(0.0, radius - 0.5), max(0.0, radius - 0.5))
        if circle is not None and circle.width() > 4:
            painter.drawEllipse(circle.adjusted(0.5, 0.5, -0.5, -0.5))

    def _paint_panel_snapshot(self, painter: QPainter, layer: Layer, now: float,
                              main: QRectF, visible: float = 1.0) -> None:
        pixmap = layer.snapshot
        if pixmap is None or pixmap.isNull():
            return
        final = self._expanded_main()
        origin = QPointF(self.panel.geometry().topLeft()) + QPointF(
            main.center().x() - final.center().x(), main.top() - final.top())
        ratio = pixmap.devicePixelRatio()
        bands = layer.rows or [QRect(0, 0, self.panel.width(), self.panel.height())]
        moving = self._moving()
        for index, band in enumerate(bands):
            alpha = layer.alpha(now, ISLAND.row_stagger_ms * index)
            if alpha <= 0.01:
                continue
            slide = (1.0 - alpha) * 8.0 if moving else 0.0
            painter.setOpacity(alpha * visible)
            target = QRectF(band).translated(origin.x(), origin.y() + slide)
            source = QRectF(band.x() * ratio, band.y() * ratio, band.width() * ratio,
                            band.height() * ratio)
            painter.drawPixmap(target, pixmap, source)


def banner_style(title: str) -> tuple[str, str, str | None]:
    """Icon, tone and the tab a click opens, for Wisp's notifications."""
    lowered = title.lower()
    if lowered.startswith("reminder"):
        return "calendar", "warning", "Today"
    if lowered.startswith("routine done"):
        return "check", "success", "Today"
    if any(word in lowered for word in ("problem", "missed", "unavailable", "could not",
                                        "failed", "didn't hear")):
        # Screen Assist's whole message stays in the Screen tab (a banner shows one line)
        return "warning", "warning", "Screen" if lowered.startswith("screen assist") else None
    return "info", "accent", None
