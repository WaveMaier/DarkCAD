"""The door as one session of an AI goes through it (plan, section 5.1).

An AI reaches the CAD program only here. Every call is checked first, passed on only if it may
pass, and written into the history. A refusal says in plain text what to do next.
"""

import json
import time
from collections.abc import Callable, Mapping
from contextlib import ExitStack
from dataclasses import replace
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

from darkcad import gate
from darkcad.connectors.base import Connector, ConnectorError, OpenDocument, Step, document_of
from darkcad.connectors.freecad import server
from darkcad.connectors.freecad.connector import FreecadConnector
from darkcad.domain import history
from darkcad.domain.door import Role, ToolClass
from darkcad.domain.history import Kind
from darkcad.domain.project import Revision
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.report import Result, RuleResult
from darkcad.gate import Call, Document, Situation
from darkcad.services import commands, measuring, projects, release
from darkcad.services import history as histories
from darkcad.state import appdata, connection, locks, sessions
from darkcad.state.sessions import Active, Session, Ticket
from darkcad.store import files, layout
from darkcad.store import projects as project_files

# The ticket DarkCAD gives to a session it starts itself, in the environment of its door. It
# decides the role of the session.
TICKET_ENV = "DARKCAD_MCP_TICKET"
# After this many seconds without a save, the next changing call saves the model first.
AUTOSAVE_SECONDS = 300

INSTRUCTIONS = (
    "DarkCAD ist die Tür zu FreeCAD. Zuerst darkcad_projekte und darkcad_projekt_oeffnen "
    "aufrufen: Die Antwort nennt die Regeln des Projekts im Wortlaut. Sie sind verbindlich. "
    "Danach stehen die Werkzeuge von FreeCAD bereit. Sie arbeiten immer am Modell des offenen "
    "Projekts. Das Material eines Teils trägt darkcad_material ein: Es steht dann in der "
    "Stückliste. Speichern geht mit darkcad_speichern. Am Ende mit darkcad_historie festhalten, "
    "was gewünscht war und was gemacht wurde. Wird ein Aufruf abgelehnt, sagt die Ablehnung, "
    "was als Nächstes zu tun ist."
)
CHECKER_INSTRUCTIONS = (
    "DarkCAD ist die Tür zu FreeCAD. Diese Sitzung ist der Prüfer: Sie prüft das gespeicherte "
    "Modell gegen alle Regeln und ändert nichts. Zuerst darkcad_projekte und "
    "darkcad_projekt_oeffnen aufrufen: Die Antwort nennt alle Regeln im Wortlaut. Gemessen "
    "wird mit den Werkzeugen darkcad_messen_*. Am Ende darkcad_pruefbericht abgeben: zu jeder "
    "Regel genau ein Ergebnis (erfüllt, nicht erfüllt oder nicht prüfbar) mit Begründung und, "
    "wo es einen gibt, dem Messwert. Die Freigabe löst nur der Benutzer aus."
)


def _tool(name: str, description: str, **properties: dict[str, object]) -> dict[str, object]:
    required = [key for key, schema in properties.items() if not schema.pop("optional", False)]
    schema = {"type": "object", "properties": properties, "required": required}
    return {"name": name, "description": description, "inputSchema": schema}


