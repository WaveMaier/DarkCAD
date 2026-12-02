"""The runs of the AI window: the part of the background service that starts Claude Code.

A message waits as a job in the app data. The service takes it up when the app data change,
runs Claude Code for it and writes what Claude answers into the history. When the app ends,
its runs end with it; a job that is still there at the next start is noted as cancelled.
"""

import sys
import threading
import time
from datetime import datetime

from darkcad.agents import claude_code
from darkcad.domain.door import Role
from darkcad.domain.history import Kind
from darkcad.domain.rejection import Code, Rejection
from darkcad.services import chat, commands, projects, release, rules
from darkcad.services.door import CHECKER_INSTRUCTIONS, INSTRUCTIONS, TICKET_ENV
from darkcad.state import appdata, chats
from darkcad.state.chats import Chat, Status
from darkcad.state.sessions import Ticket, issue_ticket
from darkcad.store import layout

# The earlier messages a run is given, in bytes of text. Whole messages, the newest first.
_HISTORY_BYTES = 60_000
_WRITER = "DarkCAD"
# How often a line is tried to be written while somebody else holds the lock of the revision.
_WRITE_TRIES = 30
_BY_USER = "Vom Benutzer abgebrochen."
_APP_ENDED = "Der Auftrag wurde abgebrochen, weil die App beendet wurde."


def _now() -> datetime:
    return datetime.now().astimezone()


def _write(session: Chat, kind: Kind, who: str, text: str) -> None:
    """Writes a line of the conversation. A lock that is taken is waited out: CAD Lock holds
    the revision for as long as it makes the outputs."""
    for _ in range(_WRITE_TRIES):
        try:
            chat.note(session, kind, who, text, _now())
        except Rejection as refused:
            if refused.code is not Code.BUSY:
                raise
        else:
            return
    print(f"history of {session.id} not written: {text[:200]}", file=sys.stderr)


def _system(session: Chat) -> str:
    """What every run is told: its role, its project, the rules in their wording, the state."""
    revision = projects.find(session.project, session.revision)
    state = release.state(revision)
    wording = []
    for name, scope in rules.scopes_of(revision).items():
        listed = [f"{n}. {rule}" for n, rule in enumerate(rules.read(scope)[0], 1)]
        wording.append(f"{name}:\n" + ("\n".join(listed) or "keine"))
    inputs = layout.revision_dir(commands.root(), revision) / layout.INPUTS
    role = INSTRUCTIONS if session.role is Role.CONSTRUCTOR else CHECKER_INSTRUCTIONS
    return "\n\n".join(
        [
            f"Du arbeitest im KI-Fenster von DarkCAD in der Rolle {session.role.value} am "
            f"Projekt {revision.identifier} (Rubrik {revision.project.rubrik.value}). Du "
            f"erreichst FreeCAD nur über die Werkzeuge des MCP-Servers {claude_code.SERVER}. "
            "Was sie nicht können, kannst du nicht. Öffne zuerst das Projekt: "
            f"darkcad_projekt_oeffnen mit nummer {revision.project.number} und revision "
            f"{revision.number}. Antworte auf Deutsch.",
            role,
            "Die Regeln, verbindlich, im Wortlaut:\n\n" + "\n\n".join(wording),
            f"Stand: {'gesperrt (CAD Lock), nur ansehen und fragen' if state.locked else 'offen'}. "
            f"Dateien in Inputs liegen unter {inputs}.",
        ]
    )


