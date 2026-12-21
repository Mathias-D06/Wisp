"""Antigravity CLI (``agy``) backend for Screen Assist (D-052, D-064).

* ``answer``: writes inline JPEG/WAV parts into a temporary folder for the duration of the call,
  runs ``agy -p`` with ``--add-dir`` pointing at that folder, and enforces ``json_schema`` when
  Watch mode requests structured output. Retries once on busy/rate-limited answers, then falls
  back to ``fallback_model`` when configured.
* ``speak``: synthesizes answers locally via Windows SAPI TTS (zero API dependency).
"""

from __future__ import annotations

import io
import json
import logging
import re
import tempfile
import wave
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from wisp.ai import agy, retry

log = logging.getLogger(__name__)


@dataclass
class Part:
    """One piece of a turn: text, a JPEG screenshot or a WAV question."""

    text: str = ""
    jpeg: bytes = b""
    wav: bytes = b""


@dataclass
class Turn:
    role: str  # "user" | "model"
    parts: list[Part] = field(default_factory=list)


@dataclass
class Reply:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""  # the model that answered
    fallback_from: str = ""  # the busy model it stood in for (D-057)


@dataclass
class Speech:
    pcm: bytes  # 16-bit mono
    rate: int = 24000
    input_tokens: int = 0
    output_tokens: int = 0


class AssistModel(Protocol):
    def model_name(self) -> str: ...

    def answer(self, turns: list[Turn], system: str, json_schema: dict | None = None,
               low_resolution: bool = False,
               on_busy: Callable[[str], None] | None = None) -> Reply: ...

    def speak(self, text: str, voice: str) -> Speech: ...


def pcm_from(data: bytes, mime_type: str) -> tuple[bytes, int]:
    """(16-bit mono PCM, sample rate) from TTS output: a WAV file or raw L16 PCM."""
    if data[:4] == b"RIFF":
        with wave.open(io.BytesIO(data), "rb") as wav:
            return wav.readframes(wav.getnframes()), wav.getframerate()
    match = re.search(r"rate=(\d+)", mime_type or "")
    return data, int(match.group(1)) if match else 24000


def _format_turns(turns: list[Turn], temp_dir: Path) -> str:
    sections: list[str] = []
    img_idx = 0
    wav_idx = 0
    for turn in turns:
        role_label = "User" if turn.role == "user" else "Assistant"
        lines: list[str] = []
        for part in turn.parts:
            if part.text:
                lines.append(part.text)
            if part.jpeg:
                img_idx += 1
                path = temp_dir / f"screen_{img_idx}.jpg"
                path.write_bytes(part.jpeg)
                lines.append(f"[Image file: {path} — read this file to inspect the screenshot]")
            if part.wav:
                wav_idx += 1
                path = temp_dir / f"question_{wav_idx}.wav"
                path.write_bytes(part.wav)
                lines.append(f"[Audio file: {path} — read this file to hear the spoken question]")
        if lines:
            sections.append(f"{role_label}:\n" + "\n".join(lines))
    return "\n\n".join(sections)


class AgyAssistModel:
    def __init__(self, model: Callable[[], str],
                 fallback_model: Callable[[], str] = lambda: "",
                 runner: agy.Runner | None = None,
                 tts: Callable[[str, str], tuple[bytes, int]] | None = None) -> None:
        self._model = model
        self._fallback_model = fallback_model
        self._runner = runner
        self._tts = tts

    def model_name(self) -> str:
        return self._model()

    def answer(self, turns: list[Turn], system: str, json_schema: dict | None = None,
               low_resolution: bool = False,
               on_busy: Callable[[str], None] | None = None) -> Reply:
        del low_resolution  # image resolution is controlled by Capturer downscaling
        model = self._model()
        with tempfile.TemporaryDirectory(prefix="wisp-assist-") as temp_name:
            temp_dir = Path(temp_name)
            body = _format_turns(turns, temp_dir)
            prompt = f"{system}\n\n{body}" if system else body
            try:
                return self._run_with_retry(model, prompt, temp_dir, json_schema, on_busy)
            except Exception as exc:
                fallback = self._fallback_model().strip()
                if not agy.is_busy(exc) or not fallback or fallback == model:
                    raise
                log.warning("%s is still busy; asking %s instead", model, fallback)
                if on_busy is not None:
                    on_busy(f"Model is busy; asking {fallback} instead…")
                reply = self._run_once(fallback, prompt, temp_dir, json_schema)
                reply.fallback_from = model
                return reply

    def _run_with_retry(self, model: str, prompt: str, temp_dir: Path,
                        json_schema: dict | None,
                        on_busy: Callable[[str], None] | None) -> Reply:
        try:
            return self._run_once(model, prompt, temp_dir, json_schema)
        except Exception as exc:
            if not agy.is_busy(exc):
                raise
            log.warning("%s is busy; retrying once", model)
            if on_busy is not None:
                on_busy(retry.busy_text(1, 2))
            return self._run_once(model, prompt, temp_dir, json_schema)

    def _run_once(self, model: str, prompt: str, temp_dir: Path,
                  json_schema: dict | None) -> Reply:
        result = agy.run_prompt(
            prompt,
            model=model,
            effort="low",
            add_dirs=[temp_dir],
            json_schema=json_schema,
            timeout_s=90,
            runner=self._runner,
        )
        if json_schema is not None and isinstance(result.structured_output, (dict, list)):
            text = json.dumps(result.structured_output)
        else:
            text = result.text
        return Reply(
            text=text,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens + result.thinking_tokens,
            model=model,
        )

    def speak(self, text: str, voice: str) -> Speech:
        synth = self._tts or agy.synthesize_speech
        pcm, rate = synth(text, voice)
        return Speech(pcm, rate, 0, 0)


GeminiAssistModel = AgyAssistModel
