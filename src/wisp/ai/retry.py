"""Retry policy constants and helpers for the Antigravity CLI backend (D-064)."""

from __future__ import annotations

import logging

from wisp.ai import agy

log = logging.getLogger(__name__)

RETRY_CODES = (429, 503)
ATTEMPTS = 2
INITIAL_DELAY_S = 1.0
MAX_DELAY_S = 4.0
EXP_BASE = 2.0
JITTER_S = 0.5
TIMEOUT_MS = 90_000
BUSY_TEXT = "Model is busy, retrying…"


def busy_text(attempt: int, attempts: int = ATTEMPTS) -> str:
    """What the card says while waiting for attempt ``attempt + 1``."""
    return f"{BUSY_TEXT} ({attempt + 1} of {attempts})"


def warm_up() -> None:
    """Check ``agy`` availability in the background (no network or SDK import)."""
    try:
        path = agy.find_agy()
        log.info("Antigravity CLI %s", f"found at {path}" if path else "not found on PATH")
    except Exception as exc:
        log.info("Antigravity CLI warm-up skipped: %s", exc)


is_busy = agy.is_busy