class Runner:
    """Runs Claude Code for every message that waits, one run per session at a time."""

    def __init__(self) -> None:
        self._fixed = claude_code.pin()
        self._where = claude_code.paths(appdata.app_data_dir(), self._fixed)
        self._lock = threading.Lock()
        self._runs: dict[str, claude_code.Run | None] = {}
        self._threads: list[threading.Thread] = []
        self._signing: threading.Thread | None = None
        self._stopping = False

    def start(self) -> None:
        """What a service that ended has left: its jobs are noted as cancelled, never run
        again by themselves. Then the sign-in is read once."""
        for chat_id in chats.jobs():
            session = chats.find(chat_id)
            if session is not None:
                _write(session, Kind.NOTE, _WRITER, _APP_ENDED)
                chats.keep(session, _now(), status=Status.FAILED)
            chats.end_job(chat_id)
        # Asking Claude Code takes its time. The service does not wait for it with its start.
        threading.Thread(target=self._read_login, daemon=True).start()

    def _read_login(self) -> None:
        login = claude_code.login(self._where, self._fixed)
        chats.keep_login(login.state.value, login.detail)

    def look(self) -> None:
        """Called whenever the app data have changed: takes up new jobs, ends the runs the
        user wants to end, starts a sign-in that was asked for."""
        if self._stopping:
            return
        self._sign(chats.take_sign())
        asked_to_stop = chats.stops()
        with self._lock:
            for chat_id, run in self._runs.items():
                if chat_id in asked_to_stop and run is not None:
                    run.cut(_BY_USER)
            new = [(i, job) for i, job in chats.jobs().items() if i not in self._runs]
            for chat_id, job in new:
                self._runs[chat_id] = None
                thread = threading.Thread(target=self._work, args=(chat_id, job))
                self._threads.append(thread)
                thread.start()

    def _sign(self, direction: str | None) -> None:
        if direction is None or (self._signing is not None and self._signing.is_alive()):
            return

        def wait_for_it() -> None:
            # Claude Code opens the page of Anthropic and ends when the user is done there.
            try:
                claude_code.check_binary(self._where, self._fixed)
                claude_code.sign(self._where, direction).wait()
            except (claude_code.AgentError, OSError):
                pass  # The state read next says what is missing.
            self._read_login()

        self._signing = threading.Thread(target=wait_for_it, daemon=True)
        self._signing.start()

    def stop(self) -> None:
        """The app ends: every run ends with it."""
        self._stopping = True
        with self._lock:
            for run in self._runs.values():
                if run is not None:
                    run.cut(_APP_ENDED)
        for thread in self._threads:
            thread.join()

    def _work(self, chat_id: str, job: dict[str, object]) -> None:
        session = chats.find(chat_id)
        try:
            if session is not None:
                failed = self._run(session, job)
                chats.keep(
                    chats.find(chat_id) or session,
                    _now(),
                    status=Status.FAILED if failed else Status.IDLE,
                )
        finally:
            chats.end_job(chat_id)
            with self._lock:
                del self._runs[chat_id]

    def _run(self, session: Chat, job: dict[str, object]) -> bool:
        """One run. Returns whether it failed. Everything it finds goes into the history."""
        try:
            run = self._started(session, job)
        except (Rejection, claude_code.AgentError, OSError) as refused:
            text = refused.text if isinstance(refused, Rejection) else str(refused)
            _write(session, Kind.FAILURE, _WRITER, text)
            return True
        with self._lock:
            self._runs[session.id] = run
        if self._stopping:
            run.cut(_APP_ENDED)
        done: claude_code.Done | None = None
        began = time.monotonic()
        for event in run.events():
            match event:
                case claude_code.Text(text):
                    _write(session, Kind.ANSWER, chat.CLAUDE, text)
                case claude_code.Note(text):
                    _write(session, Kind.NOTE, _WRITER, text)
                case claude_code.Done():
                    done = event
        cut, errors = run.close()
        took = f"{int(time.monotonic() - began)} s"
        if cut is not None:
            _write(session, Kind.NOTE, _WRITER, cut)
            return cut != _BY_USER
        if done is None:
            ended = f"{claude_code.NAME} hat ohne Ergebnis geendet. {errors}".strip()
            _write(session, Kind.FAILURE, _WRITER, ended)
            return True
        if done.failed:
            _write(session, Kind.FAILURE, _WRITER, f"Der Auftrag ist fehlgeschlagen: {done.detail}")
            return True
        _write(session, Kind.NOTE, _WRITER, f"Fertig: {done.turns} Schritte in {took}.")
        return False

    def _started(self, session: Chat, job: dict[str, object]) -> claude_code.Run:
        """Checks everything a run needs and starts it. Nothing starts unless the sign-in is
        the one with the subscription."""
        login = claude_code.login(self._where, self._fixed)
        chats.keep_login(login.state.value, login.detail)
        if not login.may_run:
            raise Rejection(Code.NOT_SIGNED_IN, login.detail)
        place = (session.project, session.revision)
        ticket = issue_ticket(Ticket(session.role, place, session.history_file))
        door = claude_code.door_command()
        mcp = claude_code.mcp_config(door, {TICKET_ENV: ticket} | claude_code.passed_on())
        waiting = [chat.attachment_of(kept) for kept in _listed(job.get("attachments"))]
        parts = [chat.sendable(session, a) for a in waiting if a.kind != chat.FILE]
        put = [a.name for a in waiting if a.kind == chat.FILE]
        said = str(job.get("text") or "")
        if put:
            said += f"\n\nDiese Dateien liegen jetzt in Inputs des Projekts: {', '.join(put)}."
        text, left_out = claude_code.prompt_text(
            chat.earlier_messages(session), said, _HISTORY_BYTES
        )
        if left_out:
            _write(
                session,
                Kind.NOTE,
                _WRITER,
                f"Der Verlauf ist zu lang: Die ältesten {left_out} Nachrichten sieht Claude "
                "nicht mehr.",
            )
        args = claude_code.run_args(session.model, mcp, _system(session), bool(parts))
        message = claude_code.stream_input(text, parts) + "\n" if parts else text
        return claude_code.Run(self._where, args, message, self._where.work_root / session.id)


def _listed(kept: object) -> list[dict[str, object]]:
    return [one for one in kept if isinstance(one, dict)] if isinstance(kept, list) else []
