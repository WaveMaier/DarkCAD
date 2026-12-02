"""The copy of the program `darkcad` at the fixed place the entries of the AIs point to.

The entries must not point into the app: an update replaces the app, and the entries would
break. So the program of the running app puts a copy of itself at a fixed place outside the
app, a copy and no link, and renews it when it is another one. An AI that runs the old copy
keeps running: the old files stay until it has ended.
"""

import sys
from importlib.metadata import version
from pathlib import Path

from darkcad.state import appdata
from darkcad.store import files

_STAMP = "kopie-von"


def _stamp(program: Path) -> bytes:
    """What tells one build of the program from another."""
    seen = program.stat()
    return f"{version('darkcad')} {seen.st_size} {seen.st_mtime_ns}".encode()


def refresh() -> None:
    """Makes sure the copy at the fixed place is this program. Does nothing in development,
    where the program is no folder of its own, and nothing when the copy itself runs."""
    if not getattr(sys, "frozen", False):
        return
    program = Path(sys.executable).resolve()
    place = appdata.mcp_program().parent
    if program.parent == place.resolve():
        return
    stamp = _stamp(program)
    if files.read(place / _STAMP) == stamp and appdata.mcp_program().is_file():
        return
    files.remove_unfinished(place.parent)
    built = files.unfinished(place)
    files.copy_folder(program.parent, built)
    files.write(built / _STAMP, stamp)
    old = files.unfinished(place.with_name(f"{place.name}-alt"))
    if place.exists():
        files.move_into_place(place, old)
    files.move_into_place(built, place)
    files.remove_folder(old)
