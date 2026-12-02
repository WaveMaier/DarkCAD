"""The command line of DarkCAD: the one entrance for commands, from the interface or a terminal.

Every command that changes something takes a request id (`--anfrage`) and answers with a
receipt. Secrets come over the standard input, one per line, never as an argument.
"""

import argparse
import io
import os
import sys
from collections.abc import Callable
from datetime import datetime
from importlib.metadata import version

from darkcad import mcp
from darkcad.domain.access import Login
from darkcad.domain.command import Receipt, Request
from darkcad.domain.project import Revision
from darkcad.domain.project import rubrik as rubrik_of
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules, Scope
from darkcad.domain.stand import OutputsState, ReportState
from darkcad.reporter import service
from darkcad.services import app, door, history, projects, release, rules

# The fingerprint of the app's secret, given by the app to its background service.
APP_SECRET_ENV = "DARKCAD_APP_SECRET_SHA256"
# 2 is what the argument parser answers to a command line it cannot read.
OK, REJECTED = 0, 3

_REPORT = {
    ReportState.NONE: "keiner",
    ReportState.VALID: "gültig",
    ReportState.OUTDATED: "veraltet",
}
_OUTPUTS = {
    OutputsState.NONE: "keine",
    OutputsState.CURRENT: "aktuell",
    OutputsState.OUTDATED: "veraltet",
    OutputsState.CHANGED: "verändert",
}


def _now() -> datetime:
    return datetime.now().astimezone()


def _secret_line() -> str:
    return sys.stdin.readline().rstrip("\r\n")


def _revision(args: argparse.Namespace) -> Revision:
    return projects.find(args.projekt, args.revision)


def _scope(args: argparse.Namespace) -> Scope:
    if args.rubrik is not None:
        return RubrikRules(rubrik_of(args.rubrik))
    return DrawingRules() if args.zeichnungen else ProjectRules(_revision(args))


def _request(args: argparse.Namespace) -> Request:
    return Request(args.anfrage, getattr(args, "erwartet", None))


def _answer(receipt: Receipt) -> int:
    if receipt.rejected is not None:
        return _refused(receipt.rejected, receipt.text)
    print(receipt.text)
    print(f"Ergebnis: {receipt.result}")
    return OK


def _refused(code: Code, text: str) -> int:
    print(f"Abgelehnt ({code.value}): {text}", file=sys.stderr)
    return REJECTED


def _dienst(_args: argparse.Namespace) -> int:
    app.started(os.environ.get(APP_SECRET_ENV))
    try:
        return service.run(sys.stdin.buffer, sys.stdout.buffer)
    finally:
        app.ended()


def _projekte(_args: argparse.Namespace) -> int:
    for project, listed in projects.listing():
        print(f"{project.number}  {project.rubrik.value}  {project.name}")
        for one in listed:
            locked = "gesperrt" if one.locked else "offen"
            print(f"    {one.revision.folder}  {locked}  geändert {one.changed:%d.%m.%Y %H:%M}")
    return OK


def _projekt(args: argparse.Namespace) -> int:
    state = release.state(_revision(args))
    print(state.revision.identifier)
    print(f"Version: {state.version}")
    print(f"Gesperrt: {'ja' if state.locked else 'nein'}")
    print(f"Prüfbericht: {_REPORT[state.report]}")
    print(f"Ausgaben: {_OUTPUTS[state.outputs]}")
    return OK


def _regeln(args: argparse.Namespace) -> int:
    current, current_version = rules.read(_scope(args))
    print(f"Version: {current_version}")
    for number, rule in enumerate(current, 1):
        print(f"{number}. {rule}")
    return OK


def _historie(args: argparse.Namespace) -> int:
    for entry in history.read(_revision(args)):
        print(f"{entry.time:%d.%m.%Y %H:%M:%S} · {entry.kind.value} · {entry.who}")
        for line in entry.text.splitlines():
            print(f"    {line}")
    return OK


def _oeffnen(args: argparse.Namespace) -> int:
    revision = _revision(args)
    door.open_in_freecad(revision)
    print(f"In FreeCAD geöffnet: {revision.identifier}")
    return OK


def _entsperren(args: argparse.Namespace) -> int:
    secret, login = _secret_line(), Login(_secret_line(), _secret_line())
    return _answer(release.unlock(_revision(args), secret, login, _request(args), _now()))


def _zugang_aendern(_args: argparse.Namespace) -> int:
    old = Login(_secret_line(), _secret_line())
    app.change_login(old, Login(_secret_line(), _secret_line()))
    print("Benutzer und Passwort zum Entsperren sind geändert.")
    return OK


