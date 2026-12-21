"""Antigravity CLI (``agy``) session manager (D-064).

Provides the same thread-safe interface as ``LiveSessionManager`` so ``VoiceController``,
``CircleController``, ``ConsoleWindow``, ``Island`` and ``Dispatcher`` keep working unchanged
without any Gemini Live API connection or API key.
"""

from __future__ import annotations

import asyncio
import json
import logging
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from wisp.ai import agy
from wisp.ai.dictation import pcm_to_wav
from wisp.audio.convert import has_speech
from wisp.audio.mic_check import is_dead_silence
from wisp.live.session import MIN_TURN_AUDIO_BYTES, LiveCallbacks, LiveState
from wisp.tools.base import Origin

log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 5
ALWAYS_SILENCE_S = 1.2
MAX_ALWAYS_AUDIO_BYTES = 32000 * 20

TURN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "user_transcript": {"type": "string"},
        "reply": {"type": "string"},
        "tool_calls": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "args": {"type": "object"},
                },
                "required": ["name", "args"],
            },
        },
    },
    "required": ["reply"],
}


def _parse_turn_output(result: agy.AgyResult) -> tuple[str, str, list[dict[str, Any]]]:
    data = result.structured_output
    if not isinstance(data, dict):
        try:
            parsed = json.loads(result.text)
            if isinstance(parsed, dict):
                data = parsed
        except ValueError:
            data = None
    if isinstance(data, dict):
        transcript = str(data.get("user_transcript") or "").strip()
        reply = str(data.get("reply") or "").strip()
        raw_calls = data.get("tool_calls") or []
        calls = [
            {"name": str(c.get("name") or ""), "args": c.get("args") or {}}
            for c in raw_calls
            if isinstance(c, dict) and c.get("name")
        ]
        return transcript, reply, calls
    return "", result.text.strip(), []


