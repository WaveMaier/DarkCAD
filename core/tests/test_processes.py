"""Many processes at once and processes that end on the way: no change is lost, nothing is done
twice, nothing stays half done. Every test here works with real processes of the command line."""

import json
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from darkcad.domain.command import Request
from darkcad.domain.history import Kind
from darkcad.domain.project import Revision
from darkcad.domain.report import Result, RuleResult
from darkcad.domain.rules import DrawingRules, ProjectRules
from darkcad.services import history, projects, release, rules
from darkcad.state import locks
from darkcad.store import files, layout, protection

Ask = Callable[..., Request]
HERE = Path(__file__).parent
CRASHED = 70
REJECTED = 3
WHEN = datetime(2026, 12, 2, 3, 14, 7, tzinfo=timezone(timedelta(hours=1)))

posix_only = pytest.mark.skipif(
    not protection.SUPPORTED, reason="CAD Lock under Windows comes with the Windows version"
)


def darkcad(*arguments: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
    """Runs the command line as a process of its own."""
    return _run([sys.executable, "-m", "darkcad", *arguments], stdin)


def crash(when: str, where: str, *arguments: str, stdin: str = "") -> None:
    """Runs the command line and ends it the hard way at one point."""
    ended = _run([sys.executable, str(HERE / "crash.py"), when, where, *arguments], stdin)
    assert ended.returncode == CRASHED, f"did not get to {when} {where}: {ended.stderr}"


def _run(command: list[str], stdin: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, input=stdin, capture_output=True, text=True, encoding="utf-8", check=False
    )


def together(count: int, *task: str) -> None:
    """Starts that many workers and lets them all go at the same moment."""
    workers = [
        subprocess.Popen(
            [sys.executable, str(HERE / "worker.py"), task[0], str(number), *task[1:]],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for number in range(1, count + 1)
    ]
    for worker in workers:
        assert worker.stdout is not None
        assert worker.stdout.readline().strip() == b"ready"
    for worker in workers:
        assert worker.stdin is not None
        worker.stdin.write(b"go\n")
        worker.stdin.flush()
    for worker in workers:
        _, errors = worker.communicate(timeout=120)
        assert worker.returncode == 0, errors.decode()


def no_leftovers(ablage: Path) -> None:
    assert [p for p in ablage.rglob("*") if files.is_unfinished(p)] == []


# --- many processes at once ----------------------------------------------------------------


def test_creations_at_the_same_time_get_different_numbers(ablage: Path) -> None:
    together(8, "project")
    listed = [project for project, _ in projects.listing()]
    assert [p.number for p in listed] == list(range(1, 9))
    assert {p.name for p in listed} == {f"Teil-{n}" for n in range(1, 9)}
    no_leftovers(ablage)


def test_revisions_at_the_same_time_get_different_numbers(ablage: Path, ask: Ask) -> None:
    assert projects.create("Blech", "Winkel", ask()).rejected is None
    together(6, "revision", "1")
    numbers = [one.revision.number for one in projects.listing()[0][1]]
    assert numbers == list(range(1, 8))
    no_leftovers(ablage)


def test_twenty_processes_change_the_same_rules_and_no_change_is_lost(
    ablage: Path, ask: Ask
) -> None:
    assert projects.create("Blech", "Winkel", ask()).rejected is None
    revision = projects.find(1)
    together(20, "rule", "1")
    in_project = rules.read(ProjectRules(revision))[0]
    for_drawings = rules.read(DrawingRules())[0]
    assert sorted(in_project) == sorted(f"Projektregel von {n}." for n in range(1, 21))
    assert sorted(for_drawings) == sorted(f"Zeichnungsregel von {n}." for n in range(1, 21))
    # No file is half written: each one is exactly its rules, line by line.
    for scope, kept in ((ProjectRules(revision), in_project), (DrawingRules(), for_drawings)):
        content = layout.rule_file(ablage, scope).read_bytes().decode()
        assert content == "".join(f"{rule}\n" for rule in kept)
    no_leftovers(ablage)


# --- a command that ends on the way --------------------------------------------------------

COMMAND_POINTS = [
    ("before", "darkcad.state.receipts:note"),
    ("after", "darkcad.state.receipts:note"),
    ("after", "darkcad.store.projects:write_rules"),
    ("before", "darkcad.state.receipts:keep"),
    ("after", "darkcad.state.receipts:keep"),
]


@pytest.mark.parametrize(("when", "where"), COMMAND_POINTS)
def test_a_command_that_ends_at_any_point_runs_exactly_once_when_repeated(
    ablage: Path, when: str, where: str
) -> None:
    scope = DrawingRules()
    command = [
        "regel-hinzufuegen",
        "--zeichnungen",
        "--text",
        "Maßstab 1:1.",
        "--anfrage",
        "test-absturz-1",
        "--erwartet",
        rules.read(scope)[1],
    ]
    crash(when, where, *command)
    # Its lock is free at once: the repeated command does not have to wait for it.
    started = time.monotonic()
    repeated = darkcad(*command)
    assert time.monotonic() - started < locks.WAIT / 2
    assert repeated.returncode == 0, repeated.stderr
    assert rules.read(scope)[0] == ("Maßstab 1:1.",)
    assert darkcad(*command).stdout == repeated.stdout
    assert rules.read(scope)[0] == ("Maßstab 1:1.",)
    no_leftovers(ablage)


CREATE_POINTS = [
    ("after", "darkcad.state.receipts:note"),
    ("after", "darkcad.store.files:make_folders@2"),
    ("before", "darkcad.store.files:move_into_place"),
    ("after", "darkcad.store.files:move_into_place"),
]


@pytest.mark.parametrize(("when", "where"), CREATE_POINTS)
def test_a_project_is_there_completely_or_not_at_all(ablage: Path, when: str, where: str) -> None:
    command = [
        "projekt-anlegen",
        "--rubrik",
        "Blech",
        "--name",
        "Winkel",
        "--anfrage",
        "test-neu-1",
    ]
    crash(when, where, *command)
    listed = projects.listing()
    assert len(listed) <= 1
    for project, revisions in listed:
        there = layout.revision_dir(ablage, revisions[0].revision)
        assert sorted(p.name for p in there.iterdir()) == sorted(layout.REVISION_FOLDERS)
        assert project.folder == "1_Winkel"

    assert darkcad(*command).returncode == 0
    assert [(p.folder, len(r)) for p, r in projects.listing()] == [("1_Winkel", 1)]
    # The next creation gets the next number and clears away what was left unfinished.
    again = darkcad(
        "projekt-anlegen", "--rubrik", "Blech", "--name", "Halter", "--anfrage", "test-neu-2"
    )
    assert again.returncode == 0
    assert [p.folder for p, _ in projects.listing()] == ["1_Winkel", "2_Halter"]
    no_leftovers(ablage)


REVISION_POINTS = [
    ("after", "darkcad.store.files:copy"),
    ("after", "darkcad.store.files:copy@3"),
    ("before", "darkcad.store.history:append"),
    ("before", "darkcad.store.files:move_into_place"),
    ("after", "darkcad.store.files:move_into_place"),
]


@pytest.mark.parametrize(("when", "where"), REVISION_POINTS)
def test_a_revision_is_there_completely_or_not_at_all(
    ablage: Path, ask: Ask, when: str, where: str
) -> None:
    assert projects.create("Blech", "Winkel", ask()).rejected is None
    source = projects.find(1)
    folder = layout.revision_dir(ablage, source)
    files.write(folder / "Inputs" / "a.step", b"a")
    files.write(folder / "Inputs" / "b.step", b"b")
    files.write(layout.model_file(ablage, source), b"modell")
    before = files.checksums(folder)

    command = ["revision-anlegen", "1", "--revision", "1", "--anfrage", "test-rev-1"]
    crash(when, where, *command)
    assert len(projects.listing()[0][1]) in (1, 2)
    assert darkcad(*command).returncode == 0
    assert darkcad(*command).returncode == 0

    assert [one.revision.folder for one in projects.listing()[0][1]] == ["Rev1.0", "Rev2.0"]
    new = Revision(source.project, 2)
    assert files.checksums(layout.revision_dir(ablage, new) / "Inputs") == {
        name.removeprefix("Inputs/"): checksum
        for name, checksum in before.items()
        if name.startswith("Inputs/")
    }
    assert layout.model_file(ablage, new).read_bytes() == b"modell"
    assert [entry.kind for entry in history.read(new)] == [Kind.ORIGIN]
    assert files.checksums(folder) == before
    no_leftovers(ablage)


# --- CAD Lock and unlocking that end on the way --------------------------------------------


def checked(ablage: Path, ask: Ask) -> Revision:
    """A revision with a model, an input, rules and a valid report."""
    assert projects.create("Blech", "Winkel", ask()).rejected is None
    revision = projects.find(1)
    folder = layout.revision_dir(ablage, revision)
    files.write(layout.model_file(ablage, revision), b"modell")
    files.write(folder / "Inputs" / "platine.step", b"input")
    files.write(folder / "Outputs" / "alt.dxf", b"ausgabe")
    scope = ProjectRules(revision)
    assert rules.add(scope, "Immer Messing.", ask(rules.read(scope)[1])).rejected is None
    result = RuleResult("Projekt", 1, Result.FULFILLED, "Material am Teil: Messing")
    release.report(revision, "Prüfer", [result], WHEN)
    return revision


def protected_parts(ablage: Path, revision: Revision) -> list[Path]:
    folder = layout.revision_dir(ablage, revision)
    return [p for name in layout.PROTECTED for p in (folder / name, *(folder / name).rglob("*"))]


def add_project_rule(request: str) -> subprocess.CompletedProcess[str]:
    """The next access to the revision: a command that wants to change it."""
    seen = rules.read(ProjectRules(projects.find(1)))[1]
    return darkcad(
        "regel-hinzufuegen",
        "--projekt",
        "1",
        "--text",
        "Neu.",
        "--anfrage",
        request,
        "--erwartet",
        seen,
    )


# STEP, six DXF and the exploded drawing.
OUTPUT_FILES = 8
LOCK_POINTS = [
    ("after", "darkcad.state.operations:begin"),
    # The old outputs are put aside, then the new ones are put in place.
    ("after", "darkcad.store.files:move_into_place"),
    ("after", "darkcad.store.files:move_into_place@2"),
    ("after", "darkcad.store.history:append"),
    ("after", "darkcad.store.files:set_writable"),
    ("after", "darkcad.store.files:set_writable@4"),
    ("before", "darkcad.state.operations:end"),
    ("after", "darkcad.state.operations:end"),
]


@posix_only
@pytest.mark.parametrize(("when", "where"), LOCK_POINTS)
def test_cad_lock_that_ends_on_the_way_is_finished_by_the_next_access(
    ablage: Path, ask: Ask, running_app: str, when: str, where: str
) -> None:
    revision = checked(ablage, ask)
    seen = release.state(revision).version
    command = ["sperren", "1", "--anfrage", "test-lock-1", "--erwartet", seen]
    crash(when, where, *command, stdin=f"{running_app}\n")

    refused = add_project_rule("test-danach-1")
    assert refused.returncode == REJECTED, refused.stdout
    assert "(locked)" in refused.stderr
    assert release.state(revision).locked
    assert not any(files.is_writable(part) for part in protected_parts(ablage, revision))
    outputs = sorted(files.checksums(layout.revision_dir(ablage, revision) / "Outputs"))
    assert len(outputs) == OUTPUT_FILES, outputs
    assert "alt.dxf" not in outputs

    # The same request once more: its receipt, and still exactly one CAD Lock in the history.
    repeated = darkcad(*command, stdin=f"{running_app}\n")
    assert repeated.returncode == 0, repeated.stderr
    assert "CAD Lock" in repeated.stdout
    locks_kept = [entry for entry in history.read(revision) if entry.kind is Kind.LOCK]
    assert len(locks_kept) == 1
    assert json.loads(locks_kept[0].text)["anfrage"] == "test-lock-1"
    protection.unprotect(layout.revision_dir(ablage, revision))


UNLOCK_POINTS = [
    ("after", "darkcad.state.operations:begin"),
    ("after", "darkcad.store.files:set_writable"),
    ("after", "darkcad.store.files:set_writable@5"),
    ("before", "darkcad.store.history:append"),
    ("after", "darkcad.store.history:append"),
    ("after", "darkcad.state.operations:end"),
]


@posix_only
@pytest.mark.parametrize(("when", "where"), UNLOCK_POINTS)
def test_unlocking_that_ends_on_the_way_is_finished_by_the_next_access(
    ablage: Path, ask: Ask, running_app: str, when: str, where: str
) -> None:
    revision = checked(ablage, ask)
    locked = release.lock(revision, running_app, ask(release.state(revision).version), WHEN)
    assert locked.rejected is None, locked.text
    command = ["entsperren", "1", "--anfrage", "test-unlock-1", "--erwartet", locked.result]
    secrets = f"{running_app}\nadmin\nadmin\n"
    crash(when, where, *command, stdin=secrets)

    accepted = add_project_rule("test-danach-1")
    assert accepted.returncode == 0, accepted.stderr
    assert not release.state(revision).locked
    assert all(files.is_writable(part) for part in protected_parts(ablage, revision))
    unlocks = [entry for entry in history.read(revision) if entry.kind is Kind.UNLOCK]
    assert len(unlocks) == 1

    # The same request once more changes nothing. Where its receipt was not kept before the end,
    # it is refused now: the revision is no longer what the request expected, because the rule
    # above has changed it since.
    assert darkcad(*command, stdin=secrets).returncode in (0, REJECTED)
    assert [e for e in history.read(revision) if e.kind is Kind.UNLOCK] == unlocks
    assert not release.state(revision).locked
