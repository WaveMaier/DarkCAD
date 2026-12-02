import hashlib
import itertools
import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from darkcad.domain.command import Request
from darkcad.state import access

# The secret of the app in the tests that need a running app.
APP_SECRET = "geheimnis-der-app"


@pytest.fixture
def ablage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A practice storage folder and app data of its own, for this process and its children."""
    root = tmp_path / "11_DarkCAD"
    root.mkdir()
    monkeypatch.setenv("DARKCAD_ABLAGE", str(root))
    monkeypatch.setenv("DARKCAD_APP_DATA", str(tmp_path / "app-data"))
    _install_fake_freecad(tmp_path)
    return root


def _install_fake_freecad(tmp_path: Path) -> None:
    """A FreeCAD without a window that is the stand-in of the tests, named in the settings."""
    place = tmp_path / "freecad"
    inside = ("Contents", "Resources", "bin") if sys.platform == "darwin" else ("bin",)
    program = place.joinpath(*inside, "freecadcmd")
    program.parent.mkdir(parents=True)
    stand_in = Path(__file__).with_name("fake_freecadcmd.py")
    program.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{stand_in}" "$@"\n', encoding="utf-8")
    program.chmod(0o755)
    settings = tmp_path / "app-data" / "settings.toml"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(f"freecad = {json.dumps(str(place))}\n", encoding="utf-8")


@pytest.fixture
def running_app(ablage: Path) -> str:
    """The app runs: its secret counts."""
    access.app_started(hashlib.sha256(APP_SECRET.encode()).hexdigest())
    return APP_SECRET


@pytest.fixture
def ask() -> Callable[..., Request]:
    """Makes requests, each with a new request id."""
    numbers = itertools.count(1)

    def new(expected: str | None = None) -> Request:
        return Request(f"test-{next(numbers):08d}", expected)

    return new