class AgySessionManager:
    """Turn-based voice/chat session backed by ``agy -p`` with conversation resumption."""

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        *,
        has_cli: Callable[[], bool] = agy.is_available,
        model: Callable[[], str] = lambda: agy.DEFAULT_VOICE_MODEL,
        prompt_factory: Callable[[], str],
        dispatcher,
        callbacks: LiveCallbacks,
        idle_timeout_s: Callable[[], float] = lambda: 300.0,
        always_listening: Callable[[], bool] = lambda: False,
        voice_name: Callable[[], str] = lambda: "",
        speak_replies: Callable[[], bool] = lambda: False,
        runner: agy.Runner | None = None,
        tts: Callable[[str, str], tuple[bytes, int]] | None = None,
        resample: Callable[[bytes, int], bytes] | None = None,
        debug_audio=None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._loop = loop
        self._has_cli = has_cli
        self._model = model
        self._prompt_factory = prompt_factory
        self._dispatcher = dispatcher
        self._cb = callbacks
        self._idle_timeout_s = idle_timeout_s
        self._always_listening = always_listening
        self._voice_name = voice_name
        self._speak_replies = speak_replies
        self._runner = runner
        self._tts = tts
        self._resample = resample
        self._debug_audio = debug_audio
        self._clock = clock

        self.state = LiveState.IDLE
        self.state_detail = ""
        self._conversation_id: str | None = None
        self._last_activity = clock()
        self._turn_active = False
        self._turn_pending: list[bytes] = []
        self._turn_heard = False
        self._turn_image: bytes | None = None
        self._display_turn = 0
        self._generation = 0
        self._tool_call_seq = 0
        self._active_task: asyncio.Task | None = None
        self._always_buffer: list[bytes] = []
        self._always_speaking = False
        self._always_last_voice = 0.0
        self._reconnect_on_next = False
        self._queue: list[asyncio.Task] = []

    # ----- thread-safe API -------------------------------------------------------------------
    def _call(self, fn: Callable[..., Any], *args: Any) -> None:
        self._loop.call_soon_threadsafe(fn, *args)

    def connect(self) -> None:
        self._call(self._ensure_ready)

    def begin_turn(self) -> None:
        self._call(self._begin_turn)

    def push_audio(self, pcm: bytes) -> None:
        self._call(self._push_audio, pcm)

    def end_turn(self) -> None:
        self._call(self._end_turn)

    def cancel_turn(self) -> None:
        self._call(self._cancel_turn)

    def send_text(self, text: str) -> None:
        self._call(self._send_text, text)

    def send_image(self, jpeg: bytes) -> None:
        self._call(self._send_image, jpeg)

    def audio_stream_end(self) -> None:
        self._call(self._flush_always)

    def request_reconnect(self) -> None:
        self._call(self._request_reconnect)

    def disconnect(self) -> None:
        self._call(self._stop)

    @property
    def turn_active(self) -> bool:
        return self._turn_active

    def has_key(self) -> bool:
        return bool(self._has_cli())

    # ----- loop internals --------------------------------------------------------------------
    def _set_state(self, state: LiveState, detail: str) -> None:
        if state != self.state or detail != self.state_detail:
            self.state, self.state_detail = state, detail
            log.info("agy session state %s: %s", state.value, detail)
            self._cb.state(state, detail)

    def _touch(self) -> None:
        now = self._clock()
        if self._conversation_id and now - self._last_activity > self._idle_timeout_s():
            log.info("agy session idle timeout reached; starting fresh conversation")
            self._conversation_id = None
        self._last_activity = now

    def _ensure_ready(self) -> bool:
        if not self._has_cli():
            self._set_state(LiveState.NO_KEY, agy.NO_AGY_MESSAGE)
            return False
        if self._reconnect_on_next:
            self._conversation_id = None
            self._reconnect_on_next = False
        self._touch()
        self._set_state(LiveState.READY, "Ready (agy)")
        return True

    def _request_reconnect(self) -> None:
        self._reconnect_on_next = True
        self._conversation_id = None

    def _stop(self) -> None:
        self._generation += 1
        self._turn_active = False
        self._turn_pending = []
        self._turn_image = None
        self._always_buffer = []
        self._always_speaking = False
        self._conversation_id = None
        if self._active_task is not None and not self._active_task.done():
            self._active_task.cancel()
        self._set_state(LiveState.IDLE, "Disconnected")

    def _begin_turn(self) -> None:
        if not self._ensure_ready():
            return
        self._generation += 1
        self._cb.interrupted()
        self._turn_active = True
        self._turn_pending = []
        self._turn_heard = False
        self._turn_image = None

    def _push_audio(self, pcm: bytes) -> None:
        if self._turn_active:
            self._turn_pending.append(pcm)
            if not self._turn_heard and pcm:
                self._turn_heard = has_speech(pcm)
            return
        if self._always_listening() and pcm:
            self._handle_always_chunk(pcm)

    def _handle_always_chunk(self, pcm: bytes) -> None:
        now = self._clock()
        if has_speech(pcm):
            if not self._always_speaking:
                self._always_speaking = True
                self._always_buffer = []
            self._always_last_voice = now
            self._always_buffer.append(pcm)
        elif self._always_speaking:
            self._always_buffer.append(pcm)
            total = sum(len(c) for c in self._always_buffer)
            if (now - self._always_last_voice >= ALWAYS_SILENCE_S
                    or total >= MAX_ALWAYS_AUDIO_BYTES):
                self._flush_always()

    def _flush_always(self) -> None:
        if not self._always_buffer:
            self._always_speaking = False
            return
        audio = b"".join(self._always_buffer)
        self._always_buffer = []
        self._always_speaking = False
        if len(audio) >= MIN_TURN_AUDIO_BYTES and has_speech(audio):
            if not self._ensure_ready():
                return
            self._generation += 1
            image, self._turn_image = self._turn_image, None
            self._launch_turn(self._generation, text="", audio=audio, image=image)

    def _end_turn(self) -> None:
        if not self._turn_active:
            return
        self._turn_active = False
        audio = b"".join(self._turn_pending)
        self._turn_pending = []
        image, self._turn_image = self._turn_image, None
        heard, self._turn_heard = self._turn_heard, False
        if image is None:
            held_ms = len(audio) * 1000 // 32000
            if not heard or len(audio) < MIN_TURN_AUDIO_BYTES:
                reason = "short" if heard or held_ms < 400 else "silent"
                if reason == "silent" and is_dead_silence(audio):
                    reason = "mic_silent"
                log.info("Push-to-talk turn not sent (%s, %d ms of audio)", reason, held_ms)
                self._cb.turn_dropped(reason)
                return
        if self._debug_audio is not None and audio:
            self._debug_audio.add(audio)
            self._debug_audio.finish()
        self._launch_turn(self._generation, text="", audio=audio, image=image)

    def _cancel_turn(self) -> None:
        self._generation += 1
        self._turn_active = False
        self._turn_pending = []
        self._turn_heard = False
        self._turn_image = None
        self._cb.interrupted()

    def _send_text(self, text: str) -> None:
        clean = (text or "").strip()
        if not clean or not self._ensure_ready():
            return
        self._generation += 1
        self._cb.interrupted()
        image, self._turn_image = self._turn_image, None
        self._launch_turn(self._generation, text=clean, audio=b"", image=image)

    def _send_image(self, jpeg: bytes) -> None:
        self._turn_image = jpeg

    def _launch_turn(self, gen: int, *, text: str, audio: bytes, image: bytes | None) -> None:
        if self._active_task is not None and not self._active_task.done():
            self._active_task.cancel()
        task = self._loop.create_task(self._run_turn(gen, text=text, audio=audio, image=image))
        self._active_task = task
        self._queue.append(task)
        task.add_done_callback(lambda t: t in self._queue and self._queue.remove(t))

    async def _run_turn(self, gen: int, *, text: str, audio: bytes,
                        image: bytes | None) -> None:
        try:
            with tempfile.TemporaryDirectory(prefix="wisp-voice-") as temp_name:
                temp_dir = Path(temp_name)
                prompt = self._build_turn_prompt(text, audio, image, temp_dir)
                conversation_id = self._conversation_id
                model = self._model()
                for _round in range(MAX_TOOL_ROUNDS):
                    result = await asyncio.to_thread(
                        agy.run_prompt,
                        prompt,
                        model=model,
                        effort="low",
                        add_dirs=[temp_dir] if (audio or image) else None,
                        conversation_id=conversation_id,
                        json_schema=TURN_SCHEMA,
                        timeout_s=90,
                        runner=self._runner,
                    )
                    if gen != self._generation:
                        return
                    if result.conversation_id:
                        self._conversation_id = result.conversation_id
                        conversation_id = result.conversation_id
                    transcript, reply, calls = _parse_turn_output(result)
                    if transcript and _round == 0 and audio:
                        self._display_turn += 1
                        self._cb.user_text(self._display_turn, transcript, True)
                        self._cb.user_final(transcript)
                    if not calls:
                        if reply:
                            self._cb.model_text(reply, True)
                            if self._speak_replies():
                                await self._speak(gen, reply)
                        self._cb.turn_complete()
                        self._touch()
                        return
                    if reply:
                        self._cb.model_text(reply, False)
                    summaries = []
                    for call in calls:
                        name, args = call["name"], call["args"]
                        self._tool_call_seq += 1
                        call_id = f"agy-{self._tool_call_seq}"
                        self._cb.tool_activity(name, "start")
                        try:
                            out = await self._dispatcher.dispatch(
                                name, args, Origin.VOICE, call_id=call_id
                            )
                        finally:
                            self._cb.tool_activity(name, "end")
                        if gen != self._generation:
                            return
                        summaries.append({"name": name, "result": out})
                    prompt = (
                        "[Wisp notice] Tool results:\n"
                        f"{json.dumps(summaries, ensure_ascii=False)[:4000]}\n\n"
                        "Now reply concisely to the user (or call more tools if needed)."
                    )
                self._cb.turn_complete()
                self._touch()
        except asyncio.CancelledError:
            return
        except Exception as exc:
            if gen != self._generation:
                return
            log.warning("agy voice/chat turn failed: %s", exc)
            message = agy.describe_error(exc, self._model())
            self._set_state(LiveState.ERROR, message)
            self._cb.turn_complete()

    def _build_turn_prompt(self, text: str, audio: bytes, image: bytes | None,
                           temp_dir: Path) -> str:
        parts: list[str] = []
        if not self._conversation_id:
            parts.append(self._prompt_factory())
        if image:
            img_path = temp_dir / "circled.jpg"
            img_path.write_bytes(image)
            parts.append(
                f"[Image file: {img_path} — read this file to inspect what the user circled]"
            )
        if audio:
            wav_path = temp_dir / "utterance.wav"
            wav_path.write_bytes(pcm_to_wav(audio))
            parts.append(
                f"[Audio file: {wav_path} — read this file to hear the user's spoken request. "
                "Set user_transcript to what they said.]"
            )
        if text:
            parts.append(f"User: {text}")
        elif not audio and image:
            parts.append("User: What is in this image?")
        return "\n\n".join(parts)

    async def _speak(self, gen: int, text: str) -> None:
        synth = self._tts or agy.synthesize_speech
        pcm, rate = await asyncio.to_thread(synth, text, self._voice_name())
        if gen != self._generation or not pcm:
            return
        if self._resample is not None:
            pcm = self._resample(pcm, rate)
        self._cb.model_audio(pcm)
