"""The sessions of the AIs, in the app data: who is connected, in which role, to which revision.

Every `darkcad mcp` is one session. It keeps a small file and holds a lock of the operating
system for as long as it lives. A session whose lock is free has ended, however it ended.
"""

import json
import secrets
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from darkcad.domain import history
from darkcad.domain.door import Role
from darkcad.state import locks
from darkcad.state.appdata import app_data_dir
from darkcad.store import files

_SESSIONS = "sessions"
_TICKETS = "tickets"
_ACTIVE = "active.json"


@dataclass(frozen=True)
class Session:
    """One connected AI."""

    id: str
    role: Role
    # The AI as it names itself when it connects.
    who: str
    since: datetime
    # The history file this session writes into, in every revision it opens.
    history_file: str
    # The revision it has opened, with the count of takeovers it has seen there. A session is
    # bound to that count: after the next takeover it has to open again.
    project: int | None = None
    revision: int | None = None
    takeovers: int = 0
    last_call: datetime | None = None
    # Why it works no further, once the check after a run of Python has found a violation.
    stopped: str | None = None


@dataclass(frozen=True)
class Active:
    """The revision that is active in the CAD program."""

    project: int
    revision: int
    # Goes up with every takeover, by an AI or by the user.
    takeovers: int
    # The session of the constructor who holds it. `None` once the user has taken it in the app.
    constructor: str | None


def start(role: Role, who: str, now: datetime, history_file: str = "") -> Session:
    """A new session. Its process takes the lock `locks.session(id)` and holds it.

    It writes into a history file of its own, unless it is given one: a session of the AI
    window writes into the file of its conversation.
    """
    new = Session(
        id=secrets.token_hex(8),
        role=role,
        who=" ".join(who.split()) or "KI",
        since=now,
        history_file=history_file,
    )
    if not history_file:
        new = replace(new, history_file=history.file_name(now, new.who))
    save(new)
    return new


def save(session: Session) -> None:
    kept = asdict(session) | {
        "role": session.role.value,
        "since": session.since.isoformat(),
        "last_call": session.last_call.isoformat() if session.last_call else None,
    }
    files.write(_file(session.id), json.dumps(kept, ensure_ascii=False).encode())


def find(session_id: str) -> Session | None:
    """A session by its id, if it still lives."""
    content = files.read(_file(session_id))
    if content is None or locks.is_free(locks.session(session_id)):
        return None
    kept = json.loads(content)
    last_call = kept["last_call"]
    return Session(
        **kept
        | {
            "role": Role(kept["role"]),
            "since": datetime.fromisoformat(kept["since"]),
            "last_call": datetime.fromisoformat(last_call) if last_call else None,
        }
    )


def living() -> list[Session]:
    """Every session that lives. What ended sessions have left behind is cleared away."""
    folder = app_data_dir() / _SESSIONS
    found = []
    for kept in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        session = find(kept.stem)
        if session is None:
            files.remove(kept)
        else:
            found.append(session)
    return found


def active() -> Active | None:
    content = files.read(app_data_dir() / _ACTIVE)
    return Active(**json.loads(content)) if content is not None else None


def set_active(new: Active) -> None:
    """Notes the revision that is active now. The caller holds the lock of the CAD program."""
    files.write(app_data_dir() / _ACTIVE, json.dumps(asdict(new)).encode())


@dataclass(frozen=True)
class Ticket:
    """What DarkCAD decides about a session it starts itself."""

    role: Role
    # For a session of the AI window: the revision it belongs to for good, as project and
    # revision number, and the history file of its conversation.
    place: tuple[int, int] | None = None
    history_file: str = ""


def issue_ticket(ticket: Ticket) -> str:
    """A ticket DarkCAD hands to a session it starts itself, so that it gets this role.

    Without a ticket a session is a constructor: an AI from outside cannot choose its role.
    """
    name = secrets.token_hex(16)
    kept = {"role": ticket.role.value, "place": ticket.place, "history_file": ticket.history_file}
    files.write(app_data_dir() / _TICKETS / name, json.dumps(kept).encode())
    return name


def redeem(ticket: str) -> Ticket | None:
    """What a ticket stands for. A ticket counts once."""
    if not ticket.isalnum():
        return None
    file = app_data_dir() / _TICKETS / ticket
    content = files.read(file)
    files.remove(file)
    if content is None:
        return None
    kept = json.loads(content)
    place = (kept["place"][0], kept["place"][1]) if kept["place"] else None
    return Ticket(Role(kept["role"]), place, kept["history_file"])


def _file(session_id: str) -> Path:
    return app_data_dir() / _SESSIONS / f"{session_id}.json"
