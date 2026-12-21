"""``--test-mode`` (D-063): Wisp with nothing real behind it, for UI tests and screenshots.

* **Data:** a throwaway folder (``%TEMP%\\wisp-test-mode``, wiped by ``--fresh``) with made-up
  to-dos, routines, memories, clipboard items, stats, a calendar and files; its own single-instance
  mutex, so it runs beside the real Wisp; logs in its ``logs`` folder.
* **Off:** the keyboard hook (no hotkeys), the microphone (never opened), Antigravity CLI (calls
  refuse to start), the media watcher and clipboard monitor
  (they would show this PC's music and clipboard), routines firing, and the start-with-Windows
  Run value.
* **Blocked and logged:** opening files, folders, links and apps; changing volume, brightness,
  Wi-Fi, Bluetooth, Night light, dark mode or the wallpaper; lock, sleep, restart, shut down.
* **Test controls:** a window with one button per voice state, an audio level, the styles and
  their switches, and shortcuts to each window (``controls.py``).

Never imported unless the flag is given, except by tests and the screenshot script.
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)
ACTIVE = False
MUTEX_NAME = "WispAssistantTestModeMutex"  # not the real app's (single_instance.MUTEX_NAME)
DATA_DIR = Path(tempfile.gettempdir()) / "wisp-test-mode"


def blocked(what: str, detail: object = "") -> None:
    log.info("Test mode blocked %s %s", what, detail)


def activate(fresh: bool = False, data_dir: Path | None = None) -> Path:
    """Point Wisp at the test data folder and switch every real side effect off. Call before
    the app is built."""
    global ACTIVE
    folder = data_dir or DATA_DIR
    if fresh and folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    os.environ["WISP_DATA_DIR"] = str(folder)
    ACTIVE = True
    _patch()
    return folder


def _patch() -> None:
    import webbrowser

    from wisp import startup
    from wisp.ai import agy
    from wisp.audio.capture import MicCapture
    from wisp.hotkeys.manager import HotkeyManager
    from wisp.system import clipboard_monitor, controls, media, power, radios, wallpaper
    from wisp.winapi import files

    os.startfile = lambda target, *a, **k: blocked("opening", target)
    webbrowser.open = lambda url, *a, **k: blocked("opening the link", url) or True
    files.open_path = lambda path: blocked("opening", path)
    files.reveal = lambda path: blocked("showing in Explorer", path)

    def no_agy(*_args, **_kwargs):
        raise PermissionError("Test mode: no agy CLI calls")

    agy.run_prompt = no_agy
    agy.list_models = lambda *a, **k: list(agy.DEFAULT_MODELS)
    agy.check_cli = lambda *a, **k: (True, "Test mode: agy CLI mocked.")
    agy.is_available = lambda: True
    MicCapture._open_stream = lambda self: blocked("opening the microphone")
    MicCapture.warm_up = lambda self: None
    HotkeyManager.start = lambda self: blocked("installing the keyboard hook")
    media.MediaWatcher.start = lambda self: None
    clipboard_monitor.ClipboardMonitor.capture = lambda self: None
    startup.is_enabled = lambda: False
    startup.set_enabled = lambda enabled, command=None: blocked("start with Windows", enabled)
    wallpaper.current = lambda: ""
    wallpaper.set_wallpaper = lambda path: blocked("setting the wallpaper", path)

    state = {"volume": 42, "muted": False, "brightness": 70, "dark": True, "night": False,
             "wifi": True, "bluetooth": False}

    def setter(key):
        def set_value(value, *_args):
            blocked(f"changing {key} to", value)
            state[key] = value
            return value
        return set_value

    controls.volume = lambda: (state["volume"], state["muted"])
    controls.set_volume = setter("volume")
    controls.set_mute = setter("muted")
    controls.output_devices = lambda: [controls.OutputDevice("test", "Speakers (test mode)", True)]
    controls.set_default_output = lambda device_id: blocked("changing the output device")
    controls.brightness = lambda: state["brightness"]
    controls.set_brightness = setter("brightness")
    controls.dark_mode = lambda: state["dark"]
    controls.set_dark_mode = setter("dark")
    controls.night_light = lambda: state["night"]
    controls.set_night_light = setter("night")

    async def radio_states():
        return {"wifi": state["wifi"], "bluetooth": state["bluetooth"]}

    async def set_radio(name, enabled):
        blocked(f"turning {name}", "on" if enabled else "off")
        state[name] = enabled
        return "ok"

    radios.states = radio_states
    radios.set_state = set_radio
    for name in ("lock", "sleep", "restart", "shutdown"):
        setattr(power, name, lambda _n=name: blocked(_n))

    import wisp.app

    def no_routine(self, task) -> tuple[bool, str]:
        blocked("running the routine", task.title)
        return False, "Test mode: routines don't run"

    wisp.app.WispApp._execute_task = no_routine


def install_ui(app) -> None:
    """After the QApplication exists: links opened through Qt are blocked too."""
    from PySide6.QtCore import QObject, Slot
    from PySide6.QtGui import QDesktopServices

    class _Links(QObject):
        @Slot("QUrl")
        def open(self, url) -> None:
            blocked("opening the link", url.toString())

    install_ui.links = _Links(app)
    for scheme in ("http", "https", "file", "mailto", "ms-settings"):
        QDesktopServices.setUrlHandler(scheme, install_ui.links, "open")
