"""Tests for AgySessionManager (D-064): text, audio, image, tool calls, resumption, drop."""

from __future__ import annotations

import asyncio
import json
import subprocess
from types import SimpleNamespace

from tests.fakes import QUIET_CHUNK, SPEECH_CHUNK, DirectUi, until
from wisp.live.agy_session import AgySessionManager
from wisp.live.session import LiveCallbacks, LiveState
from wisp.settings import Settings
from wisp.stores.action_log import ActionLog
from wisp.tools.base import Tool, obj, string
from wisp.tools.confirm import ConfirmationManager
from wisp.tools.dispatcher import Dispatcher
from wisp.tools.registry import ToolRegistry
from wisp.tools.safety import SafetyPolicy, TaintTracker


class Recorder:
    def __init__(self):
        self.states: list[tuple[LiveState, str]] = []
        self.user_final: list[str] = []
        self.model_final: list[str] = []
        self.tools: list[tuple[str, str]] = []
        self.dropped: list[str] = []
        self.audio: list[bytes] = []
        self.interrupts = 0
        self.done = 0

    def callbacks(self) -> LiveCallbacks:
        return LiveCallbacks(
            state=lambda s, d: self.states.append((s, d)),
            user_final=self.user_final.append,
            model_text=lambda t, f: self.model_final.append(t) if f else None,
            model_audio=self.audio.append,
            interrupted=lambda: setattr(self, "interrupts", self.interrupts + 1),
            turn_complete=lambda: setattr(self, "done", self.done + 1),
            tool_activity=lambda n, st: self.tools.append((n, st)),
            turn_dropped=self.dropped.append,
        )


def _make_dispatcher(db, opened: list[str], loop):
    registry = ToolRegistry()
    registry.register(Tool("open_app", "Open app", obj({"name": string("n")}, ["name"]),
                           lambda _c, a: (opened.append(a["name"]), {"ok": True})[1], "apps"))
    dispatcher = Dispatcher(
        registry,
        SafetyPolicy(Settings, TaintTracker(lambda: 5)),
        ConfirmationManager(),
        ActionLog(db),
        None,
        SimpleNamespace(ui=DirectUi()),
    )
    dispatcher.bind_loop(loop)
    return dispatcher


async def test_text_turn_executes_tool_and_replies_with_resumption(db):
    opened: list[str] = []
    rec = Recorder()
    calls: list[list[str]] = []

    def runner(cmd, **_kwargs):
        calls.append(cmd)
        if len(calls) == 1:
            payload = {
                "conversation_id": "conv-1",
                "status": "SUCCESS",
                "structured_output": {
                    "user_transcript": "",
                    "reply": "",
                    "tool_calls": [{"name": "open_app", "args": {"name": "Notepad"}}],
                },
            }
        else:
            assert "--conversation" in cmd and "conv-1" in cmd
            payload = {
                "conversation_id": "conv-1",
                "status": "SUCCESS",
                "structured_output": {
                    "user_transcript": "",
                    "reply": "Opened Notepad.",
                    "tool_calls": [],
                },
            }
        return subprocess.CompletedProcess(cmd, 0, json.dumps(payload), "")

    loop = asyncio.get_running_loop()
    dispatcher = _make_dispatcher(db, opened, loop)
    mgr = AgySessionManager(
        loop,
        has_cli=lambda: True,
        model=lambda: "gemini-4-hydrogen-low",
        prompt_factory=lambda: "SYSTEM",
        dispatcher=dispatcher,
        callbacks=rec.callbacks(),
        runner=runner,
        speak_replies=lambda: True,
        tts=lambda _t, _v: (b"\x01\x00" * 100, 22050),
    )
    try:
        mgr.send_text("Open Notepad")
        await until(lambda: rec.done == 1)
        assert opened == ["Notepad"]
        assert rec.model_final == ["Opened Notepad."]
        assert rec.tools == [("open_app", "start"), ("open_app", "end")]
        assert rec.audio == [b"\x01\x00" * 100]
    finally:
        mgr.disconnect()
        dispatcher.shutdown()


async def test_audio_short_and_silent_turns_are_dropped(db):
    rec = Recorder()
    loop = asyncio.get_running_loop()
    dispatcher = _make_dispatcher(db, [], loop)
    mgr = AgySessionManager(
        loop,
        has_cli=lambda: True,
        prompt_factory=lambda: "SYSTEM",
        dispatcher=dispatcher,
        callbacks=rec.callbacks(),
        runner=lambda cmd, **_: (_ for _ in ()).throw(AssertionError("should not run")),
    )
    try:
        mgr.begin_turn()
        mgr.push_audio(QUIET_CHUNK * 15)
        mgr.end_turn()
        await until(lambda: len(rec.dropped) == 1)
        assert rec.dropped[0] == "silent"
        mgr.begin_turn()
        mgr.push_audio(SPEECH_CHUNK)
        mgr.end_turn()
        await until(lambda: len(rec.dropped) == 2)
        assert rec.dropped[1] == "short"
    finally:
        mgr.disconnect()
        dispatcher.shutdown()


async def test_missing_cli_sets_no_key_state(db):
    rec = Recorder()
    loop = asyncio.get_running_loop()
    dispatcher = _make_dispatcher(db, [], loop)
    mgr = AgySessionManager(
        loop,
        has_cli=lambda: False,
        prompt_factory=lambda: "SYSTEM",
        dispatcher=dispatcher,
        callbacks=rec.callbacks(),
    )
    try:
        mgr.send_text("hello")
        await until(lambda: rec.states and rec.states[-1][0] == LiveState.NO_KEY)
    finally:
        mgr.disconnect()
        dispatcher.shutdown()
