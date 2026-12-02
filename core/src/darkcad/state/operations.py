"""Operations of several steps that are under way, in the app data.

Taking and giving back write protection touches many files and cannot happen in one step. While
such an operation runs, a file says so. If the process ends on the way, the next access to the
revision finds the file and brings the operation to its end. The file is not the state "locked".
"""

import json
from pathlib import Path

from darkcad.state.appdata import app_data_dir
from darkcad.store import files

_FOLDER = "operations"


def begin(name: str, operation: dict[str, str]) -> None:
    """Notes that an operation on `name` is under way, with all that is needed to finish it."""
    files.write(app_data_dir() / _FOLDER / f"{name}.json", json.dumps(operation).encode())


def pending(name: str) -> dict[str, str] | None:
    """The operation on `name` that was begun and not ended, if there is one."""
    content = files.read(app_data_dir() / _FOLDER / f"{name}.json")
    return json.loads(content) if content is not None else None


def names() -> list[str]:
    """Every name with an operation that was begun and not ended."""
    folder = app_data_dir() / _FOLDER
    return sorted(kept.stem for kept in folder.glob("*.json")) if folder.is_dir() else []


def prepared(name: str) -> Path:
    """Where an operation on `name` prepares what it will put into the storage.

    It lies in the app data: nothing unfinished touches the storage, and what was prepared is
    still there when an interrupted operation is brought to its end.
    """
    return app_data_dir() / _FOLDER / f"{name}.prepared"


def end(name: str) -> None:
    files.remove_folder(prepared(name))
    files.remove(app_data_dir() / _FOLDER / f"{name}.json")
