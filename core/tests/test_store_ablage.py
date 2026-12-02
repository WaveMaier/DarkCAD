import os
import sys
from pathlib import Path

import pytest

from darkcad.domain.status import StorageState
from darkcad.store.ablage import storage_state


def test_missing_when_not_configured_or_absent(tmp_path: Path) -> None:
    assert storage_state(None) is StorageState.MISSING
    assert storage_state(tmp_path / "absent") is StorageState.MISSING


def test_ok_when_readable_folder(tmp_path: Path) -> None:
    assert storage_state(tmp_path) is StorageState.OK


def test_unreadable_when_a_file_sits_there(tmp_path: Path) -> None:
    blocker = tmp_path / "ablage"
    blocker.write_text("no folder", encoding="utf-8")
    assert storage_state(blocker) is StorageState.UNREADABLE


@pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs a user whose read access a mode change can take away",
)
def test_unreadable_without_read_access(tmp_path: Path) -> None:
    locked = tmp_path / "ablage"
    locked.mkdir()
    locked.chmod(0o000)
    try:
        assert storage_state(locked) is StorageState.UNREADABLE
        # The same for a folder below one that may not be entered.
        assert storage_state(locked / "11_DarkCAD") is StorageState.UNREADABLE
    finally:
        locked.chmod(0o700)
