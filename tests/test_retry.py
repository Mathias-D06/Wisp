"""D-057 / D-064: AgyAssistModel retries once when busy and uses the fallback model if set."""

from __future__ import annotations

import json
import subprocess

import pytest

from wisp.ai import agy
from wisp.assist.client import AgyAssistModel, Part, Turn

TURNS = [Turn("user", [Part(text="What's on screen?")])]


def _ok(cmd, text="Fine now."):
    return subprocess.CompletedProcess(
        cmd, 0, json.dumps({"status": "SUCCESS", "response": text,
                            "usage": {"input_tokens": 20, "output_tokens": 5}}), "")


def _busy(cmd):
    return subprocess.CompletedProcess(cmd, 1, "", "HTTP 503 high demand")


def test_busy_answer_retries_once_then_succeeds():
    asked: list[str] = []
    notes: list[str] = []

    def runner(cmd, **_kwargs):
        model = cmd[cmd.index("--model") + 1]
        asked.append(model)
        return _busy(cmd) if len(asked) == 1 else _ok(cmd, "Fine now.")

    model = AgyAssistModel(lambda: "gemini-4-hydrogen-medium", runner=runner)
    reply = model.answer(TURNS, "system", on_busy=notes.append)
    assert reply.text == "Fine now." and reply.model == "gemini-4-hydrogen-medium"
    assert reply.fallback_from == ""
    assert asked == ["gemini-4-hydrogen-medium", "gemini-4-hydrogen-medium"]
    assert len(notes) == 1


def test_still_busy_raises_and_explains():
    def runner(cmd, **_kwargs):
        return _busy(cmd)

    model = AgyAssistModel(lambda: "gemini-4-hydrogen-medium", runner=runner)
    with pytest.raises(agy.AgyError) as raised:
        model.answer(TURNS, "system")
    msg = agy.describe_error(raised.value, "gemini-4-hydrogen-medium")
    assert "busy" in msg.lower()


def test_fallback_model_answers_after_retries_fail():
    asked: list[str] = []
    notes: list[str] = []

    def runner(cmd, **_kwargs):
        model = cmd[cmd.index("--model") + 1]
        asked.append(model)
        if model == "gemini-4-hydrogen-medium":
            return _busy(cmd)
        return _ok(cmd, "From fallback.")

    model = AgyAssistModel(
        lambda: "gemini-4-hydrogen-medium",
        fallback_model=lambda: "gemini-4-carbon-low",
        runner=runner,
    )
    reply = model.answer(TURNS, "system", on_busy=notes.append)
    assert asked == [
        "gemini-4-hydrogen-medium",
        "gemini-4-hydrogen-medium",
        "gemini-4-carbon-low",
    ]
    assert (reply.text, reply.model, reply.fallback_from) == (
        "From fallback.", "gemini-4-carbon-low", "gemini-4-hydrogen-medium")
    assert "gemini-4-carbon-low" in notes[-1]
