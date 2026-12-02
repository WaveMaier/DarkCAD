"""The files of a revision for the interface: read one for the preview, add one to Inputs/.

The interface never names a path, only the revision, the area and the file name (plan 5.6).
"""

import re
import tempfile
from datetime import datetime
from pathlib import Path

from darkcad.connectors.base import Connector, ConnectorError
from darkcad.connectors.freecad.connector import FreecadConnector
from darkcad.domain import history
from darkcad.domain.command import Receipt, Request
from darkcad.domain.history import Kind
from darkcad.domain.project import Revision
from darkcad.domain.rejection import Code, Rejection
from darkcad.services import commands, release
from darkcad.services.commands import Change
from darkcad.state import appdata, locks
from darkcad.store import files, layout
from darkcad.store import history as history_files
from darkcad.store import projects as project_files

# The areas of a revision the interface shows files of, by the name it uses for them.
AREAS = {"inputs": layout.INPUTS, "freecad": layout.MODEL, "outputs": layout.OUTPUTS}
# The largest file the interface may add, and the largest one it is given to show.
MAX_ADDED = 20 * 1024 * 1024
MAX_SHOWN = 200 * 1024 * 1024
_MAX_NAME = 120
_NOT_IN_NAMES = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
# Who has added a file through the interface, as the history names them.
_USER = "Du"


def read(revision: Revision, area: str, name: str) -> bytes:
    """The content of one file of a revision. The model comes as the STEP made for showing."""
    root = commands.root()
    file = project_files.file_in(root, revision, AREAS[area], name) if area in AREAS else None
    if file is None:
        raise Rejection(
            Code.UNKNOWN_FILE, f"Die Datei {name} gibt es in {revision.identifier} nicht."
        )
    if file.stat().st_size > MAX_SHOWN:
        raise Rejection(Code.FILE_TOO_LARGE, f"{name} ist zu groß für die Vorschau.")
    if file == layout.model_file(root, revision):
        return _shown_model(file)
    content = files.read(file)
    assert content is not None
    return content


def _shown_model(model: Path) -> bytes:
    """The model as STEP, made by FreeCAD without a window and kept under the model's checksum.

    So position, assemblies and links are what FreeCAD itself makes of them.
    """
    kept = appdata.preview_file(files.checksum(model))
    content = files.read(kept)
    if content is not None:
        return content
    connector: Connector = FreecadConnector()
    try:
        with tempfile.TemporaryDirectory(prefix="darkcad-") as scratch:
            made = Path(scratch) / kept.name
            connector.preview(model, made)
            shown = made.read_bytes()
    except ConnectorError as wrong:
        raise Rejection(Code.CAD_UNREACHABLE, f"Vorschau nicht möglich. {wrong}") from wrong
    finally:
        connector.end()
    # Only the latest one is kept: an older model is not shown any more.
    files.remove_folder(kept.parent)
    files.write(kept, shown)
    return shown


def clean_name(name: str) -> str:
    """The name a file gets in Inputs/. It is never used as a path."""
    plain = _NOT_IN_NAMES.sub("", name.replace("\\", "/").rsplit("/", 1)[-1]).strip().strip(".")
    if not plain or len(plain) > _MAX_NAME or files.is_unfinished(Path(plain)):
        raise Rejection(
            Code.NAME_INVALID,
            f"„{name}“ geht nicht als Dateiname. Erlaubt sind bis {_MAX_NAME} Zeichen, ohne "
            'die Zeichen \\ / : * ? " < > |.',
        )
    return plain


def put_input(revision: Revision, name: str, content: bytes, now: datetime) -> str:
    """Writes a file into Inputs/ and notes it in the history. Returns the name it got.

    The caller holds the lock of the revision and has made sure it is not locked.
    """
    root = commands.root()
    plain = clean_name(name)
    files.write(layout.revision_dir(root, revision) / layout.INPUTS / plain, content)
    text = f"Datei in Inputs gelegt: {plain} (SHA-256 {files.checksum_of(content)})"
    entry = history.entry(now, Kind.TEXT, _USER, text)
    folder = layout.revision_dir(root, revision) / layout.HISTORY
    history_files.append(folder, history.file_name(entry.time, entry.who), entry)
    return plain


def add_input(
    revision: Revision, name: str, content: bytes, request: Request, now: datetime
) -> Receipt:
    """Puts a file into Inputs/ of a revision. A file of that name is replaced."""
    root = commands.root()

    def plan() -> str:
        release.refuse_if_locked(root, revision)
        if len(content) > MAX_ADDED:
            raise Rejection(
                Code.FILE_TOO_LARGE,
                f"{name} ist größer als {MAX_ADDED // (1024 * 1024)} MB. Größere Dateien bitte "
                "direkt in den Ordner Inputs der Revision legen.",
            )
        return files.checksum_of(content)

    def apply(_planned: str) -> None:
        put_input(revision, name, content, now)

    def current() -> str:
        there = project_files.file_in(root, revision, layout.INPUTS, clean_name(name))
        return files.checksum(there) if there is not None else ""

    change = Change(
        action="Datei hinzufügen",
        target=f"{revision.identifier}/{layout.INPUTS}/{clean_name(name)}",
        locks=(locks.revision(revision),),
        prepare=lambda: release.recover(revision),
        current=current,
        plan=plan,
        apply=apply,
        is_done=lambda planned: current() == planned,
        describe=lambda _planned: f"In Inputs gelegt: {clean_name(name)}",
        details={"sha256": files.checksum_of(content)},
    )
    return commands.run(request, change)
