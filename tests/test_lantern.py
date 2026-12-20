"""lantern_note (D-062): a capture-only voice note into a Lantern vault, written only after the
user approved its exact text on the card. Runs against a temporary fake vault."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.fakes import DirectUi, until
from wisp.settings import NEVER_AUTO_APPROVE, Settings
from wisp.stores.action_log import ActionLog
from wisp.tools.base import Origin
from wisp.tools.builtin import lantern
from wisp.tools.confirm import ConfirmationManager
from wisp.tools.dispatcher import Dispatcher
from wisp.tools.registry import ToolRegistry
from wisp.tools.safety import SafetyPolicy, TaintTracker

MOMENT = datetime(2026, 12, 20, 9, 5, 7)
NAME = "2026-12-20-090507-voice.md"


def make_vault(folder: Path) -> Path:
    (folder / "wiki").mkdir(parents=True)
    (folder / "graph").mkdir()
    (folder / "graph" / "graph.json").write_text("{}", encoding="utf-8")
    return folder


class Clock:
    """Stands in for ``datetime`` in the module: counts how often the time is read."""

    calls = 0

    @classmethod
    def now(cls):
        cls.calls += 1
        return MOMENT


class Harness:
    def __init__(self, db, vault: Path | str):
        self.settings = Settings()
        self.settings.loadout.skills.append("lantern")
        self.settings.lantern.vault = str(vault)
        registry = ToolRegistry()
        registry.register_all(lantern.tools())
        self.confirmations = ConfirmationManager()
        self.log = ActionLog(db)
        services = SimpleNamespace(ui=DirectUi(),
                                   settings=SimpleNamespace(peek=lambda: self.settings))
        policy = SafetyPolicy(lambda: self.settings, TaintTracker(lambda: 5))
        self.dispatcher = Dispatcher(registry, policy, self.confirmations, self.log, None,
                                     services)
        self.notices: list[str] = []
        self.dispatcher.set_model_notifier(self.notices.append)

    async def ask(self, text: str, **extra) -> dict:
        return await self.dispatcher.dispatch("lantern_note", {"text": text, **extra},
                                              Origin.VOICE)

    async def approve(self, first: dict) -> dict:
        item = self.confirmations.get(first["confirmation_id"])
        self.confirmations.approve_click(item.id)
        await until(lambda: item.state == "done")
        return item.result


@pytest.fixture
def vault(tmp_path):
    return make_vault(tmp_path / "vault")


@pytest.fixture
async def h(db, vault, monkeypatch):
    Clock.calls = 0
    monkeypatch.setattr(lantern, "datetime", Clock)
    harness = Harness(db, vault)
    harness.dispatcher.bind_loop(asyncio.get_running_loop())
    yield harness
    harness.dispatcher.shutdown()


def notes(vault: Path) -> list[str]:
    folder = vault / "raw" / "notes"
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


# ----- clean-up and refusals before the card -------------------------------------------------
def test_clean_text_trims_and_normalises_line_ends():
    assert lantern.clean_text("  \r\nfirst\r\nsecond\rthird\tend \n\n") == \
        "first\nsecond\nthird\tend"
    assert lantern.clean_text("x" * 4000) == "x" * 4000


@pytest.mark.parametrize("text, words", [
    ("", "empty"), (" \r\n\t ", "empty"), ("a\x00b", "control"), ("bell\x07", "control"),
    ("esc\x1b[31m", "control"), ("next\x85line", "control"), ("x" * 4001, "4,000"),
])
async def test_refused_before_the_card(h, vault, text, words):
    result = await h.ask(text)
    assert result["ok"] is False and words in result["error"]
    assert h.confirmations.pending() == []
    assert not (vault / "raw").exists()


async def test_refused_without_a_valid_vault(db, tmp_path):
    for setting in ("", str(tmp_path / "missing"), str(tmp_path)):
        harness = Harness(db, setting)
        harness.dispatcher.bind_loop(asyncio.get_running_loop())
        result = await harness.ask("hello")
        harness.dispatcher.shutdown()
        assert result["ok"] is False and "vault" in result["error"]
        assert harness.confirmations.pending() == []
    half = tmp_path / "half"
    (half / "wiki").mkdir(parents=True)
    assert not lantern.is_vault(half)  # graph/graph.json missing
    assert lantern.is_vault(make_vault(tmp_path / "whole"))


async def test_schema_accepts_only_text(h, vault):
    assert set(lantern.tools()[0].parameters["properties"]) == {"text"}
    first = await h.ask("hi", path="..\\..\\evil.md", folder="C:\\", name="x.md")
    item = h.confirmations.get(first["confirmation_id"])
    assert item.args == {"text": "hi"}


async def test_card_shows_the_whole_cleaned_text(h, qtbot):
    from wisp.ui.confirm_card import ConfirmCard

    card = ConfirmCard(h.confirmations)
    qtbot.addWidget(card)
    long_text = ("word " * 790 + "<b>not bold</b> &amp; end").strip()
    assert len(long_text) <= 4000
    first = await h.ask("  " + long_text.replace("\n", "\r\n") + "\r\n")
    item = h.confirmations.get(first["confirmation_id"])
    assert item.args == {"text": long_text}
    assert card.summary.toPlainText() == f"Save this voice note to Lantern:\n\n{long_text}"
    assert card.summary.height() <= 320  # long text scrolls instead of being cut


# ----- writing -------------------------------------------------------------------------------
async def test_approved_note_is_written_exactly(h, vault):
    text = "Idea for the garden:\n\tplant beans\nthen peas"
    first = await h.ask(f"  {text.replace(chr(10), chr(13) + chr(10))}  ")
    assert first["status"] == "needs_confirmation" and notes(vault) == []
    result = await h.approve(first)
    assert result == {"ok": True, "saved": f"raw/notes/{NAME}"}
    data = (vault / "raw" / "notes" / NAME).read_bytes()
    assert data == f"# Voice note, 2026-12-20 09:05\n\n{text}\n".encode()
    assert Clock.calls == 1  # one clock reading gives the name and the heading
    assert str(vault) not in json.dumps(result) and str(vault) not in h.notices[0]


async def test_existing_note_is_never_overwritten(h, vault):
    folder = vault / "raw" / "notes"
    folder.mkdir(parents=True)
    (folder / NAME).write_text("mine", encoding="utf-8")
    result = await h.approve(await h.ask("second"))
    assert result["saved"] == "raw/notes/2026-12-20-090507-voice-2.md"
    assert (folder / NAME).read_text(encoding="utf-8") == "mine"
    for n in range(3, 100):
        (folder / f"2026-12-20-090507-voice-{n}.md").write_text("x", encoding="utf-8")
    result = await h.approve(await h.ask("one too many"))
    assert result["ok"] is False and "Too many" in result["error"]
    assert len(notes(vault)) == 99


async def test_cancel_writes_nothing(h, vault):
    first = await h.ask("never mind")
    item = h.confirmations.get(first["confirmation_id"])
    h.confirmations.reject_click(item.id)
    result = await h.dispatcher.dispatch("confirm_action",
                                         {"confirmation_id": item.id})
    assert result["status"] == "cancelled"
    assert not (vault / "raw").exists()


async def test_vault_is_checked_again_on_approval(h, vault):
    first = await h.ask("hello")
    (vault / "graph" / "graph.json").unlink()
    result = await h.approve(first)
    assert result["ok"] is False and "not a Lantern vault" in result["error"]
    assert not (vault / "raw").exists()


def _junction(link: Path, target: Path) -> None:
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True,
                   capture_output=True)


@pytest.mark.windows
@pytest.mark.parametrize("at", ["raw", "raw/notes"])
async def test_junction_on_the_way_is_refused(h, vault, tmp_path, at):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    link = vault / at
    link.parent.mkdir(parents=True, exist_ok=True)
    _junction(link, elsewhere)
    result = await h.approve(await h.ask("through a junction"))
    assert result["ok"] is False and "link" in result["error"]
    assert list(elsewhere.rglob("*")) == []
    assert str(vault) not in result["error"]


# ----- settings ------------------------------------------------------------------------------
def test_lantern_is_off_by_default_and_never_auto_approved():
    assert "lantern" not in Settings().loadout.skills
    saved = Settings().to_dict()
    saved["loadout"]["known_skills"].remove("lantern")  # settings saved before the group
    loaded = Settings.from_dict(saved)
    assert "lantern" not in loaded.loadout.skills
    assert "lantern_note" in NEVER_AUTO_APPROVE
    assert lantern.tools()[0].schedulable is False
    assert Settings.from_dict({"lantern": {"vault": "D:\\Vault"}}).lantern.vault == "D:\\Vault"


def test_loadout_page_keeps_only_a_valid_vault(qtbot, tmp_path, monkeypatch):
    from wisp.ui.settings import loadout_page
    from wisp.ui.settings.loadout_page import LoadoutPage

    page = LoadoutPage()
    qtbot.addWidget(page)
    page.load(Settings())
    assert page.vault.text() == "Not set"
    good = make_vault(tmp_path / "v")
    monkeypatch.setattr(loadout_page.QFileDialog, "getExistingDirectory",
                        lambda *a: str(tmp_path))
    page._choose_vault()
    assert page.vault_path == "" and "not a Lantern vault" in page.vault.text()
    monkeypatch.setattr(loadout_page.QFileDialog, "getExistingDirectory", lambda *a: str(good))
    page._choose_vault()
    settings = Settings()
    page.apply(settings)
    assert settings.lantern.vault == str(good)


# ----- optional cross-repo check against a real Lantern checkout -------------------------------
@pytest.mark.skipif(not os.environ.get("LANTERN_REPO"), reason="set LANTERN_REPO to run")
async def test_note_passes_lanterns_own_lint(db, tmp_path):
    repo = Path(os.environ["LANTERN_REPO"])
    copy = tmp_path / "vault"
    shutil.copytree(repo / "app" / "fixtures" / "vault", copy)
    harness = Harness(db, copy)
    harness.dispatcher.bind_loop(asyncio.get_running_loop())
    result = await harness.approve(await harness.ask("A voice note for Lantern's lint."))
    harness.dispatcher.shutdown()
    saved = result["saved"]
    lint = [sys.executable, str(repo / "tools" / "lint_wiki.py"), "--vault", str(copy)]
    checked = subprocess.run(lint, capture_output=True, text=True)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    listed = subprocess.run([*lint, "--uningested"], capture_output=True, text=True)
    assert Path(saved).name in listed.stdout, listed.stdout + listed.stderr
