"""Where the app data lives, and what DarkCAD keeps there.

This is the one file that knows the per-system location of the app data.
"""

import os
import sys
import tomllib
from pathlib import Path

_APP_DATA_ENV = "DARKCAD_APP_DATA"
_STORAGE_ENV = "DARKCAD_ABLAGE"
_SETTINGS_FILE = "settings.toml"
_GENERATION_FILE = "reporter-generation"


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


def next_generation() -> int:
    """Count one up and keep it, so every start of the reporter gets a higher generation."""
    folder = app_data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    counter = folder / _GENERATION_FILE
    current = int(counter.read_text(encoding="ascii")) if counter.exists() else 0
    following = current + 1
    scratch = counter.with_name(f"{counter.name}.{os.getpid()}.tmp")
    scratch.write_text(str(following), encoding="ascii")
    scratch.replace(counter)
    return following
