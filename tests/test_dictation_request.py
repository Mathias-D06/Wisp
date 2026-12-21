"""The dictation request sent to Antigravity CLI (``agy``): temp WAV, --add-dir, model, retry."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from wisp.ai import dictation


def test_request_shape_and_cleanup():
    seen: dict = {}

    def runner(cmd, **_kwargs):
        seen["cmd"] = cmd
        add_idx = cmd.index("--add-dir")
        wav_dir = Path(cmd[add_idx + 1])
        seen["wav_dir"] = wav_dir
        wav_files = list(wav_dir.glob("*.wav"))
        assert len(wav_files) == 1
        assert wav_files[0].read_bytes()[:4] == b"RIFF"
        out = json.dumps({"status": "SUCCESS", "response": '"Meet at 10."'})
        return subprocess.CompletedProcess(cmd, 0, out, "")

    text = dictation.transcribe("gemini-4-hydrogen-low", b"\x00\x00" * 8000, "English",
                                runner=runner)
    assert text == "Meet at 10."
    assert "--model" in seen["cmd"] and "gemini-4-hydrogen-low" in seen["cmd"]
    assert not seen["wav_dir"].exists()  # temporary folder cleaned up immediately


def test_retry_once_when_busy():
    calls = 0
    notes: list[str] = []

    def runner(cmd, **_kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return subprocess.CompletedProcess(cmd, 1, "", "503 high demand")
        out = json.dumps({"status": "SUCCESS", "response": "Hello there."})
        return subprocess.CompletedProcess(cmd, 0, out, "")

    text = dictation.transcribe("gemini-4-neon-low", b"\x00\x00" * 8000, "English (UK)",
                                on_busy=notes.append, runner=runner)
    assert text == "Hello there."
    assert calls == 2
    assert len(notes) == 1
