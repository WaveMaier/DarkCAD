from pathlib import Path

import pytest

from darkcad.state import appdata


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
