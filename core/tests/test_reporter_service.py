"""The background service as its parent sees it: frames on standard output, end on closed input."""

import os
import shutil
import struct
import subprocess
import sys
from collections.abc import Iterator
from importlib.metadata import version
from pathlib import Path

import pytest
from frames import Service

from darkcad._gen.darkbot.control.v1 import stream_pb2, topics_pb2
from darkcad._gen.darkcad.v1 import app_pb2, status_pb2
from darkcad._gen.schema import SCHEMA_ID

STATUS = topics_pb2.TOPIC_ID_DARKCAD_STATUS
TOPICS = [STATUS, *range(STATUS + 1, topics_pb2.TOPIC_ID_DARKCAD_CLIENTS + 1)]


@pytest.fixture
def storage(tmp_path: Path) -> Path:
    return tmp_path / "work" / "11_DarkCAD"


@pytest.fixture
def service(tmp_path: Path, storage: Path) -> Iterator[Service]:
    storage.parent.mkdir()
    running = Service(tmp_path / "appdata", storage)
    yield running
    running.kill()


def _status(frame_state: stream_pb2.StateFull) -> status_pb2.CoreStatus:
    status = status_pb2.CoreStatus()
    status.ParseFromString(frame_state.payload)
    return status


def test_hello_then_the_current_state(service: Service) -> None:
    hello = service.next_frame().hello
    assert hello.project == topics_pb2.PROJECT_ID_DARKCAD
    assert hello.schema_id == SCHEMA_ID
    assert hello.generation == 1
    assert list(hello.topics) == TOPICS

    state = service.next_frame().state
    assert state.topic == STATUS
    assert (state.generation, state.seq) == (1, 1)
    assert state.source_id == hello.source_id
    assert state.quality == stream_pb2.STATE_QUALITY_OK
    assert _status(state).core_version == version("darkcad")
    assert _status(state).storage_state == status_pb2.STORAGE_STATE_MISSING


def test_sends_only_on_change(service: Service, storage: Path) -> None:
    service.started()
    assert service.silent_for(1.5)

    storage.mkdir()
    appeared = service.next_state(STATUS)
    assert appeared.seq == len(TOPICS) + 1
    assert _status(appeared).storage_state == status_pb2.STORAGE_STATE_OK
    # With the storage the rules can be read: their topic follows, and then nothing.
    assert service.next_state(topics_pb2.TOPIC_ID_DARKCAD_RULES).seq == appeared.seq + 1
    assert service.silent_for(1.5)

    (storage.parent / "unrelated.txt").write_text("x", encoding="utf-8")
    assert service.silent_for(1.5)

    storage.rmdir()
    gone = service.next_state(STATUS)
    assert _status(gone).storage_state == status_pb2.STORAGE_STATE_MISSING


def test_a_new_project_is_pushed_without_being_asked_for(
    service: Service, storage: Path, tmp_path: Path
) -> None:
    storage.mkdir()
    service.started()
    env = {
        **os.environ,
        "DARKCAD_APP_DATA": str(tmp_path / "appdata"),
        "DARKCAD_ABLAGE": str(storage),
    }
    create = [sys.executable, "-m", "darkcad", "projekt-anlegen", "--rubrik", "Blech"]
    subprocess.run([*create, "--name", "Winkel", "--anfrage", "test-00000001"], env=env, check=True)
    projects = app_pb2.ProjectsState.FromString(
        service.next_state(topics_pb2.TOPIC_ID_DARKCAD_PROJECTS).payload
    )
    assert projects.projects == 1
    assert projects.version


def test_sees_the_storage_folder_appear_below_a_folder_that_was_missing(
    tmp_path: Path, storage: Path
) -> None:
    running = Service(tmp_path / "appdata", storage)
    try:
        running.next_frame()
        assert _status(running.next_frame().state).storage_state == status_pb2.STORAGE_STATE_MISSING
        storage.mkdir(parents=True)
        assert _status(running.next_state(STATUS)).storage_state == status_pb2.STORAGE_STATE_OK
    finally:
        running.kill()


def test_ends_when_the_parent_closes_standard_input(service: Service) -> None:
    service.next_frame()
    assert service.close_stdin_and_wait() == 0


def test_generation_rises_across_restarts(tmp_path: Path, storage: Path) -> None:
    generations = []
    for _ in range(2):
        running = Service(tmp_path / "appdata", storage)
        try:
            generations.append(running.next_frame().hello.generation)
            running.close_stdin_and_wait()
        finally:
            running.kill()
    assert generations == [1, 2]


def test_keeps_watching_when_the_folder_above_is_removed_and_comes_back(
    service: Service, storage: Path
) -> None:
    service.next_frame()
    assert _status(service.next_frame().state).storage_state == status_pb2.STORAGE_STATE_MISSING
    storage.mkdir()
    assert _status(service.next_state(STATUS)).storage_state == status_pb2.STORAGE_STATE_OK
    for _ in range(3):
        shutil.rmtree(storage.parent)
        gone = service.next_state(STATUS)
        assert _status(gone).storage_state == status_pb2.STORAGE_STATE_MISSING
        storage.mkdir(parents=True)
        back = service.next_state(STATUS)
        assert _status(back).storage_state == status_pb2.STORAGE_STATE_OK


def test_a_service_that_cannot_report_any_more_ends_instead_of_staying_silent(
    tmp_path: Path, storage: Path
) -> None:
    storage.parent.mkdir()
    env = {
        **os.environ,
        "DARKCAD_APP_DATA": str(tmp_path / "appdata"),
        "DARKCAD_ABLAGE": str(storage),
    }
    command = [sys.executable, "-m", "darkcad", "dienst"]
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env
    ) as running:
        assert running.stdout is not None
        assert running.stderr is not None
        for _ in range(2):
            (length,) = struct.unpack(">I", running.stdout.read(4))
            running.stdout.read(length)
        # Nobody reads the reports any more, but the input stays open: the parent is still there.
        running.stdout.close()
        storage.mkdir()
        try:
            assert running.wait(timeout=15) != 0
            assert b"Traceback" in running.stderr.read()
        finally:
            running.kill()