Handler = Callable[[argparse.Namespace], int]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="darkcad", description="DarkCAD-Kern")
    parser.add_argument("--version", action="version", version=f"darkcad {version('darkcad')}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="befehl")

    def command(name: str, handler: Handler, text: str) -> argparse.ArgumentParser:
        added = commands.add_parser(name, help=text, description=text)
        added.set_defaults(handler=handler)
        return added

    def revision(added: argparse.ArgumentParser) -> None:
        added.add_argument("projekt", type=int, help="Nummer des Projekts")
        added.add_argument("--revision", type=int, help="Nummer der Revision, sonst die letzte")

    def scope(added: argparse.ArgumentParser) -> None:
        which = added.add_mutually_exclusive_group(required=True)
        which.add_argument("--rubrik", help="Regeln einer Rubrik")
        which.add_argument("--zeichnungen", action="store_true", help="Regeln für Zeichnungen")
        which.add_argument("--projekt", type=int, help="Regeln eines Projekts, nach Nummer")
        added.add_argument("--revision", type=int, help="Nummer der Revision, sonst die letzte")

    def request(added: argparse.ArgumentParser, expects: bool) -> None:
        added.add_argument("--anfrage", required=True, help="Anfrage-ID, je Befehl eine neue")
        if expects:
            added.add_argument("--erwartet", required=True, help="die Version, die du gesehen hast")

    command(
        "dienst",
        _dienst,
        "Hintergrunddienst: meldet jeden neuen Zustand an die App, bis sie endet",
    )
    command("mcp", lambda _args: mcp.main(), "Die Tür für eine KI: MCP-Server über stdio")
    command(
        "bruecke",
        lambda _args: door.bridge_server(),
        "Der eingebaute Server der FreeCAD-Bridge. DarkCAD startet ihn selbst",
    )
    revision(
        command(
            "freecad-oeffnen",
            _oeffnen,
            "Öffnet eine Revision in FreeCAD. Der Benutzer hat Vorrang vor jeder KI",
        )
    )
    command("projekte", _projekte, "Alle Projekte mit ihren Revisionen")
    revision(command("projekt", _projekt, "Stand einer Revision, mit ihrer Version"))
    revision(command("historie", _historie, "Historie einer Revision"))

    added = command(
        "projekt-anlegen",
        lambda args: _answer(projects.create(args.rubrik, args.name, _request(args))),
        "Neues Projekt mit der nächsten Nummer und Rev1.0",
    )
    added.add_argument("--rubrik", required=True)
    added.add_argument("--name", required=True)
    request(added, expects=False)

    added = command(
        "revision-anlegen",
        lambda args: _answer(projects.create_revision(_revision(args), _request(args), _now())),
        "Neue Revision eines Projekts aus einer seiner Revisionen",
    )
    revision(added)
    request(added, expects=False)

    scope(command("regeln", _regeln, "Regeln einer Rubrik, für Zeichnungen oder eines Projekts"))
    added = command(
        "regel-hinzufuegen",
        lambda args: _answer(rules.add(_scope(args), args.text, _request(args))),
        "Eine Regel anhängen",
    )
    added.add_argument("--text", required=True)
    added_change = command(
        "regel-aendern",
        lambda args: _answer(rules.change(_scope(args), args.nummer, args.text, _request(args))),
        "Den Wortlaut einer Regel ändern",
    )
    added_change.add_argument("--nummer", type=int, required=True)
    added_change.add_argument("--text", required=True)
    added_remove = command(
        "regel-loeschen",
        lambda args: _answer(rules.remove(_scope(args), args.nummer, _request(args))),
        "Eine Regel löschen",
    )
    added_remove.add_argument("--nummer", type=int, required=True)
    for edit in (added, added_change, added_remove):
        scope(edit)
        request(edit, expects=True)

    added = command(
        "sperren",
        lambda args: _answer(release.lock(_revision(args), _secret_line(), _request(args), _now())),
        "CAD Lock. Nur aus der App: ihr Geheimnis kommt über die Standardeingabe",
    )
    revision(added)
    request(added, expects=True)
    added = command(
        "entsperren",
        _entsperren,
        "Entsperren. Standardeingabe: Geheimnis der App, Benutzer, Passwort, je eine Zeile",
    )
    revision(added)
    request(added, expects=True)
    command(
        "zugang-aendern",
        _zugang_aendern,
        "Benutzer und Passwort zum Entsperren ändern. Standardeingabe: alter Benutzer, altes "
        "Passwort, neuer Benutzer, neues Passwort, je eine Zeile",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command and return its exit code."""
    # The same texts on every system, whatever its own encoding is.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    args = _parser().parse_args(argv)
    try:
        app.ready()
        handler: Handler = args.handler
        return handler(args)
    except Rejection as rejection:
        return _refused(rejection.code, rejection.text)
