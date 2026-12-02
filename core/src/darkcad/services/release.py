"""Release: the report of the checker, CAD Lock and unlocking (plan, sections 5.3, 5.4, 5.7).

Only the user releases and unlocks, in the interface: both commands are accepted only with the
secret of the running app. A valid report is the precondition for CAD Lock, never its trigger.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from darkcad.connectors.base import Connector, ConnectorError, OpenDocument, document_of
from darkcad.connectors.freecad.connector import FreecadConnector
from darkcad.domain import history, stand, version
from darkcad.domain import report as reports
from darkcad.domain.access import Login
from darkcad.domain.command import Receipt, Request
from darkcad.domain.history import Entry, Kind
from darkcad.domain.project import Revision
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.report import RuleResult
from darkcad.domain.rules import DrawingRules, RubrikRules
from darkcad.domain.stand import OutputsState, ReportState, Snapshot
from darkcad.services import commands
from darkcad.services.commands import Change
from darkcad.services.projects import WRITER
from darkcad.state import access, locks, operations
from darkcad.store import files, layout, projects, protection
from darkcad.store import history as history_files


@dataclass(frozen=True)
class State:
    """Where a revision stands: what the interface shows and what a command has to name."""

    revision: Revision
    version: str
    locked: bool
    report: ReportState
    outputs: OutputsState


def state(revision: Revision) -> State:
    root = commands.root()
    now = projects.snapshot(root, revision)
    locked = protection.is_protected(layout.revision_dir(root, revision))
    entries = _entries(root, revision)
    return State(
        revision,
        _version(locked, now),
        locked,
        stand.report_state(_snapshot_of(entries, Kind.REPORT), now),
        stand.outputs_state(_snapshot_of(entries, Kind.LOCK), now),
    )


def open_points(revision: Revision) -> list[tuple[RuleResult, str]]:
    """What the valid report found not fulfilled or not checkable, each with its rule.

    The user sees these before CAD Lock and decides. Without a valid report there are none.
    """
    root = commands.root()
    entries = _entries(root, revision)
    based_on = _last(entries, Kind.REPORT)
    now = projects.snapshot(root, revision)
    valid = stand.report_state(_snapshot_of(entries, Kind.REPORT), now) is ReportState.VALID
    if based_on is None or not valid:
        return []
    wording = {name: text.splitlines() for name, text in projects.wording(root, revision).items()}
    points = []
    for found in json.loads(based_on.text)["ergebnisse"]:
        result = reports.Result(found["ergebnis"])
        if result is not reports.Result.FULFILLED:
            rule = wording[found["regeln"]][found["nummer"] - 1]
            point = RuleResult(
                found["regeln"], found["nummer"], result, found["begruendung"], found["messwert"]
            )
            points.append((point, rule))
    return points


def refuse_if_locked(root: Path, revision: Revision) -> None:
    if protection.is_protected(layout.revision_dir(root, revision)):
        raise Rejection(
            Code.LOCKED,
            f"{revision.identifier} ist gesperrt (CAD Lock). Ändern geht erst nach dem Entsperren.",
        )


def report(revision: Revision, who: str, results: list[RuleResult], now: datetime) -> None:
    """Takes the report of the checker for the state the revision is in right now."""
    root = commands.root()
    with locks.held(_locks(revision), holder=f"der Prüfbericht zu {revision.identifier}"):
        recover(revision)
        wording = projects.wording(root, revision)
        wrong = reports.missing(wording, results)
        if wrong or not all(r.reason.strip() for r in results):
            listed = ", ".join(f"{name} {number}" for name, number in wrong) or "eine Begründung"
            current = "".join(f"\n{name}:\n{text}" for name, text in wording.items())
            raise Rejection(
                Code.REPORT_INCOMPLETE,
                "Der Prüfbericht braucht zu jeder Regel genau ein Ergebnis mit Begründung. "
                f"Es fehlt oder ist zu viel: {listed}. Aktueller Wortlaut:{current}",
            )
        checked = projects.snapshot(root, revision)
        found = [
            {
                "regeln": r.rules,
                "nummer": r.number,
                "ergebnis": r.result.value,
                "begruendung": r.reason,
                "messwert": r.measured,
            }
            for r in results
        ]
        text = _json({"modell": checked.model, "regeln": checked.rules, "ergebnisse": found})
        _record(root, revision, history.entry(now, Kind.REPORT, who, text))


def lock(revision: Revision, secret: str, request: Request, now: datetime) -> Receipt:
    """CAD Lock: makes the outputs, keeps the proof in the history, takes the right to write."""
    root = commands.root()
    proof: list[str] = []

    def plan() -> str:
        _from_app(secret)
        refuse_if_locked(root, revision)
        checked = projects.snapshot(root, revision)
        entries = _entries(root, revision)
        valid = stand.report_state(_snapshot_of(entries, Kind.REPORT), checked)
        if valid is not ReportState.VALID:
            why = (
                "Für diesen Stand liegt kein Prüfbericht vor."
                if valid is ReportState.NONE
                else "Der Prüfbericht ist veraltet: Modell oder Regeln wurden seitdem geändert."
            )
            raise Rejection(Code.REPORT_REQUIRED, f"{why} Erst prüfen lassen, dann CAD Lock.")
        based_on = _last(entries, Kind.REPORT)
        assert based_on is not None
        made = _make_outputs(root, revision, checked, now)
        proof.append(
            _json(
                {
                    "anfrage": request.id,
                    "modell": checked.model,
                    "regeln": checked.rules,
                    "inputs": dict(checked.inputs),
                    "outputs": made,
                    "wortlaut": projects.wording(root, revision),
                    "pruefbericht": {"zeit": based_on.time.isoformat(), "von": based_on.who},
                }
            )
        )
        return _version(True, replace(checked, outputs=made))

    def apply(_planned: str) -> None:
        _carry_out(revision, history.entry(now, Kind.LOCK, WRITER, proof[-1]))

    # Nobody changes the model in FreeCAD while its outputs are made.
    return commands.run(request, _change("CAD Lock", revision, plan, apply, (locks.FREECAD,)))


def _make_outputs(
    root: Path, revision: Revision, checked: Snapshot, now: datetime
) -> dict[str, str]:
    """Makes the outputs for the checked state, outside of the storage, and proves them.

    Returns their checksums. Nothing in the storage is changed here: the outputs wait in the
    app data until CAD Lock puts them in place.
    """
    if not checked.model:
        raise Rejection(
            Code.NO_MODEL,
            f"{revision.identifier} hat noch kein gespeichertes Modell. Ohne Modell gibt es "
            "nichts auszugeben und nichts zu sperren.",
        )
    model = layout.model_file(root, revision)
    folder = operations.prepared(locks.revision(revision))
    files.remove_folder(folder)
    files.make_folders(folder.parent, (folder.name,))
    connector: Connector = FreecadConnector()
    try:
        _open_and_saved(connector, model)
        names = connector.make_outputs(model, revision.identifier, folder, f"{now:%d.%m.%Y}")
        made = files.checksums(folder)
        if sorted(made) != sorted(names):
            raise ConnectorError(f"Erwartet waren {sorted(names)}, entstanden sind {sorted(made)}.")
        if projects.snapshot(root, revision) != checked:
            raise Rejection(
                Code.CHANGED_MEANWHILE,
                "Während CAD Lock lief, wurde das Modell, eine Regel oder ein Input geändert. "
                "Nichts wurde verändert. Bitte neu prüfen lassen und CAD Lock erneut auslösen.",
            )
        still_open = _open_and_saved(connector, model)
        if still_open is not None:
            connector.close(still_open.name)
    except ConnectorError as wrong:
        files.remove_folder(folder)
        raise Rejection(
            Code.OUTPUTS_FAILED, f"CAD Lock ist nicht möglich. {wrong} Nichts wurde verändert."
        ) from wrong
    except Rejection:
        files.remove_folder(folder)
        raise
    finally:
        connector.end()
    return made


def _open_and_saved(connector: Connector, model: Path) -> OpenDocument | None:
    """The model as it is open in the running CAD program. CAD Lock is for the saved state."""
    if not connector.running():
        return None
    opened = document_of(connector.documents(), model)
    if opened is not None and opened.unsaved:
        raise Rejection(
            Code.UNSAVED_CHANGES,
            "Das Modell hat in FreeCAD ungespeicherte Änderungen. Bitte erst speichern und neu "
            "prüfen lassen, dann CAD Lock.",
        )
    return opened


def unlock(
    revision: Revision, secret: str, login: Login, request: Request, now: datetime
) -> Receipt:
    """Gives the right to write back, for the user who knows the password."""
    root = commands.root()

    def plan() -> str:
        _from_app(secret)
        if not protection.is_protected(layout.revision_dir(root, revision)):
            raise Rejection(Code.NOT_LOCKED, f"{revision.identifier} ist nicht gesperrt.")
        if not access.credentials().match(login):
            raise Rejection(Code.WRONG_CREDENTIALS, "Benutzer oder Passwort falsch.")
        return _version(False, projects.snapshot(root, revision))

    def apply(_planned: str) -> None:
        text = _json({"anfrage": request.id, "benutzer": login.user})
        _carry_out(revision, history.entry(now, Kind.UNLOCK, WRITER, text))

    return commands.run(request, _change("Entsperren", revision, plan, apply))


def recover(revision: Revision) -> None:
    """Brings an interrupted CAD Lock or unlocking of a revision to its end.

    The caller holds the lock of the revision. Without an interrupted operation nothing happens.
    """
    root = commands.root()
    pending = operations.pending(locks.revision(revision))
    if pending is None:
        return
    folder = layout.revision_dir(root, revision)
    entry = Entry(
        datetime.fromisoformat(pending["time"]), Kind(pending["kind"]), WRITER, pending["text"]
    )
    # The history is written while the revision is writable for sure: before the protection is
    # taken, after it is given back.
    if entry.kind is Kind.LOCK:
        name = locks.revision(revision)
        outputs = json.loads(entry.text).get("outputs", {})
        if projects.replace_outputs(root, revision, operations.prepared(name), outputs):
            _record(root, revision, entry)
            protection.protect(folder)
        # Otherwise what was prepared is gone before anything was put in place: the revision
        # stays as it was, open, and CAD Lock has to be triggered again.
    else:
        protection.unprotect(folder)
        _record(root, revision, entry)
    operations.end(locks.revision(revision))


def _carry_out(revision: Revision, entry: Entry) -> None:
    """Notes the operation as under way and runs it the way an interrupted one is finished."""
    noted = {"kind": entry.kind.value, "time": entry.time.isoformat(), "text": entry.text}
    operations.begin(locks.revision(revision), noted)
    recover(revision)


def _change(
    action: str,
    revision: Revision,
    plan: Callable[[], str],
    apply: Callable[[str], None],
    more_locks: tuple[str, ...] = (),
) -> Change:
    if not protection.SUPPORTED:
        raise Rejection(
            Code.NOT_SUPPORTED, "CAD Lock gibt es unter Windows erst mit der Windows-Version."
        )
    return Change(
        action=action,
        target=revision.identifier,
        locks=(*_locks(revision), *more_locks),
        prepare=lambda: recover(revision),
        current=lambda: state(revision).version,
        plan=plan,
        apply=apply,
        is_done=lambda planned: state(revision).version == planned,
        describe=lambda _planned: f"{action}: {revision.identifier}, erledigt.",
    )


def _locks(revision: Revision) -> tuple[str, ...]:
    """The revision and the rule files for all projects: their wording goes into the proof."""
    rubrik = revision.project.rubrik
    return (
        locks.revision(revision),
        locks.rules(RubrikRules(rubrik)),
        locks.rules(DrawingRules()),
        locks.STORAGE,
    )


def _from_app(secret: str) -> None:
    if not access.is_running_app(secret):
        raise Rejection(
            Code.APP_REQUIRED,
            "CAD Lock und Entsperren löst nur der Benutzer aus, in der Oberfläche von DarkCAD.",
        )


def _version(locked: bool, now: Snapshot) -> str:
    return version.of_parts(
        {
            "locked": str(int(locked)),
            "model": now.model,
            "rules": now.rules,
            "inputs": version.of_parts(now.inputs),
            "outputs": version.of_parts(now.outputs),
        }
    )


def _entries(root: Path, revision: Revision) -> list[Entry]:
    return history_files.read(layout.revision_dir(root, revision) / layout.HISTORY)


def _record(root: Path, revision: Revision, entry: Entry) -> None:
    """Adds an entry to the history, unless exactly this entry stands there already."""
    if entry not in _entries(root, revision):
        folder = layout.revision_dir(root, revision) / layout.HISTORY
        history_files.append(folder, history.file_name(entry.time, entry.who), entry)


def _last(entries: list[Entry], kind: Kind) -> Entry | None:
    return next((e for e in reversed(entries) if e.kind is kind), None)


def _snapshot_of(entries: list[Entry], kind: Kind) -> Snapshot | None:
    """The state the latest report or the latest CAD Lock was made for."""
    last = _last(entries, kind)
    if last is None:
        return None
    kept = json.loads(last.text)
    return Snapshot(kept["modell"], kept["regeln"], kept.get("inputs", {}), kept.get("outputs", {}))


def _json(content: dict[str, object]) -> str:
    return json.dumps(content, ensure_ascii=False, indent=2)
