"""Claude Code as the AI window drives it (plan, section 5.5).

It is the unmodified program of Anthropic in one fixed version, checked by checksum and
signature. DarkCAD starts it once per message, without a window, in an empty environment with a
fixed list of variables, so that no API key, no token and no other endpoint gets in. It has no
tools of its own and one MCP server: the door. The user signs in once with the sign-in of
Claude Code itself; DarkCAD only reads the state and never sees the token.

This is the one file that knows how Claude Code is called. A new version of Claude Code is a
step of its own: enter it in `claude_code_pin.json`, run the tests.
"""

import base64
import hashlib
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any

from darkcad.store import files

NAME = "Claude Code"
# The name of the one MCP server of a run, and what it lets Claude call.
SERVER = "darkcad"
_PIN_FILE = Path(__file__).with_name("claude_code_pin.json")
_EFFORT = "high"
_MAX_TURNS = 40
# The most a single run may cost if it ever ran on a paid key. It runs on the subscription.
_MAX_BUDGET_USD = "5"
# Seconds a run may take, and seconds it gets to end by itself once it was asked to.
RUN_SECONDS = 30 * 60
_STOP_GRACE_SECONDS = 5
_STATUS_SECONDS = 30
_LOGIN_WARNING = timedelta(days=3)
_STDERR_KEPT = 2000
_CHUNK = 1024 * 1024
_ISO = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z$")
# The auth method Claude Code names for a sign-in with a Claude subscription.
_SUBSCRIPTION = "claude.ai"


class AgentError(Exception):
    """Why Claude Code cannot be used right now, in plain text."""


@dataclass(frozen=True)
class Pin:
    """The fixed version of Claude Code, its checksum and who has signed it."""

    version: str
    sha256: str
    team_id: str


def pin() -> Pin:
    kept = json.loads(_PIN_FILE.read_text(encoding="utf-8"))
    return Pin(kept["version"], kept["sha256"], kept["team_id"])


@dataclass(frozen=True)
class Paths:
    """Where Claude Code lies and works, all below the app data of DarkCAD."""

    binary: Path
    # Its own configuration folder: the sign-in of the AI window lives here, apart from the
    # Claude Code the user works with elsewhere.
    config_dir: Path
    work_root: Path
    home: Path


def paths(app_data: Path, fixed: Pin) -> Paths:
    program = "claude.exe" if sys.platform == "win32" else "claude"
    return Paths(
        binary=app_data / "claude-code" / (fixed.version or "-") / program,
        config_dir=app_data / "claude",
        work_root=app_data / "work",
        home=Path.home(),
    )


def environment(where: Paths) -> dict[str, str]:
    """The whole environment of every start of Claude Code: these six and nothing else.

    No name in it holds a key, a token or an endpoint. The switches keep it from updating
    itself and from traffic it does not need.
    """
    return {
        "HOME": str(where.home),
        "PATH": "/usr/bin:/bin",
        "CLAUDE_CONFIG_DIR": str(where.config_dir),
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "DISABLE_UPDATES": "1",
        "DISABLE_AUTOUPDATER": "1",
    }


def _make(folder: Path) -> None:
    files.make_folders(folder.parent, (folder.name,))


# --- the program ---------------------------------------------------------------------------


def _sha256(file: Path) -> str:
    digest = hashlib.sha256()
    with file.open("rb") as content:
        while chunk := content.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def check_binary(where: Paths, fixed: Pin) -> None:
    """Raises the problem if the program is not the fixed version, unchanged."""
    if not fixed.version or not fixed.sha256:
        raise AgentError(
            f"Für {NAME} ist noch keine feste Version eingetragen (claude_code_pin.json)."
        )
    try:
        seen = where.binary.lstat()
    except OSError as missing:
        raise AgentError(
            f"{NAME} {fixed.version} liegt nicht an seinem Ort: {where.binary}"
        ) from missing
    regular = where.binary.is_file() and not where.binary.is_symlink()
    if not regular or not seen.st_mode & 0o100 or seen.st_mode & 0o022:
        raise AgentError(f"{where.binary} ist kein Programm, das nur sein Besitzer ändern darf.")
    found = _sha256(where.binary)
    if found != fixed.sha256:
        raise AgentError(
            f"{where.binary} hat die Prüfsumme {found}, die feste Version {fixed.version} hat "
            f"{fixed.sha256}. DarkCAD startet nur das unveränderte Programm."
        )


