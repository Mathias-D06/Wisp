"""Unit tests for the Antigravity CLI (``agy``) backend (D-064)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from wisp.ai import agy


def test_find_agy_checks_explicit_path(tmp_path):
    fake = tmp_path / "agy.exe"
    fake.write_bytes(b"")
    assert agy.find_agy(str(fake)) == str(fake)
    assert agy.find_agy(str(tmp_path / "missing.exe")) in (None, agy.find_agy())


def test_parse_models_and_list_models():
    def runner(cmd, **_kwargs):
        assert cmd == ["agy", "models"]
        out = ("Fetching available models...\n"
               "gemini-4-hydrogen-low\tGemini Hydrogen (Low)\n"
               "gemini-4-neon-high\tGemini Neon (High)\n")
        return subprocess.CompletedProcess(cmd, 0, out, "")

    models = agy.list_models(runner=runner)
    assert models == [
        ("gemini-4-hydrogen-low", "Gemini Hydrogen (Low)"),
        ("gemini-4-neon-high", "Gemini Neon (High)"),
    ]


def test_list_models_falls_back_on_error():
    def runner(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "boom")

    assert agy.list_models(runner=runner) == agy.DEFAULT_MODELS


def test_check_cli_reports_ready_and_failures():
    def ok_runner(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 0, "gemini-4-hydrogen-low\tHydrogen\n", "")

    ok, msg = agy.check_cli(runner=ok_runner)
    assert ok and "1 models" in msg

    def auth_runner(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "Please run agy login")

    ok, msg = agy.check_cli(runner=auth_runner)
    assert not ok and "agy login" in msg


def test_run_prompt_passes_flags_schema_and_parses_json(tmp_path):
    captured: dict = {}

    def runner(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["cwd"] = kwargs.get("cwd")
        schema_idx = cmd.index("--json-schema")
        schema_path = Path(cmd[schema_idx + 1])
        captured["schema"] = json.loads(schema_path.read_text(encoding="utf-8"))
        settings_path = Path(cmd[cmd.index("--settings") + 1])
        captured["settings"] = json.loads(settings_path.read_text(encoding="utf-8"))
        out = json.dumps({
            "conversation_id": "conv-123",
            "status": "SUCCESS",
            "response": '{"reply":"Hi"}',
            "structured_output": {"reply": "Hi"},
            "duration_seconds": 1.25,
            "usage": {"input_tokens": 100, "output_tokens": 10, "thinking_tokens": 5},
        })
        return subprocess.CompletedProcess(cmd, 0, out, "")

    schema = {"type": "object", "properties": {"reply": {"type": "string"}}, "required": ["reply"]}
    result = agy.run_prompt(
        "Say hi",
        model="gemini-4-hydrogen-low",
        effort="low",
        add_dirs=[tmp_path],
        conversation_id="prev-id",
        json_schema=schema,
        timeout_s=30,
        runner=runner,
    )
    cmd = captured["cmd"]
    assert "-p" in cmd and "Say hi" in cmd
    assert "--model" in cmd and "gemini-4-hydrogen-low" in cmd
    assert "--conversation" in cmd and "prev-id" in cmd
    assert "--add-dir" in cmd and str(tmp_path) in cmd
    assert "--disable-slash-commands" in cmd
    # Sandboxed with agy's own commands, writes and fetches denied (D-065); no skip-permissions,
    # no Auto mode.
    assert "--dangerously-skip-permissions" not in cmd
    assert "--sandbox" in cmd
    assert cmd[cmd.index("--mode") + 1] == "accept-edits"
    assert captured["settings"] == {
        "agentMode": "", "toolPermission": "proceed-in-sandbox",
        "permissions": {"deny": ["command(*)", "write_file(*)", "read_url(*)"]}}
    assert captured["schema"] == schema
    assert result.conversation_id == "conv-123"
    assert result.structured_output == {"reply": "Hi"}
    assert (result.input_tokens, result.output_tokens, result.thinking_tokens) == (100, 10, 5)


def test_run_prompt_classifies_busy_and_auth_errors():
    def busy_runner(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "HTTP 503 high demand")

    with pytest.raises(agy.AgyError) as busy_exc:
        agy.run_prompt("hi", runner=busy_runner)
    assert agy.is_busy(busy_exc.value)
    assert "busy" in agy.describe_error(busy_exc.value, "m").lower()

    def auth_runner(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "unauthenticated: sign in required")

    with pytest.raises(agy.AgyError) as auth_exc:
        agy.run_prompt("hi", runner=auth_runner)
    assert auth_exc.value.kind == "auth"
    assert "agy login" in agy.describe_error(auth_exc.value)


def test_run_prompt_handles_noise_before_json():
    def runner(cmd, **_kwargs):
        out = 'Starting turn...\n{"status":"SUCCESS","response":"clean answer"}\n'
        return subprocess.CompletedProcess(cmd, 0, out, "")

    assert agy.run_prompt("hi", runner=runner).text == "clean answer"


def test_synthesize_speech_empty_text_short_circuits():
    assert agy.synthesize_speech("   ") == (b"", 24000)
