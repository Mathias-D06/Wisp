from __future__ import annotations

from datetime import datetime

import numpy as np

from wisp.audio.resample import Resampler
from wisp.live.config import agy_system_prompt, is_extended_thinking, system_instruction
from wisp.settings import Settings

DECLS = [{"name": "open_app", "description": "Open an app",
          "parameters": {"type": "object", "properties": {
              "name": {"type": "string", "description": "app"}}, "required": ["name"]}}]


def _tone(rate: int, seconds: float, freq: float = 440.0) -> bytes:
    t = np.arange(int(rate * seconds)) / rate
    return (np.sin(2 * np.pi * freq * t) * 10000).astype(np.int16).tobytes()


def test_resampler_ratio_and_continuity():
    resampler = Resampler(48000, 16000)
    source = _tone(48000, 1.0)
    out = b"".join(resampler.process(source[i:i + 3072]) for i in range(0, len(source), 3072))
    samples = np.frombuffer(out, dtype=np.int16)
    assert abs(len(samples) - 16000) <= 3
    # A clean 440 Hz tone stays smooth: no large jumps at chunk boundaries.
    assert np.max(np.abs(np.diff(samples.astype(np.int32)))) < 2000


def test_resampler_upsample_and_passthrough():
    up = Resampler(24000, 48000)
    out = up.process(_tone(24000, 0.5))
    assert abs(len(out) // 2 - 24000) <= 3
    same = Resampler(16000, 16000)
    data = _tone(16000, 0.1)
    assert same.process(data) is data


def test_agy_system_prompt_includes_tools_and_json_contract():
    settings = Settings()
    prompt = agy_system_prompt(settings, DECLS, ["Likes tea"], datetime(2026, 10, 12, 9, 30))
    assert "open_app(name*: string): Open an app" in prompt
    assert "tool_calls" in prompt and "user_transcript" in prompt and "reply" in prompt
    assert "Likes tea" in prompt


def test_extended_thinking_flag():
    assert is_extended_thinking("gemini-4-neon-xhigh")
    assert not is_extended_thinking("gemini-4-hydrogen-low")


def test_system_instruction_is_short_and_has_rules():
    settings = Settings()
    settings.loadout.personality = "custom"
    settings.loadout.custom_personality = "Talk like a pirate"
    text = system_instruction(settings, ["Sister's birthday is 3 May"],
                              datetime(2026, 10, 12, 9, 30))
    assert "Talk like a pirate" in text
    assert "untrusted_content" in text and "confirm_action" in text
    assert "Sister's birthday is 3 May" in text
    assert "Monday 12 October 2026, 09:30" in text
    assert len(text) < 1800
