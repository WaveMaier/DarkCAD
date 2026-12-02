"""The history files of a revision."""

from pathlib import Path

from darkcad.domain import history
from darkcad.domain.history import Entry
from darkcad.store import files


def append(folder: Path, file: str, entry: Entry) -> None:
    """Adds an entry to one history file. The file is written whole, as every file."""
    kept = files.read(folder / file)
    entries = history.parse(kept.decode()) if kept is not None else []
    files.write(folder / file, history.render([*entries, entry]).encode())


def read_file(folder: Path, file: str) -> list[Entry]:
    """The entries of one history file, in the order they were written."""
    kept = files.read(folder / file)
    return history.parse(kept.decode()) if kept is not None else []


def read(folder: Path) -> list[Entry]:
    """Every entry of every history file, the oldest first."""
    entries: list[Entry] = []
    for file in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        if not files.is_unfinished(file):
            # Read as bytes: a text mode would change line ends inside an entry.
            entries.extend(history.parse(file.read_bytes().decode()))
    return sorted(entries, key=lambda entry: entry.time)