_NUMBER = {"type": "integer", "description": "Nummer des Projekts"}
_REVISION = {"type": "integer", "description": "Nummer der Revision, sonst die letzte"}
_FOR_BOTH = (
    _tool("darkcad_projekte", "Alle Projekte mit Rubrik, Revisionen und Sperrzustand."),
    _tool(
        "darkcad_projekt_oeffnen",
        "Öffnet ein Projekt und nennt Rubrik und alle Regeln im Wortlaut. Ohne diesen Aufruf "
        "geht kein Werkzeug von FreeCAD.",
        nummer=dict(_NUMBER),
        revision=dict(_REVISION, optional=True),
    ),
    _tool("darkcad_regeln", "Die Regeln des offenen Projekts im aktuellen Wortlaut."),
    _tool("darkcad_status", "Rolle, offenes Projekt, Sperrzustand und Stand des Prüfberichts."),
)
_FOR_THE_CONSTRUCTOR = (
    _tool("darkcad_speichern", "Speichert das Modell des offenen Projekts."),
    _tool(
        "darkcad_material",
        "Trägt das Material eines Teils am Modell ein. Es erscheint in der Stückliste der "
        "Explosionszeichnung.",
        teil={"type": "string", "description": "Name des Teils im Modell"},
        material={"type": "string", "description": "zum Beispiel „Messing 0,3 mm“"},
    ),
    _tool(
        "darkcad_historie",
        "Schreibt in Klartext in die Historie, was gewünscht war und was gemacht wurde.",
        text={"type": "string", "description": "Der Eintrag"},
    ),
)
_FOR_THE_CHECKER = (
    _tool(
        "darkcad_pruefbericht",
        "Gibt den Prüfbericht ab: zu jeder Regel genau ein Ergebnis mit Begründung.",
        ergebnisse={
            "type": "array",
            "description": "Je Regel ein Eintrag",
            "items": {
                "type": "object",
                "properties": {
                    "regeln": {"type": "string", "enum": ["Rubrik", "Projekt", "Zeichnungen"]},
                    "nummer": {"type": "integer"},
                    "ergebnis": {"type": "string", "enum": [r.value for r in Result]},
                    "begruendung": {"type": "string"},
                    "messwert": {"type": "string"},
                },
                "required": ["regeln", "nummer", "ergebnis", "begruendung"],
            },
        },
    ),
    *(
        _tool(
            measures.name,
            measures.description,
            **{name: dict(measuring.PART_ARGUMENT) for name in measures.arguments},
        )
        for measures in measuring.TOOLS
    ),
)


