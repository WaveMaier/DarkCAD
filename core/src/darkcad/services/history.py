"""The history of a revision: read it, and write into it in plain text."""

from datetime import datetime

from darkcad.domain import history
from darkcad.domain.history import Entry, Kind
from darkcad.domain.project import Revision
from darkcad.services import commands, release
from darkcad.state import locks
from darkcad.store import history as history_files
from darkcad.store import layout


def read(revision: Revision) -> list[Entry]:
    """Every entry of the history of a revision, the oldest first."""
    return history_files.read(layout.revision_dir(commands.root(), revision) / layout.HISTORY)


def add(revision: Revision, who: str, text: str, now: datetime) -> None:
    """Writes into the history what was wanted and what was done, in plain text."""
    folder = layout.revision_dir(commands.root(), revision) / layout.HISTORY
    entry = history.entry(now, Kind.TEXT, who, text)
    with locks.held((locks.revision(revision),), holder=f"die Historie von {revision.identifier}"):
        release.recover(revision)
        history_files.append(folder, history.file_name(entry.time, entry.who), entry)
