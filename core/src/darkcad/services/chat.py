"""The AI window: its sessions, their conversation and their attachments (plan, section 5.5).

A session belongs to one revision for good and has one role. Everything that is said stands
in the history of that revision. Claude Code itself is run by the background service; here a
message is taken, written down and handed over.
"""

import hashlib
import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from darkcad.agents import claude_code
from darkcad.domain import history, version
from darkcad.domain.command import Receipt, Request
from darkcad.domain.door import Role
from darkcad.domain.history import Entry, Kind
from darkcad.domain.project import Revision
from darkcad.domain.rejection import Code, Rejection
from darkcad.services import commands, projects, release, revision_files
from darkcad.services import history as histories
from darkcad.services.commands import Change
from darkcad.state import chats, locks
from darkcad.state.chats import Attachment, Chat, Status

# What the entrances of the app need of a session, without reaching into the state themselves.
__all__ = ["Attachment", "Chat", "Status"]
from darkcad.store import files, layout
from darkcad.store import history as history_files

# The models a session can run on, as Claude Code names them. The first is the usual one.
MODELS = ("sonnet", "opus", "haiku")
USER, CLAUDE = "Du", "Claude"
_NEW_TITLE = "Neue Sitzung"
_TITLE_LENGTH = 48
MAX_ATTACHMENT = revision_files.MAX_ADDED
# A picture larger than this, in bytes or along its longer edge, is made smaller before it
# is sent. The original stays as it is.
_IMAGE_BYTES, _IMAGE_EDGE = 3_500_000, 2000
_TEXT_ENDINGS = ("txt", "md", "csv")
_IMAGE_ENDINGS = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"} | {
    "gif": "image/gif",
    "webp": "image/webp",
    "heic": "image/heic",
}
IMAGE, TEXT, FILE = "image", "text", "file"


@dataclass(frozen=True)
class Item:
    """One line of a conversation as the window shows it."""

    entry: Entry
    attachments: tuple[Attachment, ...] = ()


@dataclass(frozen=True)
class AiShown:
    """What is pushed about the AI window."""

    login: str
    login_detail: str
    program_version: str
    # The sessions with a run, each with the time it began.
    runs: tuple[tuple[str, datetime], ...]
    chats_version: str


# --- sessions ------------------------------------------------------------------------------


def find(chat_id: str) -> Chat:
    chat = chats.find(chat_id)
    if chat is None or chat.archived:
        raise Rejection(Code.UNKNOWN_CHAT, "Diese Sitzung gibt es nicht.")
    return chat


def _revision(chat: Chat) -> Revision:
    return projects.find(chat.project, chat.revision)


def _history_folder(chat: Chat) -> Path:
    return layout.revision_dir(commands.root(), _revision(chat)) / layout.HISTORY


def of_revision(revision: Revision) -> list[Chat]:
    """The sessions of a revision, the one changed last first."""
    place = (revision.project.number, revision.number)
    return [c for c in chats.every() if (c.project, c.revision) == place and not c.archived]


def _command(  # noqa: PLR0913
    action: str,
    target: str,
    key: str,
    make: Callable[[], str],
    request: Request,
    *,
    also: tuple[str, ...] = (),
    is_done: Callable[[], bool] = lambda: False,
) -> Receipt:
    """A command of the AI window. It needs no version: the request id alone makes a repeat
    harmless. What `make` returns is the result, if any.

    `also` names the locks `make` needs beyond the one of the session, so that all are taken
    in their order at once. `is_done` says whether an interrupted command had got that far.
    """
    done: list[str] = []

    def apply(_planned: str) -> None:
        done.append(make())

    change = Change(
        action=action,
        target=target,
        locks=(f"chat-{key}", *also),
        current=lambda: "",
        plan=lambda: key,
        apply=apply,
        is_done=lambda _planned: is_done(),
        describe=lambda planned: done[-1] if done and done[-1] else planned,
    )
    return commands.run(request, change)


def create(revision: Revision, role: Role, request: Request, now: datetime) -> Receipt:
    """A new session for a revision, with the role it keeps. The receipt names its id."""
    chat_id = "c" + hashlib.sha256(request.id.encode()).hexdigest()[:15]

    def make() -> str:
        if chats.find(chat_id) is None:
            file = history.file_name(now, f"{CLAUDE} {role.value}")
            place = (revision.project.number, revision.number)
            chats.save(Chat(chat_id, _NEW_TITLE, role, *place, file, now, MODELS[0]))
        return chat_id

    return _command("Sitzung anlegen", revision.identifier, chat_id, make, request)


