"""The AI window in the core: a message runs Claude Code, locked, and stands in the history."""

import hashlib
import json
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest

from darkcad.agents import claude_code
from darkcad.domain.command import Request
from darkcad.domain.door import Role
from darkcad.domain.history import Kind
from darkcad.domain.rejection import Code, Rejection
from darkcad.services import chat, projects
from darkcad.services.chat_runs import Runner
from darkcad.state import chats

Ask = Callable[..., Request]
VERSION = "9.9.9"


def now() -> datetime:
    return datetime.now().astimezone()


@pytest.fixture
def claude(ablage: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in for Claude Code at the place of the fixed version; returns its folder."""
    folder = tmp_path / "app-data" / "claude-code" / VERSION
    folder.mkdir(parents=True)
    program = folder / "claude"
    stand_in = Path(__file__).with_name("fake_claude.py")
    (folder / "fake_claude.py").write_bytes(stand_in.read_bytes())
    program.write_text(
        f'#!/bin/sh\nexec "{sys.executable}" "{folder / "fake_claude.py"}" "$@"\n', encoding="utf-8"
    )
    program.chmod(0o755)
    fixed = claude_code.Pin(VERSION, hashlib.sha256(program.read_bytes()).hexdigest(), "TEAM")
    monkeypatch.setattr(claude_code, "pin", lambda: fixed)
    return folder


def session(ask: Ask, role: Role = Role.CONSTRUCTOR) -> str:
    assert projects.create("Blech", "Winkel", ask()).rejected is None
    created = chat.create(projects.find(1), role, ask(), now())
    assert created.rejected is None, created.text
    return created.result


def run_to_the_end(runner: Runner) -> None:
    runner.look()
    for thread in runner._threads:
        thread.join()


def test_a_message_runs_claude_code_locked_and_the_answer_stands_in_the_history(
    claude: Path, ask: Ask, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_BASE_URL"):
        monkeypatch.setenv(name, "fremd")
    chat_id = session(ask)
    assert chat.prompt(chat_id, "Baue einen Winkel aus Messing.", ask(), now()).rejected is None
    assert chats.find(chat_id).status is chats.Status.WORKING  # type: ignore[union-attr]
    # A second message while the first one runs is refused.
    with pytest.raises(Rejection) as busy:
        chat.prompt(chat_id, "Und noch einer.", ask(), now())
    assert busy.value.code is Code.RUN_OPEN

    run_to_the_end(Runner())
    items, total, _ = chat.transcript(chat_id, 0, 100)
    assert [(i.entry.kind, i.entry.text) for i in items][:2] == [
        (Kind.PROMPT, "Baue einen Winkel aus Messing."),
        (Kind.ANSWER, "Gebaut."),
    ]
    assert items[-1].entry.text.startswith("Fertig: 3 Schritte")
    assert total == len(items)
    kept = chats.find(chat_id)
    assert kept is not None
    assert (kept.status, kept.title) == (chats.Status.IDLE, "Baue einen Winkel aus Messing.")
    assert chats.jobs() == {}

    # Every lock holds: an empty environment with the fixed list, no tool of its own, one MCP
    # server, nothing that asks. The rules and the project go along in the system text.
    seen = json.loads((claude / "seen.json").read_text(encoding="utf-8"))
    where = claude_code.paths(claude.parent.parent, claude_code.pin())
    assert list(claude_code.environment(where)) == [
        "HOME",
        "PATH",
        "CLAUDE_CONFIG_DIR",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
        "DISABLE_UPDATES",
        "DISABLE_AUTOUPDATER",
    ]
    # DarkCAD itself was started with a key, a token and another endpoint: none arrives.
    assert not any(word in name for name in seen["env"] for word in ("KEY", "TOKEN", "BASE_URL"))
    assert seen["env"]["CLAUDE_CONFIG_DIR"] == str(where.config_dir)
    args = seen["args"]
    assert args[0] == "-p"
    assert args[args.index("--tools") + 1] == ""
    assert args[args.index("--permission-mode") + 1] == "dontAsk"
    assert args[args.index("--allowedTools") + 1] == "mcp__darkcad"
    for locked in ("--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
        assert locked in args
    for loose in ("--dangerously-skip-permissions", "--bare", "--add-dir", "--resume"):
        assert loose not in args
    servers = json.loads(args[args.index("--mcp-config") + 1])["mcpServers"]
    assert list(servers) == ["darkcad"]
    assert servers["darkcad"]["args"][-1] == "mcp"
    assert "DARKCAD_MCP_TICKET" in servers["darkcad"]["env"]
    system = args[args.index("--append-system-prompt") + 1]
    assert "1_Winkel_Rev1.0" in system
    assert "Konstrukteur" in system
    assert seen["input"] == "Baue einen Winkel aus Messing."

    # The next message is given the earlier ones of its conversation.
    assert chat.prompt(chat_id, "Jetzt 2 mm dicker.", ask(), now()).rejected is None
    run_to_the_end(Runner())
    again = json.loads((claude / "seen.json").read_text(encoding="utf-8"))["input"]
    assert again.startswith("<frueher-in-dieser-sitzung>\n[Benutzer]\nBaue einen Winkel")
    assert "[Claude]\nGebaut." in again
    assert again.endswith("Jetzt 2 mm dicker.")


def test_nothing_starts_unless_the_sign_in_is_the_subscription(claude: Path, ask: Ask) -> None:
    chat_id = session(ask, Role.CHECKER)
    assert chat.prompt(chat_id, "Prüfe das Modell.", ask(), now()).rejected is None
    (claude / "signed-out").write_text("", encoding="utf-8")
    run_to_the_end(Runner())
    items, _, _ = chat.transcript(chat_id, 0, 100)
    assert (items[-1].entry.kind, items[-1].entry.text) == (
        Kind.FAILURE,
        "Nicht angemeldet. Anmelden mit /login.",
    )
    assert not (claude / "seen.json").exists()
    assert chats.find(chat_id).status is chats.Status.FAILED  # type: ignore[union-attr]
    # The window knows the state now and refuses the next message at once.
    with pytest.raises(Rejection) as refused:
        chat.prompt(chat_id, "Noch einmal.", ask(), now())
    assert refused.value.code is Code.NOT_SIGNED_IN

    told = claude_code.login_of('{"loggedIn": true, "authMethod": "console"}', now())
    assert told.state is claude_code.LoginState.NOT_SUBSCRIPTION
    assert not told.may_run


def test_an_attachment_is_what_its_bytes_say_and_goes_where_it_belongs(
    claude: Path, ask: Ask, ablage: Path
) -> None:
    chat_id = session(ask)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    assert chat.classify("foto.png", png) == (chat.IMAGE, "image/png")
    assert chat.classify("notiz.md", "Maße in mm".encode()) == (chat.TEXT, "text/plain")
    assert chat.classify("platine.step", b"ISO-10303-21;") == (chat.FILE, "")
    with pytest.raises(Rejection):
        chat.classify("foto.png", b"kein Bild")
    with pytest.raises(Rejection):
        chat.classify("notiz.txt", b"\xff\xfe\x00")

    for name, content in (("../foto.png", png), ("platine.step", b"ISO-10303-21;")):
        assert chat.add_attachment(chat_id, name, content, ask(), now()).rejected is None
    _, _, pending = chat.transcript(chat_id, 0, 10)
    assert [(a.name, a.kind) for a in pending] == [("foto.png", "image"), ("platine.step", "file")]
    assert chat.read_attachment(chat_id, "foto.png") == png
    revision = ablage / "Projects" / "Blech" / "1_Winkel" / "Rev1.0"
    assert (revision / "Inputs" / "platine.step").read_bytes() == b"ISO-10303-21;"

    assert chat.prompt(chat_id, "Sieh dir das an.", ask(), now()).rejected is None
    run_to_the_end(Runner())
    sent = json.loads(json.loads((claude / "seen.json").read_text(encoding="utf-8"))["input"])
    kinds = [part["type"] for part in sent["message"]["content"]]
    assert kinds == ["text", "image"]
    assert "platine.step" in sent["message"]["content"][0]["text"]
    items, _, pending = chat.transcript(chat_id, 0, 10)
    assert pending == []
    assert [a.name for a in items[0].attachments] == ["foto.png", "platine.step"]
