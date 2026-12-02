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

from darkcad import appcalls, mcp
from darkcad.domain.access import Login
from darkcad.domain.command import Receipt, Request
from darkcad.domain.project import Revision
from darkcad.domain.project import rubrik as rubrik_of
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules, Scope
from darkcad.domain.stand import OutputsState, ReportState
from darkcad.reporter import service
from darkcad.services import app, clients, door, history, projects, release, rules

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


def _verbinden(args: argparse.Namespace) -> int:
    revision = _revision(args) if args.projekt is not None else None
    steps = door.check_connection(revision)
    for step in steps:
        print(f"{'✓' if step.passed else '✗'} {step.name}: {step.text}")
    return OK if all(step.passed for step in steps) else REJECTED


def _ki_liste(_args: argparse.Namespace) -> int:
    for client in clients.clients():
        print(f"{client.key:<12} {client.label:<12} {clients.state(client).value}")
    return OK


def _ki_eintragen(args: argparse.Namespace) -> int:
    chosen = clients.clients() if args.ki == "alle" else [clients.find(args.ki)]
    for client in chosen:
        if args.ki != "alle" or client.installed():
            print(clients.enter(client))
    return OK


def _ki_zurueckspielen(args: argparse.Namespace) -> int:
    print(clients.play_back(clients.find(args.ki)))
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
type Commands = argparse._SubParsersAction[argparse.ArgumentParser]


def _command(commands: Commands, name: str, handler: Handler, text: str) -> argparse.ArgumentParser:
    added = commands.add_parser(name, help=text, description=text)
    added.set_defaults(handler=handler)
    return added


def _for_revision(added: argparse.ArgumentParser) -> None:
    added.add_argument("projekt", type=int, help="Nummer des Projekts")
    added.add_argument("--revision", type=int, help="Nummer der Revision, sonst die letzte")


def _for_rules(added: argparse.ArgumentParser) -> None:
    which = added.add_mutually_exclusive_group(required=True)
    which.add_argument("--rubrik", help="Regeln einer Rubrik")
    which.add_argument("--zeichnungen", action="store_true", help="Regeln für Zeichnungen")
    which.add_argument("--projekt", type=int, help="Regeln eines Projekts, nach Nummer")
    added.add_argument("--revision", type=int, help="Nummer der Revision, sonst die letzte")


def _with_request(added: argparse.ArgumentParser, expects: bool) -> None:
    added.add_argument("--anfrage", required=True, help="Anfrage-ID, je Befehl eine neue")
    if expects:
        added.add_argument("--erwartet", required=True, help="die Version, die du gesehen hast")


def _storage_commands(commands: Commands) -> None:
    """Projects, revisions, rules and history."""
    _command(commands, "projekte", _projekte, "Alle Projekte mit ihren Revisionen")
    _for_revision(
        _command(commands, "projekt", _projekt, "Stand einer Revision, mit ihrer Version")
    )
    _for_revision(_command(commands, "historie", _historie, "Historie einer Revision"))
    added = _command(
        commands,
        "projekt-anlegen",
        lambda args: _answer(projects.create(args.rubrik, args.name, _request(args))),
        "Neues Projekt mit der nächsten Nummer und Rev1.0",
    )
    added.add_argument("--rubrik", required=True)
    added.add_argument("--name", required=True)
    _with_request(added, expects=False)
    added = _command(
        commands,
        "revision-anlegen",
        lambda args: _answer(projects.create_revision(_revision(args), _request(args), _now())),
        "Neue Revision eines Projekts aus einer seiner Revisionen",
    )
    _for_revision(added)
    _with_request(added, expects=False)

    text = "Regeln einer Rubrik, für Zeichnungen oder eines Projekts"
    _for_rules(_command(commands, "regeln", _regeln, text))
    add = _command(
        commands,
        "regel-hinzufuegen",
        lambda args: _answer(rules.add(_scope(args), args.text, _request(args))),
        "Eine Regel anhängen",
    )
    add.add_argument("--text", required=True)
    change = _command(
        commands,
        "regel-aendern",
        lambda args: _answer(rules.change(_scope(args), args.nummer, args.text, _request(args))),
        "Den Wortlaut einer Regel ändern",
    )
    change.add_argument("--nummer", type=int, required=True)
    change.add_argument("--text", required=True)
    remove = _command(
        commands,
        "regel-loeschen",
        lambda args: _answer(rules.remove(_scope(args), args.nummer, _request(args))),
        "Eine Regel löschen",
    )
    remove.add_argument("--nummer", type=int, required=True)
    for edit in (add, change, remove):
        _for_rules(edit)
        _with_request(edit, expects=True)


def _release_commands(commands: Commands) -> None:
    """CAD Lock, unlocking and who may unlock."""
    added = _command(
        commands,
        "sperren",
        lambda args: _answer(release.lock(_revision(args), _secret_line(), _request(args), _now())),
        "CAD Lock. Nur aus der App: ihr Geheimnis kommt über die Standardeingabe",
    )
    _for_revision(added)
    _with_request(added, expects=True)
    added = _command(
        commands,
        "entsperren",
        _entsperren,
        "Entsperren. Standardeingabe: Geheimnis der App, Benutzer, Passwort, je eine Zeile",
    )
    _for_revision(added)
    _with_request(added, expects=True)
    _command(
        commands,
        "zugang-aendern",
        _zugang_aendern,
        "Benutzer und Passwort zum Entsperren ändern. Standardeingabe: alter Benutzer, altes "
        "Passwort, neuer Benutzer, neues Passwort, je eine Zeile",
    )