def change(
    chat_id: str, request: Request, now: datetime, *, title: str = "", model: str = ""
) -> Receipt:
    """Renames a session or chooses its model."""
    chat = find(chat_id)
    if model and model not in MODELS:
        raise Rejection(Code.WRONG_ARGUMENT, f"Als Modell gibt es: {', '.join(MODELS)}.")
    new_title = " ".join(title.split())[:_TITLE_LENGTH]
    if not model and not new_title:
        raise Rejection(Code.WRONG_ARGUMENT, "Der Titel fehlt.")

    def make() -> str:
        if model:
            chats.keep(chat, now, model=model)
        else:
            chats.keep(chat, now, title=new_title)
        return ""

    return _command("Sitzung ändern", chat_id, chat_id, make, request)


def archive(chat_id: str, request: Request, now: datetime) -> Receipt:
    """Puts a session away. Its conversation stays in the history of its revision."""
    chat = find(chat_id)
    if chat.status is Status.WORKING:
        raise Rejection(Code.RUN_OPEN, "In dieser Sitzung läuft ein Auftrag. Erst abbrechen.")

    def make() -> str:
        chats.keep(chat, now, archived=True)
        return ""

    return _command("Sitzung ablegen", chat_id, chat_id, make, request)


# --- the conversation ----------------------------------------------------------------------


def note(chat: Chat, kind: Kind, who: str, text: str, now: datetime) -> None:
    """Writes one line of a conversation into the history file of its session."""
    histories.record(_revision(chat), chat.history_file, history.entry(now, kind, who, text))


def _refuse_unless_signed_in() -> None:
    kept = chats.login()
    if kept is not None and kept[0] != claude_code.LoginState.SIGNED_IN.value:
        raise Rejection(Code.NOT_SIGNED_IN, kept[1])


def prompt(chat_id: str, text: str, request: Request, now: datetime) -> Receipt:
    """Takes a message for Claude: writes it into the history and hands it to the service."""
    chat = find(chat_id)
    said = text.strip()
    if chat.status is Status.WORKING:
        raise Rejection(Code.RUN_OPEN, "In dieser Sitzung läuft schon ein Auftrag.")
    if not said and not chat.pending:
        raise Rejection(Code.WRONG_ARGUMENT, "Die Nachricht ist leer.")
    _refuse_unless_signed_in()

    def make() -> str:
        for attached in chat.pending:
            note(chat, Kind.ATTACHMENT, USER, json.dumps(_kept(attached), ensure_ascii=False), now)
        note(chat, Kind.PROMPT, USER, said, now)
        job = {"text": said, "attachments": [_kept(a) for a in chat.pending]} | {
            "request": request.id
        }
        chats.give_job(chat.id, job)
        title = " ".join(said.split())[:_TITLE_LENGTH] if chat.title == _NEW_TITLE else chat.title
        chats.keep(chat, now, status=Status.WORKING, pending=(), title=title or chat.title)
        return ""

    # The message goes into the history of the revision: its lock is taken with the others.
    return _command(
        "Auftrag",
        chat_id,
        f"{chat_id}-{request.id}",
        make,
        request,
        also=(locks.revision(_revision(chat)),),
        is_done=lambda: chats.jobs().get(chat.id, {}).get("request") == request.id,
    )


def stop(chat_id: str) -> str:
    """Asks the background service to end the run of a session."""
    chat = find(chat_id)
    if chat.status is not Status.WORKING:
        raise Rejection(Code.WRONG_ARGUMENT, "In dieser Sitzung läuft kein Auftrag.")
    chats.ask_to_stop(chat.id)
    return "Der Auftrag wird abgebrochen."


def sign(direction: str) -> str:
    """Asks the background service to start the sign-in or sign-out of Claude Code itself."""
    chats.ask_to_sign(direction)
    if direction == "login":
        return "Die Anmeldung von Claude Code öffnet sich im Browser. Dort mit dem Abo anmelden."
    return "Claude Code wird abgemeldet."


def _kept(attached: Attachment) -> dict[str, object]:
    return {"name": attached.name, "art": attached.kind, "groesse": attached.size} | {
        "typ": attached.media_type
    }


