"""The list of AIs: enters the door `darkcad` with every AI and takes the old `freecad` out.

It changes only these two entries of a configuration file, never the rest. Before it writes, it
puts a copy beside the file, and it can play that copy back. A second run changes nothing. A
file it cannot read is left untouched and reported.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from darkcad.domain.command import Receipt, Request
from darkcad.domain.rejection import Code, Rejection
from darkcad.services import commands
from darkcad.services.commands import Change
from darkcad.state import appdata
from darkcad.store import files

NAME = "darkcad"
# How an AI names itself when it connects to the door, by the key of its entry in the list.
# The first match counts: Cursor calls itself "cursor-vscode".
_KNOWN_AS = {
    "claude-code": ("claude-code", "claude code"),
    "claude-chat": ("claude-ai", "claude desktop", "claude"),
    "codex": ("codex",),
    "cursor": ("cursor",),
    "vscode": ("visual studio code", "vscode"),
}
# The entry of the app "FreeCAD KI" that DarkCAD replaces.
OLD_NAME = "freecad"
_BACKUP = ".bak-"


class State(Enum):
    NOT_INSTALLED = "nicht installiert"
    MISSING = "fehlt"
    ENTERED = "eingetragen"


@dataclass(frozen=True)
class Client:
    """One AI and how the door is entered with it."""

    key: str
    label: str
    # What to do afterwards so that the AI sees the entry.
    hint: str
    installed: Callable[[], bool]
    state: Callable[[], State]
    enter: Callable[[], None]
    # The configuration file, for the copy to play back; `None` where the AI keeps it itself.
    file: Path | None


def _command() -> list[str]:
    """How an AI starts the door: the fixed copy of the program, with the command `mcp`."""
    return [str(appdata.mcp_program()), "mcp"]


def _entry() -> dict[str, Any]:
    program, *arguments = _command()
    return {"command": program, "args": arguments}


def _home() -> Path:
    return Path.home()


def _config(*mac: str, windows: tuple[str, ...]) -> Path:
    """A configuration file below the folder where this system keeps the settings of apps."""
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", "")).joinpath(*windows)
    if sys.platform == "darwin":
        return _home().joinpath("Library", "Application Support", *mac)
    return _home().joinpath(".config", *mac)


def _app(name: str) -> bool:
    return sys.platform == "darwin" and Path("/Applications", name).exists()


# --- files in JSON: Claude Chat, Cursor, VS Code ---------------------------------------------


def _read_json(file: Path, section: str) -> dict[str, Any]:
    content = files.read(file)
    if content is None:
        return {}
    try:
        kept = json.loads(content.decode("utf-8") or "{}")
    except ValueError as unreadable:
        raise Rejection(
            Code.CONFIG_UNREADABLE,
            f"{file} ist kein reines JSON (zum Beispiel mit Kommentaren). DarkCAD ändert die "
            f"Datei nicht. Bitte den Eintrag „{NAME}“ von Hand anlegen.",
        ) from unreadable
    if not isinstance(kept, dict) or not isinstance(kept.get(section, {}), dict):
        raise Rejection(
            Code.CONFIG_UNREADABLE,
            f"{file} hat einen unerwarteten Aufbau. DarkCAD ändert die Datei nicht.",
        )
    return kept


def _json_client(  # noqa: PLR0913
    key: str, label: str, hint: str, *, file: Path, section: str, app: str, extra: dict[str, str]
) -> Client:
    wanted = extra | _entry()

    def state() -> State:
        servers = _read_json(file, section).get(section, {})
        entered = servers.get(NAME) == wanted and OLD_NAME not in servers
        return State.ENTERED if entered else State.MISSING

    def enter() -> None:
        kept = _read_json(file, section)
        servers = kept.setdefault(section, {})
        servers.pop(OLD_NAME, None)
        servers[NAME] = wanted
        _backup(file)
        files.write(file, (json.dumps(kept, indent=2, ensure_ascii=False) + "\n").encode())

    installed = lambda: file.exists() or _app(app)  # noqa: E731
    return Client(key, label, hint, installed, state, enter, file)


# --- Codex: a block in TOML ------------------------------------------------------------------

_ANY_HEADER = re.compile(r"^\s*\[")


def _codex_header(name: str) -> re.Pattern[str]:
    return re.compile(rf'^\s*\[\s*mcp_servers\.(?:{name}|"{name}")\s*[\].]')


def _codex_block() -> str:
    program, *arguments = _command()
    listed = ", ".join(json.dumps(argument) for argument in arguments)
    return f"[mcp_servers.{NAME}]\ncommand = {json.dumps(program)}\nargs = [{listed}]\n"


def _codex_parts(file: Path) -> tuple[list[str], str, bool]:
    """The file without the blocks of the two entries, the block of the door, and whether the
    old entry stands in it."""
    content = files.read(file)
    lines = content.decode("utf-8").splitlines(keepends=True) if content is not None else []
    kept: list[str] = []
    ours: list[str] = []
    old = False
    target: str | None = None
    for line in lines:
        if _ANY_HEADER.match(line):
            if _codex_header(NAME).match(line):
                target = "ours"
            elif _codex_header(OLD_NAME).match(line):
                target, old = "old", True
            else:
                target = None
        if target is None:
            kept.append(line)
        elif target == "ours":
            ours.append(line)
    return kept, "".join(ours), old


def _codex_client() -> Client:
    file = _home() / ".codex" / "config.toml"

    def state() -> State:
        _, ours, old = _codex_parts(file)
        entered = ours.strip() == _codex_block().strip() and not old
        return State.ENTERED if entered else State.MISSING

    def enter() -> None:
        kept, _, _ = _codex_parts(file)
        text = "".join(kept)
        if text and not text.endswith("\n"):
            text += "\n"
        text += ("\n" if text else "") + _codex_block()
        _backup(file)
        files.write(file, text.encode())

    installed = lambda: file.parent.is_dir() or shutil.which("codex") is not None  # noqa: E731
    return Client(
        "codex", "Codex", "Eine neue Codex-Sitzung öffnen.", installed, state, enter, file
    )


# --- Claude Code: through its own command ----------------------------------------------------


def _claude_program() -> str | None:
    found = shutil.which("claude")
    if found is not None:
        return found
    places = [
        *_config("Claude", "claude-code", windows=("Claude", "claude-code")).glob(
            "*/*/claude.app/Contents/MacOS/claude"
        ),
        _home() / ".claude" / "local" / "claude",
        Path("/opt/homebrew/bin/claude"),
    ]
    usable = sorted(str(place) for place in places if os.access(place, os.X_OK))
    return usable[-1] if usable else None


def _claude_code_client() -> Client:
    file = _home() / ".claude.json"

    def servers() -> dict[str, Any]:
        return _read_json(file, "mcpServers").get("mcpServers") or {}

    def state() -> State:
        entered = servers().get(NAME, {})
        program, *arguments = _command()
        same = entered.get("command") == program and entered.get("args") == arguments
        return State.ENTERED if same and OLD_NAME not in servers() else State.MISSING

    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        program = _claude_program()
        assert program is not None
        return subprocess.run(
            [program, "mcp", *arguments], capture_output=True, text=True, check=False
        )

    def enter() -> None:
        known = servers()
        _backup(file)
        for name in (NAME, OLD_NAME):
            if name in known:
                run("remove", name, "--scope", "user")
        added = run("add", NAME, "--scope", "user", "--transport", "stdio", "--", *_command())
        if added.returncode != 0 or state() is not State.ENTERED:
            told = (added.stderr or added.stdout).strip().splitlines()[-1:] or ["ohne Meldung"]
            raise Rejection(Code.CONFIG_UNREADABLE, f"claude mcp add ist fehlgeschlagen: {told[0]}")

    installed = lambda: _claude_program() is not None  # noqa: E731
    hint = "Eine neue Claude-Code-Sitzung öffnen."
    return Client("claude-code", "Claude Code", hint, installed, state, enter, file)


# --- the list --------------------------------------------------------------------------------


def clients() -> list[Client]:
    """The five AIs, in the order the settings page shows them."""
    chat = _config(
        "Claude", "claude_desktop_config.json", windows=("Claude", "claude_desktop_config.json")
    )
    vscode = _config("Code", "User", "mcp.json", windows=("Code", "User", "mcp.json"))
    return [
        _claude_code_client(),
        _json_client(
            "claude-chat",
            "Claude Chat",
            "Die Claude-App ganz beenden, neu öffnen und einen neuen Chat beginnen.",
            file=chat,
            section="mcpServers",
            app="Claude.app",
            extra={},
        ),
        _codex_client(),
        _json_client(
            "cursor",
            "Cursor",
            "Cursor neu starten.",
            file=_home() / ".cursor" / "mcp.json",
            section="mcpServers",
            app="Cursor.app",
            extra={},
        ),
        _json_client(
            "vscode",
            "VS Code",
            "VS Code neu starten.",
            file=vscode,
            section="servers",
            app="Visual Studio Code.app",
            extra={"type": "stdio"},
        ),
    ]


def key_of(who: str) -> str | None:
    """The key of the AI in the list that a connected AI is, by how it names itself."""
    name = who.lower()
    return next(
        (key for key, names in _KNOWN_AS.items() if any(known in name for known in names)), None
    )


def state(client: Client) -> State:
    """Whether the door is entered with an AI. Entered means: `darkcad` is there, `freecad` not."""
    return client.state() if client.installed() else State.NOT_INSTALLED


def find(key: str) -> Client:
    known = {client.key: client for client in clients()}
    if key not in known:
        raise Rejection(
            Code.WRONG_ARGUMENT, f"Die KI „{key}“ gibt es nicht. Es gibt: {', '.join(known)}."
        )
    return known[key]


def enter(client: Client) -> str:
    """Enters the door with an AI. Returns what to do so that the AI sees it."""
    if not client.installed():
        raise Rejection(Code.CONFIG_UNREADABLE, f"{client.label} ist nicht installiert.")
    if client.state() is State.ENTERED:
        return f"{client.label}: schon eingetragen."
    client.enter()
    return f"{client.label}: eingetragen. {client.hint}"


def enter_once(client: Client, request: Request) -> Receipt:
    """Enters the door with an AI as a command of the interface: once, with a receipt."""

    def plan() -> str:
        if not client.installed():
            raise Rejection(Code.CONFIG_UNREADABLE, f"{client.label} ist nicht installiert.")
        return State.ENTERED.value

    def apply(_planned: str) -> None:
        if client.state() is not State.ENTERED:
            client.enter()

    change = Change(
        action="KI eintragen",
        target=client.key,
        locks=(f"client-{client.key}",),
        current=lambda: state(client).value,
        plan=plan,
        apply=apply,
        is_done=lambda planned: state(client).value == planned,
        describe=lambda _planned: f"{client.label} eingetragen. {client.hint}",
    )
    return commands.run(request, change)


def play_back(client: Client) -> str:
    """Puts the latest copy of the configuration file of an AI back in its place."""
    copies = sorted(client.file.parent.glob(f"{client.file.name}{_BACKUP}*")) if client.file else []
    if client.file is None or not copies:
        raise Rejection(
            Code.CONFIG_UNREADABLE, f"Für {client.label} gibt es keine Sicherungskopie."
        )
    files.write(client.file, copies[-1].read_bytes())
    return f"{client.label}: {copies[-1].name} zurückgespielt."


def _backup(file: Path) -> None:
    """A copy of the file as it is, beside it, before DarkCAD writes."""
    if file.exists():
        files.copy(file, file.with_name(f"{file.name}{_BACKUP}{time.strftime('%Y%m%d-%H%M%S')}"))
