"""Dev helper: render Wisp windows offscreen to PNG files for visual review.

Run: .venv\\Scripts\\python spikes\\render_ui.py [--out DIR] [--docs] [--theme STYLE]
     [--mode dark|light] [--reduce-transparency] [name ...]
Images go to spikes/out/ (or DIR). Runs in test mode (wisp.testmode) with a temporary data
folder: made-up to-dos, routines, calendar, files and controls, never this PC's own data, and
nothing on the PC changes. ``--theme``/``--mode`` pick the style (D-063); ``voices`` renders the
six voice states side by side. ``--dpr 1.25`` renders at exactly 125 % display scaling.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("WISP_DATA_DIR", tempfile.mkdtemp(prefix="wisp-render-"))
os.environ.setdefault("WISP_NO_MICA", "1")  # an off-screen grab can't show the desktop material
if "--dpr" in sys.argv:
    # Render at an exact display scaling (1.0 = 100 %) whatever this PC's own scaling is.
    import ctypes

    _target = float(sys.argv[sys.argv.index("--dpr") + 1])
    # Per-monitor-aware first (as Qt will be), otherwise Windows reports a virtualised 96 DPI.
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    _system = ctypes.windll.user32.GetDpiForSystem() / 96
    os.environ["QT_SCALE_FACTOR"] = f"{_target / _system:.4f}"
    del sys.argv[sys.argv.index("--dpr"):sys.argv.index("--dpr") + 2]

from wisp import testmode

testmode.activate(data_dir=Path(os.environ["WISP_DATA_DIR"]))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

OUT = Path(__file__).parent / "out"
DOCS = False
OVERRIDE: tuple[str | None, str | None] = (None, None)
REDUCE_TRANSPARENCY = False


def _wisp(app: QApplication):
    from wisp.app import WispApp
    from wisp.testmode import fixtures

    wisp_app = WispApp(app, background=True, theme_override=OVERRIDE)
    if REDUCE_TRANSPARENCY:
        wisp_app.choose_look(reduce_transparency=True)
    wisp_app.services.scheduler.start()
    fixtures.fill(wisp_app, media=False)
    return wisp_app


def render_settings(app: QApplication) -> None:
    from wisp import paths
    from wisp.ui.settings.dialog import SettingsDialog

    wisp_app = _wisp(app)
    for page in wisp_app.settings_pages():
        dialog = SettingsDialog(wisp_app.settings_store, [page])
        dialog.resize(780, 640)
        dialog.open_page(page.title)
        app.processEvents()
        dialog.grab().save(str(OUT / f"settings_{page.title.lower().replace(' ', '_')}.png"))
        dialog.close()
    print("data dir", paths.data_dir())


def render_console(app: QApplication) -> None:
    from wisp.tools.base import Origin

    wisp_app = _wisp(app)
    console = wisp_app.console
    console.add("user", "Open Spotify and play something chill", True)
    console.add("model", "Opening Spotify now. Want me to search for a lofi playlist?", True)
    console.add("notice", "Microphone muted.", True)
    console.add("user", "yes and turn the volume", False)
    console.resize(560, 520)
    console.show()
    app.processEvents()
    console.grab().save(str(OUT / "console.png"))
    wisp_app.confirmations.create("delete_file", {"path": "C:/x.txt"},
                                  "Move C:\\Users\\me\\report.docx to the Recycle Bin",
                                  Origin.VOICE)
    for _ in range(5):
        app.processEvents()
    wisp_app.confirm_card.grab().save(str(OUT / "confirm_card.png"))
    wisp_app.quit()


def render_circle(app: QApplication) -> None:
    from PySide6.QtCore import QPointF, QRect
    from PySide6.QtGui import QColor, QLinearGradient

    from wisp.ui.bubble import AnswerBubble
    from wisp.ui.overlay import CircleOverlay

    class Screen:
        def geometry(self):
            return QRect(0, 0, 900, 500)

    shot = QPixmap(900, 500)
    painter = QPainter(shot)
    gradient = QLinearGradient(0, 0, 900, 500)
    gradient.setColorAt(0, QColor("#dfe7f5"))
    gradient.setColorAt(1, QColor("#f8f1e4"))
    painter.fillRect(shot.rect(), gradient)
    painter.setPen(QColor("#333"))
    painter.drawText(QRect(380, 210, 300, 60), 0, "Quarterly revenue: 4.2M")
    painter.end()
    overlay = CircleOverlay(Screen(), shot, "#7c5cff")
    import math

    loop = [QPointF(520 + 150 * math.cos(t / 20 * math.tau), 235 + 45 * math.sin(t / 20 * math.tau))
            for t in range(21)]
    overlay.strokes = [loop]
    overlay.resize(900, 500)
    overlay.grab().save(str(OUT / "circle_overlay.png"))
    bubble = AnswerBubble()
    bubble.show_at(QRect(370, 190, 300, 90),
                   "That's the quarterly revenue figure: 4.2 million, up from last quarter.")
    app.processEvents()
    bubble.grab().save(str(OUT / "answer_bubble.png"))


def _pump(app: QApplication, seconds: float) -> None:
    import time

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)


def render_island(app: QApplication) -> None:
    from wisp.system.media import MediaState
    from wisp.testmode.fixtures import SONG

    wisp_app = _wisp(app)
    island = wisp_app.island
    island._poll.stop()  # no full-screen checks against the real desktop
    for widget in (island, island.shadow):  # never on screen: no pointer can hover it
        widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    island.enabled = True
    island.show()
    title, artist, player = SONG
    island.show_media(MediaState(True, title, artist, player, True, 95, 480))
    _pump(app, 0.3)
    island.grab().save(str(OUT / "island_collapsed.png"))
    island.expand()
    for index, (name, _widget) in enumerate(island.panel.tabs):
        island.panel.show_tab(index)
        _pump(app, 2.0 if name in ("Controls", "Files & Share") else 0.4)
        island.grab().save(str(OUT / f"island_{name.lower()}.png"))
    wisp_app.quit()


def render_voices(app: QApplication) -> None:
    """The six voice states, each as the console orb (big) and the island pill, in one strip."""
    from wisp.testmode.controls import STATES
    from wisp.ui import theme
    from wisp.ui.orb import orb_look, paint_orb, state_color

    wisp_app = _wisp(app)
    p = theme.current()
    cell, size = 150, 96
    strip = QPixmap(cell * len(STATES), cell + 30)
    strip.fill(theme.qcolor(theme.solid(p.bg, p.bg)))
    painter = QPainter(strip)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for index, state in enumerate(STATES):
        level = 0.7 if state in ("listening", "speaking") else 0.0
        glow, scale = orb_look(state, 1.0, level, True)
        painter.save()
        painter.translate(index * cell + (cell - size) / 2, 14)
        paint_orb(painter, size, state_color(state, p.accent, p), glow, scale, state, 1.0, level)
        painter.restore()
        painter.setPen(theme.qcolor(p.text))
        painter.setFont(theme.ui_font(theme.BODY))
        painter.drawText(QRectF(index * cell, cell - 10, cell, 30),
                         Qt.AlignmentFlag.AlignCenter, state.capitalize())
    painter.end()
    strip.save(str(OUT / "voice_states.png"))
    wisp_app.quit()


RENDERERS = {"settings": render_settings, "console": render_console, "circle": render_circle,
             "island": render_island, "voices": render_voices}


def main() -> None:
    global OUT, DOCS, OVERRIDE, REDUCE_TRANSPARENCY
    args = sys.argv[1:]
    if "--out" in args:
        index = args.index("--out")
        OUT = Path(args[index + 1])
        del args[index:index + 2]
    if "--docs" in args:
        DOCS = True
        args.remove("--docs")
    if "--reduce-transparency" in args:
        REDUCE_TRANSPARENCY = True
        args.remove("--reduce-transparency")
    from wisp.app import theme_override

    OVERRIDE = theme_override(args)
    for flag in ("--theme", "--mode"):
        if flag in args:
            index = args.index(flag)
            del args[index:index + 2]
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv[:1])
    from wisp.ui import motion

    motion.force(False)  # grab final states, not the first frame of a fade
    names = args or list(RENDERERS)
    for name in names:
        RENDERERS[name](app)
    print("wrote", sorted(p.name for p in OUT.glob("*.png")))


if __name__ == "__main__":
    main()