def attachment_of(told: Mapping[str, object]) -> Attachment:
    """An attachment as it stands in the history and in a job."""
    size = told["groesse"]
    assert isinstance(size, int)
    return Attachment(str(told["name"]), str(told["art"]), size, str(told.get("typ", "")))


def transcript(chat_id: str, offset: int, limit: int) -> tuple[list[Item], int, list[Attachment]]:
    """The newest lines of a conversation after skipping `offset`, the oldest of them first,
    how many lines there are, and the attachments that wait for the next message."""
    chat = find(chat_id)
    items: list[Item] = []
    attached: list[Attachment] = []
    for entry in history_files.read_file(_history_folder(chat), chat.history_file):
        if entry.kind is Kind.ATTACHMENT:
            attached.append(attachment_of(json.loads(entry.text)))
            continue
        items.append(Item(entry, tuple(attached) if entry.kind is Kind.PROMPT else ()))
        attached = []
    end = max(len(items) - offset, 0)
    return items[max(end - limit, 0) : end], len(items), list(chat.pending)


def earlier_messages(chat: Chat) -> list[claude_code.Earlier]:
    """What was said in a conversation before its latest message, for the next run."""
    items, _, _ = transcript(chat.id, 0, 10**9)
    spoken = [i for i in items if i.entry.kind in (Kind.PROMPT, Kind.ANSWER)]
    names = {Kind.PROMPT: "Benutzer", Kind.ANSWER: CLAUDE}
    said = [
        claude_code.Earlier(names[i.entry.kind], i.entry.text, len(i.attachments)) for i in spoken
    ]
    # The latest one is the message of this run itself.
    return said[:-1] if spoken and spoken[-1].entry.kind is Kind.PROMPT else said


# --- attachments ---------------------------------------------------------------------------


def _image_type(content: bytes) -> str:
    """The kind of picture the bytes really are, by how they begin. Empty for none."""
    starts = {
        b"\x89PNG\r\n\x1a\n": "image/png",
        b"\xff\xd8": "image/jpeg",
        b"GIF87a": "image/gif",
        b"GIF89a": "image/gif",
    }
    found = next((kind for start, kind in starts.items() if content.startswith(start)), "")
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        found = "image/webp"
    if content[4:8] == b"ftyp" and content[8:12] in (b"heic", b"heix", b"mif1", b"msf1"):
        found = "image/heic"
    return found


def _is_text(content: bytes) -> bool:
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return not any(ord(c) < 32 and c not in "\n\r\t" for c in text)


def classify(name: str, content: bytes) -> tuple[str, str]:
    """What an attachment is: its kind and its media type. A file must really have the
    format it claims by its name."""
    ending = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    real = _image_type(content)
    claimed = _IMAGE_ENDINGS.get(ending)
    if claimed is not None and real != claimed:
        raise Rejection(
            Code.ATTACHMENT_REFUSED,
            f"{name} ist kein {ending.upper()}-Bild: Der Inhalt passt nicht zum Namen.",
        )
    if claimed is not None:
        return IMAGE, real
    if ending in _TEXT_ENDINGS:
        if not _is_text(content):
            raise Rejection(Code.ATTACHMENT_REFUSED, f"{name} ist kein Text in UTF-8.")
        return TEXT, "text/plain"
    return FILE, ""


def _stored(chat: Chat, name: str) -> Path:
    """Where a picture or a text of a conversation lies, inside the history."""
    return _history_folder(chat) / layout.ATTACHMENTS / f"{chat.id}-{name}"


def add_attachment(
    chat_id: str, name: str, content: bytes, request: Request, now: datetime
) -> Receipt:
    """Takes a file for the next message. A picture or a text belongs to the conversation;
    every other file goes into Inputs/, and Claude is told its name and place."""
    chat = find(chat_id)
    revision = _revision(chat)
    plain = revision_files.clean_name(name)
    if not 0 < len(content) <= MAX_ATTACHMENT:
        raise Rejection(
            Code.FILE_TOO_LARGE,
            f"{plain}: Ein Anhang hat 1 Byte bis {MAX_ATTACHMENT // (1024 * 1024)} MB.",
        )
    kind, media_type = classify(plain, content)

    def apply(_planned: str) -> None:
        release.refuse_if_locked(commands.root(), revision)
        if kind == FILE:
            revision_files.put_input(revision, plain, content, now)
        else:
            files.write(_stored(chat, plain), content)
        attached = Attachment(plain, kind, len(content), media_type)
        others = tuple(a for a in chat.pending if a.name != plain)
        chats.keep(chat, now, pending=(*others, attached))

    adding = Change(
        action="Anhang",
        target=f"{chat_id}/{plain}",
        locks=(locks.revision(revision),),
        prepare=lambda: release.recover(revision),
        current=lambda: "",
        plan=lambda: files.checksum_of(content),
        apply=apply,
        is_done=lambda _planned: False,
        describe=lambda _planned: plain,
        details={"sha256": files.checksum_of(content)},
    )
    return commands.run(request, adding)


