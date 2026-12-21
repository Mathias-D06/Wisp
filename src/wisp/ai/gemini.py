"""Compatibility helpers delegating to the Antigravity CLI backend (D-064).

Wisp no longer depends on ``google.genai`` or a Gemini API key.
"""

from __future__ import annotations

from dataclasses import dataclass

from wisp.ai import agy

NO_KEY_MESSAGE = agy.NO_AGY_MESSAGE
ERROR_TEXT_LIMIT = agy.ERROR_TEXT_LIMIT


@dataclass
class KeyCheck:
    ok: bool
    message: str


def describe_error(exc: BaseException, model: str | None = None) -> str:
    return agy.describe_error(exc, model)


def validate_key(api_key: str = "", live_model: str = "", text_model: str = "") -> KeyCheck:
    """Verify the installed ``agy`` CLI (API key argument ignored)."""
    ok, message = agy.check_cli()
    return KeyCheck(ok, message)