def _door_commands(commands: Commands) -> None:
    """The door for the AIs, FreeCAD and the list of AIs."""
    _command(
        commands, "mcp", lambda _args: mcp.main(), "Die Tür für eine KI: MCP-Server über stdio"
    )
    _command(
        commands,
        "bruecke",
        lambda _args: door.bridge_server(),
        "Der eingebaute Server der FreeCAD-Bridge. DarkCAD startet ihn selbst",
    )
    _for_revision(
        _command(
            commands,
            "freecad-oeffnen",
            _oeffnen,
            "Öffnet eine Revision in FreeCAD. Der Benutzer hat Vorrang vor jeder KI",
        )
    )
    added = _command(
        commands,
        "verbinden",
        _verbinden,
        "Startet FreeCAD, wenn nötig, und prüft die Verbindung Schritt für Schritt",
    )
    added.add_argument("projekt", type=int, nargs="?", help="Nummer des Projekts, das offen ist")
    added.add_argument("--revision", type=int, help="Nummer der Revision, sonst die letzte")
    _command(commands, "ki-liste", _ki_liste, "Bei welcher KI die Tür eingetragen ist")
    added = _command(
        commands,
        "ki-eintragen",
        _ki_eintragen,
        "Trägt die Tür bei einer KI ein und entfernt den alten Eintrag freecad",
    )
    added.add_argument("ki", help="claude-code, claude-chat, codex, cursor, vscode oder alle")
    added = _command(
        commands,
        "ki-zurueckspielen",
        _ki_zurueckspielen,
        "Spielt die letzte Sicherungskopie der Konfiguration einer KI zurück",
    )
    added.add_argument("ki")


def _app_befehl(args: argparse.Namespace) -> int:
    appcalls.command(args.aktion, sys.stdin.buffer, sys.stdout.buffer)
    return OK


def _app_abfrage(_args: argparse.Namespace) -> int:
    appcalls.query(sys.stdin.buffer, sys.stdout.buffer)
    return OK


def _app_datei(args: argparse.Namespace) -> int:
    appcalls.read_file(args.projekt, args.revision, args.bereich, args.name, sys.stdout.buffer)
    return OK


def _app_datei_hinzufuegen(args: argparse.Namespace) -> int:
    answer = appcalls.add_file(
        args.projekt, args.revision, args.name, args.anfrage, sys.stdin.buffer
    )
    sys.stdout.buffer.write(answer)
    return OK


def _app_anhang(args: argparse.Namespace) -> int:
    appcalls.read_attachment(args.sitzung, args.name, sys.stdout.buffer)
    return OK


def _app_anhang_hinzufuegen(args: argparse.Namespace) -> int:
    answer = appcalls.add_attachment(args.sitzung, args.name, args.anfrage, sys.stdin.buffer)
    sys.stdout.buffer.write(answer)
    return OK


def _app_commands(commands: Commands) -> None:
    """What the gateway calls for the interface. Requests and answers are Protobuf."""
    added = _command(
        commands,
        "app-befehl",
        _app_befehl,
        "Ein Befehl der Oberfläche: CommandRequest über die Standardeingabe, CommandResponse "
        "über die Standardausgabe",
    )
    added.add_argument("aktion", choices=appcalls.ACTIONS)
    _command(commands, "app-abfrage", _app_abfrage, "Eine Abfrage der Oberfläche, als Protobuf")
    for name, run, text in (
        ("app-datei", _app_datei, "Schreibt eine Datei einer Revision auf die Standardausgabe"),
        (
            "app-datei-hinzufuegen",
            _app_datei_hinzufuegen,
            "Legt den Inhalt der Standardeingabe als Datei in Inputs",
        ),
    ):
        added = _command(commands, name, run, text)
        added.add_argument("projekt", type=int)
        added.add_argument("revision", type=int, help="Nummer der Revision, 0 für die letzte")
        if name == "app-datei":
            added.add_argument("bereich", choices=("inputs", "freecad", "outputs"))
        added.add_argument("name")
        if name != "app-datei":
            added.add_argument("anfrage", help="Anfrage-ID")
    added = _command(
        commands, "app-anhang", _app_anhang, "Schreibt einen Anhang des KI-Fensters aus"
    )
    added.add_argument("sitzung")
    added.add_argument("name")
    added = _command(
        commands,
        "app-anhang-hinzufuegen",
        _app_anhang_hinzufuegen,
        "Nimmt den Inhalt der Standardeingabe als Anhang für die nächste Nachricht",
    )
    added.add_argument("sitzung")
    added.add_argument("name")
    added.add_argument("anfrage", help="Anfrage-ID")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="darkcad", description="DarkCAD-Kern")
    parser.add_argument("--version", action="version", version=f"darkcad {version('darkcad')}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="befehl")
    _command(
        commands,
        "dienst",
        _dienst,
        "Hintergrunddienst: meldet jeden neuen Zustand an die App, bis sie endet",
    )
    _storage_commands(commands)
    _release_commands(commands)
    _door_commands(commands)
    _app_commands(commands)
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