def check_signature(where: Paths, fixed: Pin) -> None:
    """Raises the problem if the program is not signed by Anthropic. Checked on the Mac."""
    if sys.platform != "darwin":
        return
    signed_by = f'=anchor apple generic and certificate leaf[subject.OU] = "{fixed.team_id}"'
    checked = subprocess.run(
        ["/usr/bin/codesign", "--verify", "--strict", "-R", signed_by, str(where.binary)],
        env={"PATH": "/usr/bin:/bin"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    if checked.returncode != 0:
        raise AgentError(
            f"{where.binary} ist nicht vom Team {fixed.team_id} signiert: {checked.stderr.strip()}"
        )


# --- the sign-in ---------------------------------------------------------------------------


class LoginState(Enum):
    SIGNED_IN = "signed-in"
    NOT_SIGNED_IN = "not-signed-in"
    NOT_SUBSCRIPTION = "not-subscription"
    NOT_INSTALLED = "not-installed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Login:
    state: LoginState
    # One sentence for the window: what is missing, or until when the sign-in holds.
    detail: str

    @property
    def may_run(self) -> bool:
        """Nothing starts unless the sign-in is the one with the subscription."""
        return self.state is LoginState.SIGNED_IN


def _expiry(value: object) -> datetime | None:
    """When a sign-in ends: a number of seconds or milliseconds, or a time in ISO form."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        seconds = value / 1000 if value >= 100_000_000_000 else value
        return datetime.fromtimestamp(seconds, UTC)
    found = _ISO.match(value) if isinstance(value, str) else None
    if found is None:
        return None
    whole = datetime.fromisoformat(found[1]).replace(tzinfo=UTC)
    return whole + timedelta(milliseconds=int((found[2] or "0").ljust(3, "0")[:3]))


def login_of(status: str, now: datetime) -> Login:
    """What `claude auth status --json` says, as the state the window shows."""
    try:
        told = json.loads(status)
        signed_in, method = told["loggedIn"], told["authMethod"]
    except (ValueError, KeyError, TypeError):
        return Login(LoginState.UNKNOWN, "Der Anmeldezustand ließ sich nicht lesen.")
    if signed_in is not True:
        return Login(LoginState.NOT_SIGNED_IN, "Nicht angemeldet. Anmelden mit /login.")
    if method != _SUBSCRIPTION:
        return Login(
            LoginState.NOT_SUBSCRIPTION,
            f"Angemeldet mit {method}, nicht mit dem Claude-Abo. So startet nichts: /logout, "
            "dann /login.",
        )
    expires = _expiry(told.get("loginExpiresAt"))
    if expires is not None and expires <= now:
        return Login(LoginState.NOT_SIGNED_IN, "Die Anmeldung ist abgelaufen. Neu mit /login.")
    if expires is not None and expires - now <= _LOGIN_WARNING:
        local = expires.astimezone()
        return Login(
            LoginState.SIGNED_IN,
            f"Angemeldet mit dem Claude-Abo. Läuft ab am {local:%d.%m.%Y}: mit /login erneuern.",
        )
    return Login(LoginState.SIGNED_IN, "Angemeldet mit dem Claude-Abo.")


def login(where: Paths, fixed: Pin) -> Login:
    """The sign-in as it is right now. DarkCAD reads the state and nothing else."""
    try:
        check_binary(where, fixed)
        check_signature(where, fixed)
    except AgentError as problem:
        return Login(LoginState.NOT_INSTALLED, str(problem))
    try:
        asked = subprocess.run(
            [str(where.binary), "auth", "status", "--json"],
            env=environment(where),
            cwd=where.home,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=_STATUS_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return Login(LoginState.UNKNOWN, f"{NAME} hat den Anmeldezustand nicht genannt.")
    # The exit code says nothing: it is 1 when nobody is signed in.
    return login_of(asked.stdout, datetime.now(UTC))


def sign(where: Paths, direction: str) -> subprocess.Popen[bytes]:
    """Starts the sign-in or the sign-out of Claude Code itself: `login` or `logout`.

    Claude Code opens the page of Anthropic in the browser and keeps the token itself.
    DarkCAD has no sign-in window and never sees the token.
    """
    _make(where.config_dir)
    return subprocess.Popen(
        [str(where.binary), "auth", direction],
        env=environment(where),
        cwd=where.home,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


# --- one run -------------------------------------------------------------------------------


def mcp_config(command: Sequence[str], env: Mapping[str, str]) -> str:
    """The one MCP server of a run: the door, started with its ticket."""
    door = {"type": "stdio", "command": command[0], "args": list(command[1:]), "env": dict(env)}
    return json.dumps({"mcpServers": {SERVER: door}})


def run_args(model: str, mcp: str, system: str, with_attachments: bool) -> list[str]:
    """The arguments of a run. Every lock is here: no tool of its own, one MCP server, no
    foreign configuration, nothing that asks."""
    args = [
        "-p",
        *("--output-format", "stream-json"),
        "--verbose",
        *("--model", model),
        *("--effort", _EFFORT),
        *("--settings", '{"alwaysThinkingEnabled":true}'),
        *("--tools", ""),
        "--strict-mcp-config",
        *("--mcp-config", mcp),
        *("--allowedTools", f"mcp__{SERVER}"),
        *("--permission-mode", "dontAsk"),
        *("--permission-prompts", "none"),
        "--no-session-persistence",
        "--disable-slash-commands",
        "--restricted",
        *("--max-turns", str(_MAX_TURNS)),
        *("--max-budget-usd", _MAX_BUDGET_USD),
    ]
    if system:
        args += ["--append-system-prompt", system]
    if with_attachments:
        args += ["--input-format", "stream-json"]
    return args


@dataclass(frozen=True)
class Part:
    """An attachment that goes with a message: a picture or a text."""

    name: str
    media_type: str
    content: bytes

    @property
    def is_image(self) -> bool:
        return self.media_type.startswith("image/")


def stream_input(text: str, parts: Sequence[Part]) -> str:
    """A message with attachments as the one line Claude Code reads from its input."""
    content: list[dict[str, Any]] = [{"type": "text", "text": text}]
    for part in parts:
        if part.is_image:
            data = base64.b64encode(part.content).decode("ascii")
            source = {"type": "base64", "media_type": part.media_type, "data": data}
            content.append({"type": "image", "source": source})
        else:
            name = part.name.replace('"', "'")
            body = part.content.decode("utf-8", "replace")
            head = f'<attachment name="{name}" media_type="{part.media_type}">'
            content.append({"type": "text", "text": f"{head}\n{body}\n</attachment>"})
    return json.dumps({"type": "user", "message": {"role": "user", "content": content}})


@dataclass(frozen=True)
class Earlier:
    """An earlier message of the conversation: who wrote it, and how many attachments it had."""

    who: str
    text: str
    attachments: int = 0


def prompt_text(earlier: Sequence[Earlier], prompt: str, max_bytes: int) -> tuple[str, int]:
    """The message with the earlier ones of its conversation in front of it.

    Claude Code remembers nothing between two runs. Whole messages are taken, the newest
    first, up to a fixed size. Returns the text and how many earlier messages did not fit.
    """
    kept: list[str] = []
    used = 0
    for one in reversed(earlier):
        attached = f" (mit {one.attachments} Anhängen)" if one.attachments else ""
        block = f"[{one.who}{attached}]\n{one.text}\n\n"
        if used + len(block.encode()) > max_bytes:
            break
        kept.append(block)
        used += len(block.encode())
    left_out = len(earlier) - len(kept)
    if not kept:
        return prompt, left_out
    blocks = "".join(reversed(kept))
    return (
        f"<frueher-in-dieser-sitzung>\n{blocks}</frueher-in-dieser-sitzung>\n\n{prompt}",
        left_out,
    )


@dataclass(frozen=True)
class Text:
    """A piece of the answer."""

    text: str


@dataclass(frozen=True)
class Note:
    """Something the user should know about the run."""

    text: str


@dataclass(frozen=True)
class Done:
    """The result of a run. Without one the run has not ended properly."""

    failed: bool
    detail: str
    turns: int
    seconds: int


Event = Text | Note | Done


def _result(told: Mapping[str, Any]) -> Done:
    failed = told.get("is_error", True) is not False or told.get("subtype") != "success"
    errors = "; ".join(str(e) for e in told.get("errors") or [])
    result = told.get("result") if isinstance(told.get("result"), str) else ""
    detail = ": ".join(part for part in (str(told.get("subtype") or ""), errors, result) if part)
    return Done(
        failed,
        detail if failed else "",
        int(told.get("num_turns") or 0),
        int(told.get("duration_ms") or 0) // 1000,
    )


def events_of(line: str) -> list[Event]:
    """What one line of the output of a run says. A line that says nothing gives no event.

    Raises `ValueError` for a line that is no JSON object.
    """
    told = json.loads(line)
    if not isinstance(told, dict):
        raise ValueError("a line is no JSON object")
    kind = told.get("type")
    if kind == "system" and told.get("subtype") == "init":
        return [
            Note(f"Der MCP-Server {server.get('name', '?')} ist {server.get('status', 'unknown')}.")
            for server in told.get("mcp_servers") or []
            if server.get("status", "unknown") != "connected"
        ]
    if kind == "rate_limit_event":
        limited = (told.get("rate_limit_info") or {}).get("status") == "rejected"
        return [Note("Das Limit des Abos ist erreicht.")] if limited else []
    if kind == "assistant":
        blocks = (told.get("message") or {}).get("content") or []
        texts = [block.get("text", "") for block in blocks if block.get("type") == "text"]
        return [Text(text) for text in texts if text]
    if kind == "result":
        return [_result(told)]
    return []


class Run:
    """One run of Claude Code: started, read line by line, and ended in every case."""

    def __init__(self, where: Paths, args: Sequence[str], message: str, work_dir: Path) -> None:
        _make(work_dir)
        _make(where.config_dir)
        self._child = subprocess.Popen(
            [str(where.binary), *args],
            env=environment(where),
            cwd=work_dir,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._lines: queue.Queue[str | _Cut | None] = queue.Queue()
        self._stderr = b""
        self._started = time.monotonic()
        self._cut: str | None = None
        self._threads = [
            threading.Thread(target=self._write, args=(message.encode(),), daemon=True),
            threading.Thread(target=self._read, daemon=True),
            threading.Thread(target=self._read_errors, daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    def _write(self, message: bytes) -> None:
        assert self._child.stdin is not None
        try:
            self._child.stdin.write(message)
            self._child.stdin.close()
        except OSError:
            pass  # The run has ended before it read everything: its result says why.

    def _read(self) -> None:
        assert self._child.stdout is not None
        for line in self._child.stdout:
            self._lines.put(line.decode("utf-8", "replace"))
        self._lines.put(None)

    def _read_errors(self) -> None:
        assert self._child.stderr is not None
        self._stderr = self._child.stderr.read()[-_STDERR_KEPT:]

    def cut(self, why: str) -> None:
        """Asks the run to end, from any thread. `why` is what the history will say."""
        self._lines.put(_Cut(why))

    def _end(self, why: str) -> None:
        if self._cut is not None:
            return
        self._cut = why
        interrupt = signal.SIGINT if sys.platform != "win32" else signal.SIGTERM
        self._child.send_signal(interrupt)
        # A run that does not end by itself is ended the hard way.
        hard = threading.Timer(_STOP_GRACE_SECONDS, self._child.kill)
        hard.daemon = True
        hard.start()

    def events(self) -> Iterator[Event]:
        """Every event of the run, until its output ends. A run over its time is ended."""
        while True:
            left = RUN_SECONDS - (time.monotonic() - self._started)
            try:
                line = self._lines.get(timeout=max(left, 0.01) if self._cut is None else None)
            except queue.Empty:
                self._end(f"Zeitlimit: nach {RUN_SECONDS // 60} Minuten beendet.")
                continue
            if line is None:
                return
            if isinstance(line, _Cut):
                self._end(line.why)
                continue
            try:
                yield from events_of(line)
            except ValueError:
                yield Note(f"{NAME} hat eine Zeile geschrieben, die sich nicht lesen ließ.")

    def close(self) -> tuple[str | None, str]:
        """Waits for the end of the run. Returns why it was cut, if it was, and what it wrote
        to its error output last."""
        self._child.wait()
        for thread in self._threads:
            thread.join()
        return self._cut, self._stderr.decode("utf-8", "replace").strip()


@dataclass(frozen=True)
class _Cut:
    why: str


def door_command() -> list[str]:
    """How a run starts the door: this very program, with the command `mcp`."""
    frozen = getattr(sys, "frozen", False)
    return [sys.executable, "mcp"] if frozen else [sys.executable, "-m", "darkcad", "mcp"]


def passed_on() -> dict[str, str]:
    """What the door of a run needs from the environment of DarkCAD beyond its ticket: where
    a test run keeps its app data and its storage. An installed app sets neither."""
    names = ("DARKCAD_APP_DATA", "DARKCAD_ABLAGE")
    return {name: os.environ[name] for name in names if os.environ.get(name)}
