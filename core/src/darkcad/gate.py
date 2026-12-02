"""The door: for every call of a tool of the CAD program it says allowed or refused.

A refusal is the reliable instruction: it says in plain text what to do next (plan, section 5.1).
The door knows no CAD program and reads no file. It decides on what it is told about the session,
the revision and the documents that are open.
"""

from dataclasses import dataclass

from darkcad.domain.door import Role, ToolClass
from darkcad.domain.project import Revision
from darkcad.domain.rejection import Code, Rejection

OPEN_FIRST = "darkcad_projekt_oeffnen"


@dataclass(frozen=True)
class Document:
    """The model of the revision as it is open in the CAD program."""

    name: str
    unsaved: bool


@dataclass(frozen=True)
class Situation:
    """What the door looks at for one call."""

    role: Role
    # Why the session works no further: what the check after a run of Python has found.
    stopped: str | None
    # The revision the session has opened. `None` before it has opened one.
    revision: Revision | None
    # Who has the revision now, if this session has lost it. `None` while it holds it.
    taken_over_by: str | None
    locked: bool
    # `None` if the model of the revision is not open in the CAD program.
    model: Document | None
    # The names of all other documents that are open there.
    others: tuple[str, ...]
    # The files in Inputs/ of the revision, as full paths.
    inputs: tuple[str, ...]


@dataclass(frozen=True)
class Call:
    """One call of a tool of the CAD program, as the connector describes it."""

    tool: str
    # `None` for a tool that is not classified: one of a newer server.
    tool_class: ToolClass | None
    # For a blocked tool: why, and what to do instead.
    blocked_because: str
    # The document the caller names, if it names one.
    document: str | None
    # The file the caller wants to read into the model, as a full path, if it names one.
    file: str | None


def admit(call: Call, now: Situation) -> None:
    """Lets the call pass, or raises the rejection that says what to do next."""
    admit_caller(call, now)
    _target(call, now)


def admit_caller(call: Call, now: Situation) -> None:
    """The part of the decision that needs no look into the CAD program: session and tool.

    A call that fails here is refused without the CAD program being touched or even started.
    """
    _session(now)
    _tool(call, now)


def _session(now: Situation) -> None:
    if now.stopped is not None:
        raise Rejection(
            Code.SESSION_STOPPED,
            f"Diese Sitzung arbeitet nicht weiter: {now.stopped} Der Verstoß steht in der "
            "Historie. Wie es weitergeht, entscheidet der Benutzer.",
        )
    if now.revision is None:
        raise Rejection(
            Code.NO_PROJECT,
            f"Es ist kein Projekt offen. Zuerst {OPEN_FIRST} mit der Nummer des Projekts "
            "aufrufen. darkcad_projekte nennt die Projekte.",
        )
    if now.role is Role.CHECKER:
        raise Rejection(
            Code.WRONG_ROLE,
            "Der Prüfer arbeitet nicht im laufenden FreeCAD. Er prüft das gespeicherte Modell "
            "mit den Messwerkzeugen und gibt mit darkcad_pruefbericht seinen Bericht ab.",
        )
    if now.taken_over_by is not None:
        raise Rejection(
            Code.TAKEN_OVER,
            f"{now.revision.identifier} gehört dieser Sitzung nicht mehr: {now.taken_over_by} "
            f"Weiter geht es erst nach einem neuen {OPEN_FIRST}.",
        )


def _tool(call: Call, now: Situation) -> None:
    if call.tool_class is None:
        raise Rejection(
            Code.TOOL_UNKNOWN,
            f"Das Werkzeug {call.tool} kennt DarkCAD nicht. Es ist gesperrt, bis es eingestuft "
            "ist. darkcad_status nennt die Werkzeuge, die es gibt.",
        )
    if call.tool_class is ToolClass.BLOCKED:
        raise Rejection(
            Code.TOOL_BLOCKED, f"Das Werkzeug {call.tool} ist gesperrt. {call.blocked_because}"
        )
    if now.locked and call.tool_class is not ToolClass.VIEW:
        raise Rejection(
            Code.LOCKED,
            "Das Projekt ist gesperrt (CAD Lock). Ansehen geht, ändern nicht. Entsperren kann "
            "nur der Benutzer, in der Oberfläche von DarkCAD.",
        )


def _target(call: Call, now: Situation) -> None:
    if now.model is None:
        raise Rejection(
            Code.MODEL_NOT_OPEN,
            f"Das Modell des Projekts ist in FreeCAD nicht offen. {OPEN_FIRST} öffnet es wieder.",
        )
    if call.document is not None and call.document != now.model.name:
        raise Rejection(
            Code.WRONG_DOCUMENT,
            f"Jedes Werkzeug arbeitet am Modell des Projekts ({now.model.name}). Den "
            "Dokumentnamen weglassen: DarkCAD setzt ihn selbst.",
        )
    if now.others and call.tool_class is not ToolClass.VIEW:
        listed = ", ".join(now.others)
        raise Rejection(
            Code.OTHER_DOCUMENTS_OPEN,
            f"In FreeCAD sind weitere Dokumente offen: {listed}. Solange ein Projekt offen ist, "
            "darf nur sein Modell offen sein. Den Benutzer bitten, sie zu schließen. DarkCAD "
            "schließt kein fremdes Dokument.",
        )
    if call.tool_class is ToolClass.READ_FILE and call.file not in now.inputs:
        there = ", ".join(now.inputs) or "keine"
        raise Rejection(
            Code.FILE_OUTSIDE_INPUTS,
            f"Dateien kommen nur aus Inputs/ des Projekts ins Modell. Dort liegen: {there}.",
        )
