"""The list of AIs on stand-in configuration files: only the two entries change."""

import json
from pathlib import Path

import pytest

from darkcad.domain.rejection import Rejection
from darkcad.services import clients
from darkcad.services.clients import State
from darkcad.state import appdata

CODEX = """model = "gpt"

[mcp_servers.freecad]
command = "/Users/x/.local/bin/fc-mcp"
env = { FREECAD_ALLOW_UNSAFE_CODE = "true" }

[mcp_servers.other]
command = "other"
"""


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return tmp_path


def test_the_door_is_entered_and_the_old_entry_goes(home: Path) -> None:
    cursor = home / ".cursor" / "mcp.json"
    cursor.parent.mkdir()
    others = {"mcpServers": {"freecad": {"command": "fc-mcp"}, "andere": {"command": "x"}}, "x": 1}
    cursor.write_text(json.dumps(others), encoding="utf-8")
    client = clients.find("cursor")
    assert clients.state(client) is State.MISSING

    assert "eingetragen" in clients.enter(client)
    kept = json.loads(cursor.read_text(encoding="utf-8"))
    wanted = {"command": str(appdata.mcp_program()), "args": ["mcp"]}
    assert kept == {"mcpServers": {"andere": {"command": "x"}, "darkcad": wanted}, "x": 1}
    assert clients.state(client) is State.ENTERED

    # A second run changes nothing, and the copy from before can be played back.
    written = cursor.read_bytes()
    assert "schon eingetragen" in clients.enter(client)
    assert cursor.read_bytes() == written
    assert len(list(cursor.parent.glob("mcp.json.bak-*"))) == 1
    clients.play_back(client)
    assert json.loads(cursor.read_text(encoding="utf-8")) == others


def test_codex_gets_its_block_and_keeps_the_rest(home: Path) -> None:
    config = home / ".codex" / "config.toml"
    config.parent.mkdir()
    config.write_text(CODEX, encoding="utf-8")
    client = clients.find("codex")
    clients.enter(client)
    text = config.read_text(encoding="utf-8")
    assert 'model = "gpt"' in text
    assert "[mcp_servers.other]" in text
    assert "freecad" not in text
    assert f'[mcp_servers.darkcad]\ncommand = "{appdata.mcp_program()}"\nargs = ["mcp"]' in text
    assert clients.state(client) is State.ENTERED
    assert "schon eingetragen" in clients.enter(client)


def test_a_file_that_cannot_be_read_is_left_untouched(home: Path) -> None:
    cursor = home / ".cursor" / "mcp.json"
    cursor.parent.mkdir()
    cursor.write_text("{ // mit Kommentar\n}", encoding="utf-8")
    with pytest.raises(Rejection):
        clients.enter(clients.find("cursor"))
    assert cursor.read_text(encoding="utf-8") == "{ // mit Kommentar\n}"
    assert list(cursor.parent.glob("*.bak-*")) == []
    # An AI that is not installed is named as such.
    assert clients.state(clients.find("vscode")) is State.NOT_INSTALLED