class Door:
    """One session of an AI at the door."""

    def __init__(
        self, connector: Connector, ticket: Ticket, who: str, clock: Callable[[], datetime]
    ) -> None:
        self._connector = connector
        self._clock = clock
        # A session of the AI window belongs to one revision for good.
        self._place = ticket.place
        role = ticket.role
        self._session = sessions.start(role, who, clock(), ticket.history_file)
        # Held for as long as the session lives: a session whose lock is free has ended.
        self._alive = ExitStack()
        self._alive.enter_context(
            locks.held((locks.session(self._session.id),), holder=self._session.who)
        )
        # The changing calls since the model was saved last: what is lost if FreeCAD ends now.
        self._unsaved: list[str] = []
        self._saved_at = time.monotonic()
        own = _FOR_THE_CONSTRUCTOR if role is Role.CONSTRUCTOR else _FOR_THE_CHECKER
        self._own = {str(tool["name"]): tool for tool in (*_FOR_BOTH, *own)}

    @property
    def session(self) -> Session:
        return self._session

    def instructions(self) -> str:
        """What an AI is told when it connects, by its role."""
        return INSTRUCTIONS if self._session.role is Role.CONSTRUCTOR else CHECKER_INSTRUCTIONS

    def tools(self) -> list[dict[str, object]]:
        """The tools this session is offered. The checker gets none of the CAD program."""
        offered = list(self._own.values())
        if self._session.role is Role.CONSTRUCTOR:
            offered += [
                {"name": tool.name, "description": tool.description, "inputSchema": tool.schema}
                for tool in self._connector.tools()
                if tool.tool_class is not ToolClass.BLOCKED
            ]
        return offered

    def call(self, tool: str, arguments: Mapping[str, object]) -> dict[str, Any]:
        """Runs one call and returns the answer for the AI. A refusal is an answer as well."""
        self._session = replace(self._session, last_call=self._clock())
        sessions.save(self._session)
        try:
            if tool.startswith("darkcad_"):
                return _text(self._own_tool(tool, arguments))
            return self._pass_on(tool, arguments)
        except Rejection as refusal:
            # Somebody else writes right now: nothing happened, and the history is theirs.
            if refusal.code is not Code.BUSY:
                self._note(Kind.REFUSAL, f"{tool}: {refusal.text}")
            return _text(refusal.text, failed=True)
        except ConnectorError as down:
            return _text(str(down), failed=True)

    def end(self) -> None:
        """The session is over. The CAD program keeps running."""
        self._connector.end()
        self._alive.close()

    # --- the tools of DarkCAD itself -----------------------------------------------------

    def _own_tool(self, tool: str, arguments: Mapping[str, object]) -> str:
        handlers: dict[str, Callable[[Mapping[str, object]], str]] = {
            "darkcad_projekte": self._projects,
            "darkcad_projekt_oeffnen": self._open,
            "darkcad_regeln": self._rules,
            "darkcad_status": self._status,
            "darkcad_speichern": self._save,
            "darkcad_material": self._material,
            "darkcad_historie": self._history,
            "darkcad_pruefbericht": self._report,
            **{measures.name: partial(self._measure, measures) for measures in measuring.TOOLS},
        }
        if tool not in handlers:
            raise Rejection(Code.TOOL_UNKNOWN, f"Das Werkzeug {tool} gibt es nicht.")
        if tool not in self._own:
            role = self._session.role.value
            raise Rejection(Code.WRONG_ROLE, f"{tool} steht der Rolle {role} nicht zu.")
        schema = self._own[tool]["inputSchema"]
        known = schema["properties"] if isinstance(schema, dict) else {}
        unknown = sorted(set(arguments) - set(known))
        if unknown:
            raise Rejection(
                Code.WRONG_ARGUMENT,
                f"{tool} kennt kein Argument {', '.join(unknown)}. Die Rolle einer Sitzung "
                "vergibt DarkCAD, nie die KI.",
            )
        return handlers[tool](arguments)

    def _projects(self, _arguments: Mapping[str, object]) -> str:
        listed = [
            {
                "nummer": project.number,
                "rubrik": project.rubrik.value,
                "name": project.name,
                "revisionen": [
                    {"revision": one.revision.number, "gesperrt": one.locked} for one in revisions
                ],
            }
            for project, revisions in projects.listing()
        ]
        return _json(listed)

    def _open(self, arguments: Mapping[str, object]) -> str:
        number, wanted = arguments.get("nummer"), arguments.get("revision")
        if not isinstance(number, int) or not isinstance(wanted, int | None):
            raise Rejection(Code.WRONG_ARGUMENT, "nummer und revision sind ganze Zahlen.")
        revision = projects.find(number, wanted)
        if self._place not in (None, (revision.project.number, revision.number)):
            mine = projects.find(*self._place)
            raise Rejection(
                Code.OTHER_PROJECT,
                f"Diese Sitzung gehört fest zu {mine.identifier}. Sie öffnet kein anderes "
                f"Projekt: darkcad_projekt_oeffnen mit nummer {mine.project.number} und "
                f"revision {mine.number} aufrufen.",
            )
        if self._session.role is Role.CHECKER:
            self._bind_checker(revision)
        else:
            self._bind_constructor(revision)
        return self._wording(revision)

    def _bind_checker(self, revision: Revision) -> None:
        place = (revision.project.number, revision.number)
        for other in sessions.living():
            same = (other.project, other.revision) == place and other.role is Role.CHECKER
            if same and other.id != self._session.id:
                raise Rejection(
                    Code.BUSY,
                    f"{other.who} prüft {revision.identifier} schon. An einer Revision arbeiten "
                    "höchstens ein Konstrukteur und ein Prüfer.",
                )
        self._bind(revision, takeovers=0)

    def _bind_constructor(self, revision: Revision) -> None:
        root = commands.root()
        holder = f"{self._session.who} öffnet {revision.identifier}"
        with locks.held((locks.FREECAD,), holder=holder):
            before = sessions.active()
            if before is not None and (before.project, before.revision) != (
                revision.project.number,
                revision.number,
            ):
                self._leave(root, before)
            takeovers = (before.takeovers if before is not None else 0) + 1
            place = (revision.project.number, revision.number)
            sessions.set_active(Active(*place, takeovers, self._session.id))
            self._bind(revision, takeovers)
            model = layout.model_file(root, revision)
            if document_of(self._connector.documents(), model) is None:
                self._connector.open_model(model, revision.identifier)
            self._unsaved.clear()
            self._saved_at = time.monotonic()

    def _leave(self, root: Path, before: Active) -> None:
        """Another revision was active: refuse if somebody works there, else put it away."""
        left = projects.find(before.project, before.revision)
        worker = sessions.find(before.constructor) if before.constructor else None
        documents = self._connector.documents()
        still_open = document_of(documents, layout.model_file(root, left))
        taken_by_user = before.constructor is None and still_open is not None
        if (worker is not None and worker.id != self._session.id) or taken_by_user:
            who = worker.who if worker is not None else "Der Benutzer"
            raise Rejection(
                Code.ACTIVE_ELSEWHERE,
                f"{who} arbeitet gerade an {left.identifier}. In FreeCAD ist immer nur eine "
                "Revision aktiv. Dieses Projekt erst öffnen, wenn dort niemand mehr arbeitet.",
            )
        if still_open is not None:
            if still_open.unsaved and not release.state(left).locked:
                self._connector.save(still_open.name, layout.model_file(root, left))
            self._connector.close(still_open.name)

    def _bind(self, revision: Revision, takeovers: int) -> None:
        self._session = replace(
            self._session,
            project=revision.project.number,
            revision=revision.number,
            takeovers=takeovers,
        )
        sessions.save(self._session)

    def _wording(self, revision: Revision) -> str:
        root = commands.root()
        state = release.state(revision)
        inputs = sorted(files.checksums(layout.revision_dir(root, revision) / layout.INPUTS))
        opened = {
            "projekt": revision.identifier,
            "rubrik": revision.project.rubrik.value,
            "rolle": self._session.role.value,
            "gesperrt": state.locked,
            "regeln": {
                name: text.splitlines()
                for name, text in project_files.wording(root, revision).items()
            },
            "inputs": inputs,
        }
        return _json(opened)

    def _rules(self, _arguments: Mapping[str, object]) -> str:
        return self._wording(self._revision())

    def _status(self, _arguments: Mapping[str, object]) -> str:
        status: dict[str, object] = {"rolle": self._session.role.value, "ki": self._session.who}
        if self._session.project is None:
            status["projekt"] = None
            status["hinweis"] = "Kein Projekt offen. Zuerst darkcad_projekt_oeffnen aufrufen."
            return _json(status)
        revision = self._revision()
        state = release.state(revision)
        status |= {
            "projekt": revision.identifier,
            "gesperrt": state.locked,
            "pruefbericht": state.report.value,
            "ausgaben": state.outputs.value,
            "angehalten": self._session.stopped,
            "uebernommen": self._taken_over_by(),
        }
        return _json(status)

    def _save(self, _arguments: Mapping[str, object]) -> str:
        revision = self._revision()
        saving = Call("darkcad_speichern", ToolClass.CHANGE, "", None, None)
        with locks.held((locks.FREECAD,), holder=f"{self._session.who} speichert"):
            now = self._situation(revision, self._documents(revision))
            gate.admit(saving, now)
            assert now.model is not None
            self._connector.save(now.model.name, layout.model_file(commands.root(), revision))
            self._unsaved.clear()
            self._saved_at = time.monotonic()
        return f"Gespeichert: {layout.model_file(commands.root(), revision).name}"

    def _material(self, arguments: Mapping[str, object]) -> str:
        part, material = arguments.get("teil"), arguments.get("material")
        if not (isinstance(part, str) and part.strip() and isinstance(material, str)):
            raise Rejection(Code.WRONG_ARGUMENT, "teil und material sind Texte, teil nicht leer.")
        revision = self._revision()
        noting = Call("darkcad_material", ToolClass.CHANGE, "", None, None)
        with locks.held((locks.FREECAD,), holder=f"{self._session.who} trägt Material ein"):
            now = self._situation(revision, self._documents(revision))
            gate.admit(noting, now)
            assert now.model is not None
            self._connector.set_material(now.model.name, part.strip(), material.strip())
            self._unsaved.append(noting.tool)
        self._note(Kind.CALL, _json({"werkzeug": noting.tool, "argumente": dict(arguments)}))
        return f"Material von {part.strip()}: {material.strip()}. Speichern: darkcad_speichern."

    def _history(self, arguments: Mapping[str, object]) -> str:
        text = arguments.get("text")
        if not isinstance(text, str) or not text.strip():
            raise Rejection(Code.WRONG_ARGUMENT, "text fehlt: der Eintrag für die Historie.")
        self._revision()
        self._note(Kind.TEXT, text)
        return "In der Historie eingetragen."

    def _report(self, arguments: Mapping[str, object]) -> str:
        revision = self._revision()
        entries = arguments.get("ergebnisse")
        if not isinstance(entries, list):
            raise Rejection(Code.WRONG_ARGUMENT, "ergebnisse fehlt: je Regel ein Eintrag.")
        try:
            results = [
                RuleResult(
                    str(entry["regeln"]),
                    int(entry["nummer"]),
                    Result(entry["ergebnis"]),
                    str(entry["begruendung"]),
                    str(entry.get("messwert", "")),
                )
                for entry in entries
            ]
        except (KeyError, TypeError, ValueError) as wrong:
            raise Rejection(
                Code.WRONG_ARGUMENT,
                "Jeder Eintrag braucht regeln, nummer, ergebnis und begruendung. ergebnis ist "
                f"eines von: {', '.join(r.value for r in Result)}. ({wrong})",
            ) from wrong
        self._refuse_unsaved(revision)
        release.report(revision, self._session.who, results, self._clock())
        return "Der Prüfbericht ist angenommen. Die Freigabe (CAD Lock) löst der Benutzer aus."

    def _measure(self, tool: measuring.Tool, arguments: Mapping[str, object]) -> str:
        revision = self._revision()
        measured = measuring.measure(self._connector, revision, tool, arguments)
        self._note(Kind.CALL, _json({"werkzeug": tool.name, "argumente": dict(arguments)}))
        return measured

    def _refuse_unsaved(self, revision: Revision) -> None:
        """A report is for the saved model: with unsaved changes in FreeCAD it is not taken."""
        now_active = sessions.active()
        place = (revision.project.number, revision.number)
        if now_active is None or (now_active.project, now_active.revision) != place:
            return
        with locks.held((locks.FREECAD,), holder=f"{self._session.who} gibt den Prüfbericht ab"):
            try:
                documents = self._connector.documents()
            except ConnectorError:
                # FreeCAD does not run: nothing there can be unsaved.
                return
        model = document_of(documents, layout.model_file(commands.root(), revision))
        if model is not None and model.unsaved:
            raise Rejection(
                Code.UNSAVED_CHANGES,
                "Das Modell hat in FreeCAD ungespeicherte Änderungen. Geprüft wird der "
                "gespeicherte Stand: Der Konstrukteur speichert zuerst, dann wird neu geprüft.",
            )

    # --- the tools of the CAD program ----------------------------------------------------

    def _pass_on(self, tool: str, arguments: Mapping[str, object]) -> dict[str, Any]:
        call = self._connector.describe(tool, arguments)
        # Session and tool first: a call that fails here never touches the CAD program.
        gate.admit_caller(call, self._situation(self._bound_revision(), []))
        revision = self._revision()
        runs_python = call.tool_class is ToolClass.PYTHON
        # A run of Python keeps every other writer out of the storage for its whole time, and
        # takes the lock of its revision right away: it writes into its history afterwards.
        everything = (locks.FREECAD, locks.revision(revision), locks.STORAGE)
        needed = everything if runs_python else (locks.FREECAD,)
        holder = f"{self._session.who} mit {tool} in {revision.identifier}"
        with locks.held(needed, holder=holder):
            now = self._situation(revision, self._documents(revision))
            gate.admit(call, now)
            assert now.model is not None
            if call.tool_class is not ToolClass.VIEW:
                self._save_if_due(now.model.name, layout.model_file(commands.root(), revision))
            before = self._imprint(revision) if runs_python else None
            answer = self._connector.call(tool, arguments, now.model.name)
            if before is not None:
                # Looked at before the door itself writes into the history.
                found = self._changed_by_python(revision, before)
                self._note(Kind.PYTHON, str(arguments.get("code", "")))
                if found:
                    self._stop(found)
            else:
                self._note(Kind.CALL, _json({"werkzeug": tool, "argumente": dict(arguments)}))
            if call.tool_class is not ToolClass.VIEW:
                self._unsaved.append(tool)
        return answer

    def _documents(self, revision: Revision) -> list[OpenDocument]:
        """What is open in the CAD program. The model is opened again if it is gone.

        It is gone after FreeCAD was ended or has crashed. Then the last saved state is opened,
        and the AI is told which of its calls are lost with the unsaved one.
        """
        model = layout.model_file(commands.root(), revision)
        documents = self._connector.documents()
        if document_of(documents, model) is not None or self._taken_over_by() is not None:
            return documents
        self._connector.open_model(model, revision.identifier)
        lost, self._unsaved = self._unsaved, []
        self._saved_at = time.monotonic()
        if lost:
            raise Rejection(
                Code.MODEL_REOPENED,
                "FreeCAD wurde neu gestartet. Offen ist jetzt der zuletzt gespeicherte Stand. "
                f"Verloren sind die Aufrufe seit dem Speichern: {', '.join(lost)}. Sie stehen "
                "in der Historie. Bitte von dort aus weiterarbeiten.",
            )
        return self._connector.documents()

    def _save_if_due(self, document: str, model: Path) -> None:
        if self._unsaved and time.monotonic() - self._saved_at > AUTOSAVE_SECONDS:
            self._connector.save(document, model)
            self._unsaved.clear()
            self._saved_at = time.monotonic()

    def _imprint(self, revision: Revision) -> dict[str, dict[str, tuple[int, int, int]]]:
        """What Python must not touch: everything but the model folder of the open revision."""
        root = commands.root()
        model_folder = layout.revision_dir(root, revision) / layout.MODEL
        return {
            "Ablage": files.imprint(root, leave_out=(model_folder,)),
            "App-Daten": appdata.imprint(),
        }

    def _changed_by_python(
        self, revision: Revision, before: dict[str, dict[str, tuple[int, int, int]]]
    ) -> list[str]:
        """What a run of Python has changed beyond the model folder of the open revision."""
        after = self._imprint(revision)
        changed = [
            f"{where}/{path}"
            for where in before
            for path in sorted(set(before[where]) | set(after[where]))
            if before[where].get(path) != after[where].get(path)
        ]
        documents = self._connector.documents()
        model = document_of(documents, layout.model_file(commands.root(), revision))
        others = [document.name for document in documents if document is not model]
        if model is None:
            changed.append("das Modell des Projekts ist nicht mehr an seinem Ort offen")
        if others:
            changed.append(f"weitere Dokumente sind offen: {', '.join(others)}")
        return changed

    def _stop(self, changed: list[str]) -> None:
        """A violation: it goes into the history, and this session works no further."""
        found = f"Python hat mehr geändert als das Modell: {'; '.join(changed)}."
        self._session = replace(self._session, stopped=found)
        sessions.save(self._session)
        self._note(Kind.VIOLATION, found)
        raise Rejection(Code.SESSION_STOPPED, f"{found} Diese Sitzung arbeitet nicht weiter.")

    # --- what the door knows about the session -------------------------------------------

    def _revision(self) -> Revision:
        """The revision this session has opened, or the refusal that says how to open one."""
        revision = self._bound_revision()
        if revision is None:
            raise Rejection(
                Code.NO_PROJECT,
                f"Es ist kein Projekt offen. Zuerst {gate.OPEN_FIRST} mit der Nummer des "
                "Projekts aufrufen. darkcad_projekte nennt die Projekte.",
            )
        return revision

    def _bound_revision(self) -> Revision | None:
        if self._session.project is None:
            return None
        return projects.find(self._session.project, self._session.revision)

    def _taken_over_by(self) -> str | None:
        """Who has the revision now, if this constructor has lost it."""
        mine = self._session
        if mine.role is Role.CHECKER:
            return None
        now_active = sessions.active()
        held = now_active is not None and (
            now_active.constructor,
            now_active.project,
            now_active.revision,
            now_active.takeovers,
        ) == (mine.id, mine.project, mine.revision, mine.takeovers)
        if held:
            return None
        worker = None
        if now_active is not None and now_active.constructor is not None:
            worker = sessions.find(now_active.constructor)
        if worker is not None:
            return f"{worker.who} hat in FreeCAD übernommen."
        return "Der Benutzer hat in der App ein Projekt geöffnet."

    def _situation(self, revision: Revision | None, documents: list[OpenDocument]) -> Situation:
        mine = self._session
        if revision is None:
            return Situation(mine.role, mine.stopped, None, None, False, None, (), ())
        root = commands.root()
        model = document_of(documents, layout.model_file(root, revision))
        inputs = layout.revision_dir(root, revision) / layout.INPUTS
        return Situation(
            role=mine.role,
            stopped=mine.stopped,
            revision=revision,
            taken_over_by=self._taken_over_by(),
            locked=release.state(revision).locked,
            model=Document(model.name, model.unsaved) if model is not None else None,
            others=tuple(document.name for document in documents if document is not model),
            inputs=tuple(str((inputs / name).resolve()) for name in files.checksums(inputs)),
        )

    def _note(self, kind: Kind, text: str) -> None:
        """Writes into the history of the open revision. Without one there is no history."""
        revision = self._bound_revision()
        if revision is not None:
            entry = history.entry(self._clock(), kind, self._session.who, text)
            histories.record(revision, self._session.history_file, entry)


