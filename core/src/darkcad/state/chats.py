"""The sessions of the AI window, kept in the app data.

A session belongs to one revision for good and has one role. Its conversation stands in the
history of the revision; here stands only what the window needs beside it: title, state, the
attachments that wait for the next message, and the jobs the background service takes up.
"""

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from enum import Enum
from pathlib import Path

from darkcad.domain.door import Role
from darkcad.state.appdata import app_data_dir
from darkcad.store import files

_FOLDER = "chats"
_JOBS = "jobs"
_STOPS = "stops"
_SIGN = "sign"
# The session records are the files that end in .json; these two carry no such ending.
_LOGIN = "login"


class Status(Enum):
    IDLE = "idle"
    WORKING = "working"
    FAILED = "failed"


@dataclass(frozen=True)
class Attachment:
    """A file that goes with a message. `kind` is image, text or file."""

    name: str
    kind: str
    size: int
    media_type: str = ""


@dataclass(frozen=True)
class Chat:
    id: str
    title: str
    role: Role
    project: int
    revision: int
    # The file of its conversation in the history of its revision.
    history_file: str
    updated: datetime
    model: str
    status: Status = Status.IDLE
    archived: bool = False
    # The attachments that go with the next message.
    pending: tuple[Attachment, ...] = ()


def _folder(*below: str) -> Path:
    return app_data_dir().joinpath(_FOLDER, *below)


def save(chat: Chat) -> None:
    kept = asdict(chat) | {
        "role": chat.role.value,
        "status": chat.status.value,
        "updated": chat.updated.isoformat(),
    }
    files.write(_folder(f"{chat.id}.json"), json.dumps(kept, ensure_ascii=False).encode())


def find(chat_id: str) -> Chat | None:
    content = files.read(_folder(f"{chat_id}.json")) if chat_id.isalnum() else None
    if content is None:
        return None
    kept = json.loads(content)
    return Chat(
        **kept
        | {
            "role": Role(kept["role"]),
            "status": Status(kept["status"]),
            "updated": datetime.fromisoformat(kept["updated"]),
            "pending": tuple(Attachment(**one) for one in kept["pending"]),
        }
    )


def every() -> list[Chat]:
    """Every session, the one changed last first."""
    found = [find(kept.stem) for kept in _folder().glob("*.json")] if _folder().is_dir() else []
    return sorted((chat for chat in found if chat is not None), key=lambda c: c.updated)[::-1]


def keep(chat: Chat, now: datetime, **changed: object) -> Chat:
    """Saves a session with what has changed and the time of the change."""
    new = replace(chat, updated=now, **changed)  # type: ignore[arg-type]
    save(new)
    return new


# --- jobs: what the background service takes up ----------------------------------------------


def give_job(chat_id: str, job: Mapping[str, object]) -> None:
    """Hands a message to the background service. It runs Claude Code for it."""
    files.write(_folder(_JOBS, f"{chat_id}.json"), json.dumps(job, ensure_ascii=False).encode())


def jobs() -> dict[str, dict[str, object]]:
    """Every job that waits or runs, by its session."""
    folder = _folder(_JOBS)
    waiting = sorted(folder.glob("*.json")) if folder.is_dir() else []
    return {kept.stem: json.loads(kept.read_bytes()) for kept in waiting}


def end_job(chat_id: str) -> None:
    files.remove(_folder(_JOBS, f"{chat_id}.json"))
    files.remove(_folder(_STOPS, chat_id))


def ask_to_stop(chat_id: str) -> None:
    files.write(_folder(_STOPS, chat_id), b"")


def stops() -> set[str]:
    """The sessions whose run the user wants to end."""
    folder = _folder(_STOPS)
    return {kept.name for kept in folder.iterdir()} if folder.is_dir() else set()


def ask_to_sign(direction: str) -> None:
    """Asks the background service to start the sign-in or sign-out of Claude Code."""
    files.write(_folder(_SIGN), direction.encode())


def take_sign() -> str | None:
    """The sign-in or sign-out that was asked for, once."""
    asked = files.read(_folder(_SIGN))
    files.remove(_folder(_SIGN))
    return asked.decode() if asked is not None else None


def keep_login(state: str, detail: str) -> None:
    """Notes the sign-in state the background service has read last."""
    files.write(_folder(_LOGIN), json.dumps([state, detail]).encode())


def login() -> tuple[str, str] | None:
    kept = files.read(_folder(_LOGIN))
    if kept is None:
        return None
    state, detail = json.loads(kept)
    return str(state), str(detail)
