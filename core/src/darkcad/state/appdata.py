"""Where the app data lives, and what DarkCAD keeps there.

This is the one file that knows the per-system location of the app data.
"""

import os
import sys
import tomllib
from pathlib import Path

from darkcad.domain.rejection import Code, Rejection
from darkcad.store import files

_APP_DATA_ENV = "DARKCAD_APP_DATA"
_STORAGE_ENV = "DARKCAD_ABLAGE"
_SETTINGS_FILE = "settings.toml"
_GENERATION_FILE = "reporter-generation"
_FORMAT_FILE = "format"
# The number of the layout of the app data. It goes up when a version changes that layout.
FORMAT = 1


def app_data_dir() -> Path:
    """Folder of the app data. Tests and CI point it elsewhere with DARKCAD_APP_DATA."""
    override = os.environ.get(_APP_DATA_ENV)
    if override:
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "DarkCAD"
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "DarkCAD"
    return Path.home() / ".local" / "share" / "darkcad"


def storage_root() -> Path | None:
    """The storage folder: fixed once in the settings, or the practice folder of a test run."""
    override = os.environ.get(_STORAGE_ENV)
    if override:
        return Path(override)
    settings = app_data_dir() / _SETTINGS_FILE
    if not settings.is_file():
        return None
    with settings.open("rb") as handle:
        location = tomllib.load(handle).get("ablage")
    return Path(location) if isinstance(location, str) and location else None


def check_format() -> None:
    """Refuses to work on app data written by a newer version of DarkCAD."""
    kept = files.read(app_data_dir() / _FORMAT_FILE)
    if kept is None:
        files.write(app_data_dir() / _FORMAT_FILE, str(FORMAT).encode("ascii"))
    elif int(kept) > FORMAT:
        raise Rejection(
            Code.NEWER_APP_DATA,
            f"Die App-Daten stammen von einer neueren Version von DarkCAD (Format {int(kept)}, "
            f"diese Version kennt {FORMAT}). Bitte DarkCAD aktualisieren.",
        )


def imprint() -> dict[str, tuple[int, int, int]]:
    """The imprint of what the app data keeps for good: settings, format, access.

    Left out is what the processes of DarkCAD change all the time on their own.
    """
    folder = app_data_dir()
    passing = tuple(folder / name for name in ("locks", "sessions", "tickets", _GENERATION_FILE))
    return files.imprint(folder, leave_out=passing)


def next_generation() -> int:
    """Count one up and keep it, so every start of the reporter gets a higher generation."""
    counter = app_data_dir() / _GENERATION_FILE
    kept = files.read(counter)
    following = (int(kept) if kept is not None else 0) + 1
    files.write(counter, str(following).encode("ascii"))
    return following
