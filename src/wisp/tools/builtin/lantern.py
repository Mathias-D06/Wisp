"""Lantern voice notes (skill group "lantern", off by default; DECISIONS.md D-062).

Capture only: ``lantern_note`` writes one new Markdown file into ``<vault>/raw/notes/`` after the
user approved its exact text on the confirmation card. It reads nothing from the vault beyond
existence checks, never changes or deletes a file, and tells the model only the relative path.
"""

from __future__ import annotations

import os
import unicodedata
from datetime import datetime
from pathlib import Path

from wisp.tools.base import Risk, Tool, ToolContext, ToolError, obj, string

MAX_CHARS = 4000
MAX_SUFFIX = 99


def clean_text(text: str) -> str:
    """The note exactly as it will be written, or a ToolError in plain words."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise ToolError("The note is empty; nothing was saved.")
    if any(unicodedata.category(c) == "Cc" and c not in "\n\t" for c in text):
        raise ToolError("The note holds control characters, so it was not saved.")
    if len(text) > MAX_CHARS:
        raise ToolError(f"The note is longer than {MAX_CHARS:,} characters; say it in parts.")
    return text


def prepare(services, args: dict) -> dict:
    """Runs before the card is shown: the card shows, and the handler writes, this text."""
    _vault(services)
    return {"text": clean_text(args["text"])}


def is_vault(folder: Path) -> bool:
    return (folder / "wiki").is_dir() and (folder / "graph" / "graph.json").is_file()


def _vault(services) -> Path:
    setting = services.settings.peek().lantern.vault.strip()
    if not setting:
        raise ToolError("No Lantern vault folder is set. Choose it in Settings → Loadout.")
    root = Path(setting)
    if not is_vault(root):
        raise ToolError("The Lantern vault folder in Settings is not a Lantern vault (it needs a "
                        "wiki folder and graph/graph.json). Choose it again in Settings → Loadout.")
    return root


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _plain_folder(path: Path) -> None:
    """Create ``path`` if missing; refuse a link, a junction or a file in its place."""
    if _is_link(path):
        raise ToolError("The vault's raw or raw/notes folder is a link, so nothing was saved.")
    if not path.exists():
        path.mkdir()
    if _is_link(path) or not path.is_dir():
        raise ToolError("The vault's raw/notes folder can't be used, so nothing was saved.")


def _notes_folder(root: Path) -> Path:
    raw, notes = root / "raw", root / "raw" / "notes"
    _plain_folder(raw)
    _plain_folder(notes)
    if notes.resolve() != root.resolve() / "raw" / "notes":
        raise ToolError("The vault's raw/notes folder leads elsewhere, so nothing was saved.")
    return notes


def lantern_note(ctx: ToolContext, args: dict) -> dict:
    text = clean_text(args["text"])  # again: never trust that prepare ran
    root = _vault(ctx.services)  # again: the folder may have changed since the card
    try:
        notes = _notes_folder(root)
        now = datetime.now()  # one clock reading gives both the file name and the heading
        stamp = now.strftime("%Y-%m-%d-%H%M%S")
        content = f"# Voice note, {now:%Y-%m-%d %H:%M}\n\n{text}\n"
        for n in range(1, MAX_SUFFIX + 1):
            name = f"{stamp}-voice.md" if n == 1 else f"{stamp}-voice-{n}.md"
            path = notes / name
            if _is_link(path) or path.resolve().parent != notes.resolve():
                raise ToolError("The note's path leads outside raw/notes, so nothing was saved.")
            try:
                handle = open(path, "x", encoding="utf-8", newline="\n")  # noqa: SIM115
            except FileExistsError:
                continue
            try:
                with handle:
                    handle.write(content)
            except OSError:
                os.remove(path)  # our own half-written file, never an existing one
                raise
            return {"saved": f"raw/notes/{name}"}
    except OSError as exc:
        # No path in the message: the model is told only paths relative to the vault.
        reason = exc.strerror or type(exc).__name__
        raise ToolError(f"The note could not be saved ({reason}).") from None
    raise ToolError("Too many voice notes this second; nothing was saved. Try again.")


def tools() -> list[Tool]:
    return [
        Tool("lantern_note",
             "Save what the user dictates as a new voice note in their Lantern vault, only when "
             "they ask to. Pass only the note's content, word for word as they said it, without "
             "the request itself: leave out phrases like 'note for Lantern' or 'save this to "
             "Lantern'. If they asked for a note but gave no content, ask what it should say "
             "instead of calling this. The user sees the whole text and must approve it before "
             "it is saved.",
             obj({"text": string("The note's content in the user's own words, without the "
                                 "request phrase ('note for Lantern …')")}, ["text"]),
             lantern_note, "lantern", risk=Risk.CONFIRM, prepare=prepare, schedulable=False,
             summary=lambda a: f"Save this voice note to Lantern:\n\n{a['text']}"),
    ]