def remove_attachment(chat_id: str, name: str, request: Request, now: datetime) -> Receipt:
    """Takes a waiting attachment away again. A file that went into Inputs/ stays there."""
    chat = find(chat_id)
    waiting = next((a for a in chat.pending if a.name == name), None)
    if waiting is None:
        raise Rejection(Code.UNKNOWN_FILE, f"{name} wartet nicht als Anhang.")

    def make() -> str:
        if waiting.kind != FILE:
            files.remove(_stored(chat, name))
        chats.keep(chat, now, pending=tuple(a for a in chat.pending if a.name != name))
        return ""

    return _command("Anhang entfernen", f"{chat_id}/{name}", chat_id, make, request)


def read_attachment(chat_id: str, name: str) -> bytes:
    """A picture or a text of a conversation, for the window."""
    chat = find(chat_id)
    plain = revision_files.clean_name(name)
    content = files.read(_stored(chat, plain))
    if content is None:
        raise Rejection(Code.UNKNOWN_FILE, f"Den Anhang {plain} gibt es nicht.")
    return content


def sendable(chat: Chat, attached: Attachment) -> claude_code.Part:
    """An attachment as it goes to Claude. A picture Anthropic would not take is made smaller
    or turned into JPEG first; the stored original is left alone."""
    content = files.read(_stored(chat, attached.name))
    if content is None:
        raise Rejection(Code.UNKNOWN_FILE, f"Der Anhang {attached.name} liegt nicht mehr vor.")
    if attached.kind == TEXT:
        return claude_code.Part(attached.name, attached.media_type, content)
    fits = attached.media_type != "image/heic" and len(content) <= _IMAGE_BYTES
    if fits:
        return claude_code.Part(attached.name, attached.media_type, content)
    return claude_code.Part(attached.name, "image/jpeg", _as_small_jpeg(attached.name, content))


def _as_small_jpeg(name: str, content: bytes) -> bytes:
    """The picture as JPEG with a bounded edge, made by the tool the Mac brings along."""
    tool = shutil.which("sips")
    if tool is None:
        raise Rejection(
            Code.ATTACHMENT_REFUSED,
            f"{name} ist zu groß oder ein HEIC-Bild und lässt sich auf diesem System nicht "
            "umwandeln. Bitte als JPEG oder PNG bis 3,5 MB anhängen.",
        )
    with tempfile.TemporaryDirectory(prefix="darkcad-") as scratch:
        source, target = Path(scratch) / "bild", Path(scratch) / "bild.jpg"
        files.write(source, content)
        convert = [tool, "-s", "format", "jpeg", "-Z", str(_IMAGE_EDGE), str(source)]
        made = subprocess.run([*convert, "--out", str(target)], capture_output=True, check=False)
        small = files.read(target)
    if made.returncode != 0 or small is None:
        raise Rejection(Code.ATTACHMENT_REFUSED, f"{name} ließ sich nicht umwandeln.")
    return small


# --- what is pushed ------------------------------------------------------------------------


def shown() -> AiShown:
    kept = chats.login() or (claude_code.LoginState.UNKNOWN.value, "")
    every = chats.every()
    parts = {}
    for chat in every:
        waiting = ",".join(a.name for a in chat.pending)
        flags = f"{chat.status.value}/{int(chat.archived)}/{chat.title}/{chat.model}/{waiting}"
        parts[chat.id] = f"{chat.updated.isoformat()}/{flags}"
    return AiShown(
        login=kept[0],
        login_detail=kept[1],
        program_version=claude_code.pin().version,
        runs=tuple((c.id, c.updated) for c in every if c.status is Status.WORKING),
        chats_version=version.of_parts(parts) if parts else "",
    )
