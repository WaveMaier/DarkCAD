import hashlib
import itertools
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
    return root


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
