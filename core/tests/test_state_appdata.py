import sys
from pathlib import Path

import pytest

from darkcad.state import appdata, doorcopy


@pytest.fixture
def app_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DARKCAD_APP_DATA", str(tmp_path))
    monkeypatch.delenv("DARKCAD_ABLAGE", raising=False)
    return tmp_path


def test_generation_rises_with_every_call(app_data: Path) -> None:
    assert [appdata.next_generation() for _ in range(3)] == [1, 2, 3]
    assert (app_data / "reporter-generation").read_text(encoding="ascii") == "3"


def test_generation_refuses_a_damaged_counter(app_data: Path) -> None:
    (app_data / "reporter-generation").write_text("not a number", encoding="ascii")
    with pytest.raises(ValueError):
        appdata.next_generation()


def test_storage_root_is_unset_without_settings(app_data: Path) -> None:
    assert appdata.storage_root() is None


def test_storage_root_comes_from_the_settings(app_data: Path) -> None:
    (app_data / "settings.toml").write_text('ablage = "/somewhere/11_DarkCAD"\n', encoding="utf-8")
    assert appdata.storage_root() == Path("/somewhere/11_DarkCAD")


def test_practice_folder_of_a_test_run_wins(
    app_data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (app_data / "settings.toml").write_text('ablage = "/somewhere/11_DarkCAD"\n', encoding="utf-8")
    monkeypatch.setenv("DARKCAD_ABLAGE", "/practice")
    assert appdata.storage_root() == Path("/practice")


def test_the_built_program_puts_a_copy_of_itself_where_the_ais_find_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle = tmp_path / "DarkCAD.app" / "darkcad"
    (bundle / "_internal").mkdir(parents=True)
    program = bundle / appdata.mcp_program().name
    program.write_bytes(b"build 1")
    (bundle / "_internal" / "lib.so").write_bytes(b"lib")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "home"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(program))

    doorcopy.refresh()
    copy = appdata.mcp_program()
    assert copy.read_bytes() == b"build 1"
    assert not copy.is_symlink()
    assert (copy.parent / "_internal" / "lib.so").read_bytes() == b"lib"
    # The same build again changes nothing; another build replaces the copy as a whole.
    kept = copy.stat().st_mtime_ns
    doorcopy.refresh()
    assert copy.stat().st_mtime_ns == kept
    program.write_bytes(b"build 2, larger")
    (bundle / "_internal" / "lib.so").unlink()
    doorcopy.refresh()
    assert copy.read_bytes() == b"build 2, larger"
    assert not (copy.parent / "_internal" / "lib.so").exists()
    assert [entry.name for entry in copy.parent.parent.iterdir()] == [copy.parent.name]