def connect(who: str, ticket: str) -> Door:
    """A new session at the door to FreeCAD, for an AI that has just connected.

    The role comes from the ticket DarkCAD gave to a session it started itself. An AI from
    outside has none and is a constructor.
    """
    decided = sessions.redeem(ticket) or Ticket(Role.CONSTRUCTOR)
    return Door(FreecadConnector(), decided, who, lambda: datetime.now().astimezone())


def bridge_server() -> int:
    """Runs the server of the bridge DarkCAD carries: the command `darkcad bruecke`."""
    return server.run()


def open_in_freecad(revision: Revision) -> None:
    """The button "In FreeCAD öffnen": the user opens a revision, before every AI."""
    connector = FreecadConnector()
    try:
        open_for_user(connector, revision)
    except ConnectorError as down:
        raise Rejection(Code.CAD_UNREACHABLE, str(down)) from down
    finally:
        connector.end()


def check_connection(revision: Revision | None) -> list[Step]:
    """The button "MCP verbinden": connects to FreeCAD and checks step by step."""
    connector = FreecadConnector()
    try:
        model = layout.model_file(commands.root(), revision) if revision is not None else None
        steps = connector.check(model)
        # Kept for the interface, and the sign for the background service to look again.
        connection.note([(step.name, step.passed, step.text) for step in steps])
        return steps
    finally:
        connector.end()


def open_for_user(connector: Connector, revision: Revision) -> None:
    """The user opens a revision in the app: it takes precedence over every AI."""
    root = commands.root()
    with locks.held((locks.FREECAD,), holder=f"Der Benutzer öffnet {revision.identifier}"):
        before = sessions.active()
        takeovers = (before.takeovers if before is not None else 0) + 1
        sessions.set_active(Active(revision.project.number, revision.number, takeovers, None))
        model = layout.model_file(root, revision)
        if document_of(connector.documents(), model) is None:
            connector.open_model(model, revision.identifier)


def _json(content: object) -> str:
    return json.dumps(content, ensure_ascii=False, indent=2)


def _text(text: str, failed: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": failed}
