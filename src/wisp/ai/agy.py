"""Antigravity CLI (``agy``) backend and local Windows SAPI TTS (D-064).

Replaces direct ``google.genai`` API calls so Wisp works using the user's installed, signed-in
``agy`` CLI without requiring a Gemini API key.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

NO_AGY_MESSAGE = (
    "Antigravity CLI (agy) was not found. Install agy and run 'agy login' "
    "to use voice and AI features."
)
DEFAULT_VOICE_MODEL = "gemini-4-hydrogen-low"
DEFAULT_DICTATION_MODEL = "gemini-4-hydrogen-low"
DEFAULT_TEXT_MODEL = "gemini-4-hydrogen-medium"
ERROR_TEXT_LIMIT = 300

DEFAULT_MODELS: list[tuple[str, str]] = [
    ("gemini-4-hydrogen-low", "Gemini Hydrogen (Low)"),
    ("gemini-4-hydrogen-medium", "Gemini Hydrogen (Medium)"),
    ("gemini-4-hydrogen-high", "Gemini Hydrogen (High)"),
    ("gemini-4-carbon-low", "Gemini Carbon (Low)"),
    ("gemini-4-carbon-medium", "Gemini Carbon (Medium)"),
    ("gemini-4-carbon-high", "Gemini Carbon (High)"),
    ("gemini-4-neon-low", "Gemini Neon (Low)"),
    ("gemini-4-neon-medium", "Gemini Neon (Medium)"),
    ("gemini-4-neon-high", "Gemini Neon (High)"),
    ("claude-sonnet-5-5-low", "Claude Sonnet 5.5 (Low)"),
    ("claude-sonnet-5-5-medium", "Claude Sonnet 5.5 (Medium)"),
    ("claude-opus-5-5-low", "Claude Opus 5.5 (Low)"),
]

# agy is only a model here: Wisp's own tools act on the PC, through the Dispatcher's safety policy
# and confirmation cards. agy's built-in tools must not, whatever text from the screen, a file or
# the web asks for, so every call is sandboxed and its settings deny commands, file writes and URL
# fetches. Reading stays allowed: that is how agy hears and sees the turn's attachments.
# Checked on 2026-12-21 (D-065): with these rules a shell command and a file write are refused,
# while audio attachments still work. Never --dangerously-skip-permissions (it approves every tool,
# and a command can leave the sandbox past every deny rule; Lantern
# docs/audits/2026-12-pre-phase-4.md, L1), never Auto mode (same), and never the sandbox alone: a
# command run under proceed-in-sandbox without the deny rules wrote into the user's home folder.
# "strict" can't be used: it also refuses the attachment reads, and its allow rules are ignored.
AGY_DENY = ("command(*)", "write_file(*)", "read_url(*)")


def agy_settings() -> dict[str, Any]:
    return {
        "agentMode": "",
        "toolPermission": "proceed-in-sandbox",
        "permissions": {"deny": list(AGY_DENY)},
    }


CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
Runner = Callable[..., subprocess.CompletedProcess]


class AgyError(RuntimeError):
    """Structured error raised by the Antigravity CLI backend."""

    def __init__(self, message: str, kind: str = "error") -> None:
        super().__init__(message)
        self.kind = kind  # missing | auth | busy | timeout | error


@dataclass
class AgyResult:
    text: str
    conversation_id: str = ""
    structured_output: Any = None
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    model: str = ""
    duration_s: float = 0.0


def find_agy(explicit: str = "") -> str | None:
    """Locate the ``agy`` executable on PATH or in standard user install folders."""
    if explicit:
        candidate = Path(explicit)
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(explicit)
        if found:
            return found
    found = shutil.which("agy")
    if found:
        return found
    candidates: list[Path] = []
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        candidates.append(Path(local) / "agy" / "bin" / "agy.exe")
    profile = os.environ.get("USERPROFILE", "")
    if profile:
        candidates.append(Path(profile) / ".agy" / "bin" / "agy.exe")
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def is_available() -> bool:
    return find_agy() is not None


def is_busy(exc: BaseException) -> bool:
    return isinstance(exc, AgyError) and exc.kind == "busy"


def describe_error(exc: BaseException, model: str | None = None) -> str:
    """Turn CLI/subprocess/OS errors into a concise user-facing message."""
    if isinstance(exc, AgyError):
        message = str(exc).strip()
        if exc.kind == "missing":
            return message or NO_AGY_MESSAGE
        if exc.kind == "auth":
            return message or "Antigravity CLI needs sign-in. Run 'agy login' in a terminal."
        if exc.kind == "busy":
            target = f" ({model})" if model else ""
            return (f"The Antigravity model{target} is busy or rate-limited right now. "
                    "Try again in a moment.")
        if exc.kind == "timeout":
            return message or "Antigravity CLI didn't answer in time. Try again in a moment."
        return message or "Antigravity CLI returned an error."
    if isinstance(exc, PermissionError):
        return str(exc) or NO_AGY_MESSAGE
    if isinstance(exc, subprocess.TimeoutExpired | TimeoutError):
        return "Antigravity CLI didn't answer in time. Try again in a moment."
    if isinstance(exc, FileNotFoundError):
        return NO_AGY_MESSAGE
    if isinstance(exc, OSError):
        return f"Couldn't run Antigravity CLI: {exc}"
    from wisp.logging_setup import redact

    text = redact(" ".join(str(exc).split()))
    if len(text) > ERROR_TEXT_LIMIT:
        text = text[: ERROR_TEXT_LIMIT - 1].rstrip() + "…"
    return (f"Unexpected error ({type(exc).__name__}): {text}" if text
            else f"Unexpected error: {type(exc).__name__}")


def _classify_failure(stderr: str, stdout: str, returncode: int) -> AgyError:
    raw = f"{stderr}\n{stdout}".strip()
    lower = raw.lower()
    if any(k in lower for k in ("not logged in", "agy login", "sign in", "unauthenticated",
                                "authentication", "unauthorized", "401")):
        return AgyError("Antigravity CLI needs sign-in. Run 'agy login' in a terminal.",
                        kind="auth")
    if any(k in lower for k in ("quota", "rate limit", "too many requests", "429",
                                "503", "overloaded", "high demand", "resource exhausted")):
        return AgyError("The Antigravity model is busy or rate-limited right now.", kind="busy")
    if any(k in lower for k in ("timed out", "timeout", "deadline exceeded")):
        return AgyError("Antigravity CLI didn't answer in time. Try again in a moment.",
                        kind="timeout")
    detail = " ".join((stderr or stdout or f"exit code {returncode}").split())
    if len(detail) > ERROR_TEXT_LIMIT:
        detail = detail[: ERROR_TEXT_LIMIT - 1].rstrip() + "…"
    return AgyError(f"Antigravity CLI error: {detail}", kind="error")


def _parse_json_output(stdout: str) -> dict[str, Any]:
    text = (stdout or "").strip()
    if not text:
        raise AgyError("Antigravity CLI returned no output.", kind="error")
    try:
        data = json.loads(text)
    except ValueError:
        data = None
        for line in reversed(text.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    data = json.loads(line)
                    break
                except ValueError:
                    continue
        if data is None:
            raise AgyError("Antigravity CLI returned unexpected output.", kind="error") from None
    if not isinstance(data, dict):
        raise AgyError("Antigravity CLI returned unexpected JSON output.", kind="error")
    return data


def _default_runner(cmd: list[str], *, cwd: str | None = None,
                    timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def run_prompt(
    prompt: str,
    *,
    model: str = "",
    effort: str = "low",
    add_dirs: list[Path] | None = None,
    conversation_id: str | None = None,
    json_schema: dict | None = None,
    timeout_s: int = 90,
    cwd: Path | None = None,
    runner: Runner | None = None,
) -> AgyResult:
    """Run a single non-interactive ``agy -p`` prompt and return structured metadata."""
    if runner is None:
        agy_bin = find_agy()
        if not agy_bin:
            raise AgyError(NO_AGY_MESSAGE, kind="missing")
        exec_fn = _default_runner
    else:
        agy_bin = "agy"
        exec_fn = runner

    with tempfile.TemporaryDirectory(prefix="wisp-agy-") as work_dir:
        run_cwd = str(cwd) if cwd is not None else work_dir
        settings_path = Path(work_dir) / "agy-settings.json"
        settings_path.write_text(json.dumps(agy_settings()), encoding="utf-8")
        cmd = [
            agy_bin,
            "-p", prompt,
            "--output-format", "json",
            "--disable-slash-commands",
            "--sandbox",
            "--mode", "accept-edits",
            "--settings", str(settings_path),
            "--print-timeout", f"{int(timeout_s)}s",
        ]
        if model:
            cmd.extend(["--model", model])
        if effort:
            cmd.extend(["--effort", effort])
        if conversation_id:
            cmd.extend(["--conversation", conversation_id])
        for directory in add_dirs or []:
            cmd.extend(["--add-dir", str(directory)])
        if json_schema is not None:
            schema_path = Path(work_dir) / "schema.json"
            schema_path.write_text(json.dumps(json_schema), encoding="utf-8")
            cmd.extend(["--json-schema", str(schema_path)])

        try:
            proc = exec_fn(cmd, cwd=run_cwd, timeout=timeout_s + 15)
        except subprocess.TimeoutExpired as exc:
            raise AgyError("Antigravity CLI didn't answer in time. Try again in a moment.",
                           kind="timeout") from exc
        except FileNotFoundError as exc:
            raise AgyError(NO_AGY_MESSAGE, kind="missing") from exc

    if proc.returncode != 0:
        raise _classify_failure(proc.stderr or "", proc.stdout or "", proc.returncode)

    data = _parse_json_output(proc.stdout or "")
    status = str(data.get("status") or "SUCCESS").upper()
    if status != "SUCCESS":
        err = str(data.get("error") or proc.stderr or status)
        raise _classify_failure(err, proc.stdout or "", 1)

    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return AgyResult(
        text=str(data.get("response") or "").strip(),
        conversation_id=str(data.get("conversation_id") or ""),
        structured_output=data.get("structured_output"),
        input_tokens=int(usage.get("input_tokens") or 0),
        output_tokens=int(usage.get("output_tokens") or 0),
        thinking_tokens=int(usage.get("thinking_tokens") or 0),
        model=model,
        duration_s=float(data.get("duration_seconds") or 0.0),
    )


def _parse_models(stdout: str) -> list[tuple[str, str]]:
    models: list[tuple[str, str]] = []
    for raw in (stdout or "").splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("fetching "):
            continue
        if "\t" in line:
            model_id, label = line.split("\t", 1)
            model_id, label = model_id.strip(), label.strip()
        else:
            parts = line.split(None, 1)
            if not parts:
                continue
            model_id = parts[0].strip()
            label = parts[1].strip() if len(parts) > 1 else model_id
        if model_id and " " not in model_id:
            models.append((model_id, label or model_id))
    return models


def list_models(runner: Runner | None = None, timeout_s: float = 15.0) -> list[tuple[str, str]]:
    """Query ``agy models`` for available ``(id, label)`` pairs, falling back to defaults."""
    if runner is None:
        agy_bin = find_agy()
        if not agy_bin:
            return list(DEFAULT_MODELS)
        exec_fn = _default_runner
    else:
        agy_bin = "agy"
        exec_fn = runner
    try:
        proc = exec_fn([agy_bin, "models"], timeout=timeout_s)
    except Exception as exc:
        log.warning("Could not query agy models: %s", exc)
        return list(DEFAULT_MODELS)
    if proc.returncode != 0:
        log.warning("agy models failed (%s): %s", proc.returncode, (proc.stderr or "").strip())
        return list(DEFAULT_MODELS)
    parsed = _parse_models(proc.stdout or "")
    return parsed if parsed else list(DEFAULT_MODELS)


def check_cli(runner: Runner | None = None, timeout_s: float = 15.0) -> tuple[bool, str]:
    """Verify ``agy`` is installed and can list available models."""
    if runner is None:
        agy_bin = find_agy()
        if not agy_bin:
            return False, NO_AGY_MESSAGE
        exec_fn = _default_runner
    else:
        agy_bin = "agy"
        exec_fn = runner
    try:
        proc = exec_fn([agy_bin, "models"], timeout=timeout_s)
    except Exception as exc:
        return False, describe_error(exc)
    if proc.returncode != 0:
        return False, describe_error(_classify_failure(proc.stderr or "", proc.stdout or "",
                                                       proc.returncode))
    models = _parse_models(proc.stdout or "")
    if not models:
        return False, "Antigravity CLI responded, but returned no models."
    return True, f"Antigravity CLI ready ({len(models)} models available)."


# ----- Local Windows SAPI TTS (zero API dependency) ----------------------------------------------
SAPI_FORMAT_22K_16BIT_MONO = 22


def list_sapi_voices() -> list[str]:
    """Return installed Windows SAPI voice descriptions, or [] if unavailable."""
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        return []
    pythoncom.CoInitialize()
    try:
        speaker = win32com.client.Dispatch("SAPI.SpVoice")
        voices = speaker.GetVoices()
        return [str(voices.Item(i).GetDescription()) for i in range(voices.Count)]
    except Exception as exc:
        log.warning("Could not list SAPI voices: %s", exc)
        return []
    finally:
        pythoncom.CoUninitialize()


def synthesize_speech(text: str, voice: str = "") -> tuple[bytes, int]:
    """Render ``text`` to 16-bit mono PCM via local Windows SAPI TTS."""
    clean = (text or "").strip()
    if not clean:
        return b"", 24000
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        log.warning("Local TTS unavailable: pywin32 is not installed")
        return b"", 24000
    pythoncom.CoInitialize()
    temp_dir = tempfile.TemporaryDirectory(prefix="wisp-tts-")
    wav_path = Path(temp_dir.name) / "speech.wav"
    stream = None
    try:
        speaker = win32com.client.Dispatch("SAPI.SpVoice")
        if voice and voice.lower() != "system default":
            target = voice.lower()
            voices = speaker.GetVoices()
            for i in range(voices.Count):
                item = voices.Item(i)
                if target in str(item.GetDescription()).lower():
                    speaker.Voice = item
                    break
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        stream.Format.Type = SAPI_FORMAT_22K_16BIT_MONO
        stream.Open(str(wav_path), 3)  # SSFMCreateForWrite
        speaker.AudioOutputStream = stream
        speaker.Speak(clean)
        stream.Close()
        stream = None
        with wave.open(str(wav_path), "rb") as wav:
            return wav.readframes(wav.getnframes()), wav.getframerate()
    except Exception as exc:
        log.warning("Local Windows SAPI TTS failed: %s", exc)
        return b"", 24000
    finally:
        if stream is not None:
            with contextlib.suppress(Exception):
                stream.Close()
        temp_dir.cleanup()
        pythoncom.CoUninitialize()
