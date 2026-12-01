"""The command line of DarkCAD: the one entrance for commands, from the interface or a terminal."""

import argparse
import sys
from importlib.metadata import version

from darkcad.reporter import service


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="darkcad", description="DarkCAD-Kern")
    parser.add_argument("--version", action="version", version=f"darkcad {version('darkcad')}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="befehl")
    commands.add_parser(
        "dienst",
        help="Hintergrunddienst: meldet jeden neuen Zustand an die App, bis sie endet",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command and return its exit code."""
    _parser().parse_args(argv)
    return service.run(sys.stdin.buffer, sys.stdout.buffer)
