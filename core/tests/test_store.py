"""The storage layer: files are written whole, projects and revisions appear whole, a history
reads back unchanged, and write protection is the lock."""

import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from darkcad.domain import history as entries
from darkcad.domain.history import Kind
from darkcad.domain.project import Project, Revision, Rubrik
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules
from darkcad.store import files, history, layout, projects, protection

HAUBE = Project(Rubrik.ABSCHIRMKAEFIG, 1, "Haube")
REV1 = Revision(HAUBE, 1)
REV2 = Revision(HAUBE, 2)
WHEN = datetime(2026, 12, 2, 3, 14, 7, tzinfo=timezone(timedelta(hours=1)))

posix_only = pytest.mark.skipif(
    not protection.SUPPORTED, reason="write protection under Windows comes with the Windows version"
)


def test_a_file_is_written_whole_and_replaced_whole(tmp_path: Path) -> None:
    target = tmp_path / "a" / "b" / "regeln.md"
    assert files.read(target) is None
    files.write(target, b"alt")
    files.write(target, b"neu")
    assert files.read(target) == b"neu"
    assert [p.name for p in target.parent.iterdir()] == ["regeln.md"]


WRITER = """
import sys
from pathlib import Path
from darkcad.store import files
target, size = Path(sys.argv[1]), int(sys.argv[2])
print("ready", flush=True)
while True:
    files.write(target, b"A" * size)
    files.write(target, b"B" * size)
"""


def test_a_writer_that_is_killed_leaves_the_file_old_or_new_never_half(tmp_path: Path) -> None:
    target = tmp_path / "modell.bin"
    size = 4 * 1024 * 1024
    files.write(target, b"A" * size)
    for _ in range(5):
        command = [sys.executable, "-c", WRITER, str(target), str(size)]
        with subprocess.Popen(command, stdout=subprocess.PIPE) as writer:
            assert writer.stdout is not None
            assert writer.stdout.readline().strip() == b"ready"
            writer.kill()
        content = target.read_bytes()
        assert content in (b"A" * size, b"B" * size)
    # What the killed writers left unfinished is not taken for a file and can be removed.
    assert list(files.checksums(tmp_path)) == ["modell.bin"]
    files.remove_unfinished(tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["modell.bin"]


def test_checksums_name_every_finished_file(tmp_path: Path) -> None:
    files.write(tmp_path / "a.step", b"a")
    files.write(tmp_path / "unter" / "b.step", b"b")
    files.write(tmp_path / f"{files.UNFINISHED}c.step.123", b"c")
    assert files.checksums(tmp_path) == {
        "a.step": files.checksum(tmp_path / "a.step"),
        "unter/b.step": files.checksum(tmp_path / "unter" / "b.step"),
    }
    assert files.checksums(tmp_path / "fehlt") == {}


@pytest.mark.parametrize(
    "text",
    [
        "Wand auf 1,2 mm verstärkt.",
        "",
        "\n",
        "Zeile 1\nZeile 2\n",
        "## 2026-12-02T03:14:07+01:00 · Klartext · wer\n\n```\nnicht echt\n```\n",
        "```python\nprint('`````')\n```",
        "mit\r\nWindows-Zeilenende",
    ],
    ids=["plain", "empty", "newline", "lines", "looks like an entry", "backticks", "crlf"],
)
def test_a_history_reads_back_unchanged(tmp_path: Path, text: str) -> None:
    first = entries.entry(WHEN, Kind.TEXT, "Claude Code", text)
    second = entries.entry(WHEN + timedelta(seconds=5), Kind.REPORT, "Prüfer · Claude", "{}")
    file = entries.file_name(WHEN, "Claude Code")
    assert file == "2026-12-02_03-14-07_Claude-Code.md"
    history.append(tmp_path, file, first)
    history.append(tmp_path, file, second)
    assert history.read(tmp_path) == [first, second]


def test_a_history_is_read_from_all_its_files_in_order_of_time(tmp_path: Path) -> None:
    late = entries.entry(WHEN + timedelta(hours=1), Kind.TEXT, "A", "später")
    early = entries.entry(WHEN.astimezone(UTC), Kind.TEXT, "B", "früher")
    history.append(tmp_path, entries.file_name(late.time, "A"), late)
    history.append(tmp_path, entries.file_name(early.time, "B"), early)
    assert [e.text for e in history.read(tmp_path)] == ["früher", "später"]
    assert history.read(tmp_path / "fehlt") == []
    assert entries.entry(WHEN, Kind.TEXT, "  zwei\nZeilen ", "x").who == "zwei Zeilen"


def test_a_project_is_created_with_its_first_revision(tmp_path: Path) -> None:
    assert projects.projects(tmp_path) == []
    assert projects.create(tmp_path, HAUBE) == REV1
    folder = tmp_path / "Projects" / "Abschirmkäfig" / "1_Haube" / "Rev1.0"
    assert sorted(p.name for p in folder.iterdir()) == [
        "FreeCAD",
        "Historie",
        "Inputs",
        "Outputs",
        "Rules",
    ]
    blech = Project(Rubrik.BLECH, 2, "Winkel")
    projects.create(tmp_path, blech)
    assert projects.projects(tmp_path) == [HAUBE, blech]
    assert projects.revisions(tmp_path, HAUBE) == [REV1]


def test_what_is_no_project_is_not_listed(tmp_path: Path) -> None:
    projects.create(tmp_path, HAUBE)
    rubrik = layout.rubrik_dir(tmp_path, Rubrik.ABSCHIRMKAEFIG)
    (rubrik / f"{files.UNFINISHED}2_Halb.77" / "Rev1.0").mkdir(parents=True)
    (rubrik / "Notizen").mkdir()
    (rubrik / "3_Datei").write_text("kein Ordner")
    (layout.project_dir(tmp_path, HAUBE) / "Rev1.0.bak").mkdir()
    assert projects.projects(tmp_path) == [HAUBE]
    assert projects.revisions(tmp_path, HAUBE) == [REV1]
    # The next creation removes what an ended process has left unfinished.
    projects.create(tmp_path, Project(Rubrik.ABSCHIRMKAEFIG, 4, "Neu"))
    assert not any(files.is_unfinished(p) for p in rubrik.iterdir())


def _fill(root: Path) -> Path:
    projects.create(root, HAUBE)
    folder = layout.revision_dir(root, REV1)
    files.write(folder / "Inputs" / "platine.step", b"input")
    files.write(folder / "Inputs" / "unter" / "foto.png", b"bild")
    files.write(layout.model_file(root, REV1), b"modell")
    files.write(folder / "FreeCAD" / "1_Haube_Rev1.0.FCBak", b"sicherung")
    files.write(folder / "Outputs" / "1_Haube_Rev1.0.step", b"ausgabe")
    projects.write_rules(root, ProjectRules(REV1), ("Immer Messing.",))
    return folder


def test_a_new_revision_takes_over_inputs_model_and_rules_byte_for_byte(tmp_path: Path) -> None:
    old = _fill(tmp_path)
    before = files.checksums(old)
    origin = entries.entry(WHEN, Kind.ORIGIN, "DarkCAD", "aus Rev1.0")
    projects.create_revision(tmp_path, REV1, REV2, origin)

    new = layout.revision_dir(tmp_path, REV2)
    assert files.checksums(new / "Inputs") == files.checksums(old / "Inputs")
    assert layout.model_file(tmp_path, REV2).read_bytes() == b"modell"
    assert [p.name for p in (new / "FreeCAD").iterdir()] == ["1_Haube_Rev2.0.FCStd"]
    assert projects.read_rules(tmp_path, ProjectRules(REV2)) == ("Immer Messing.",)
    assert list((new / "Outputs").iterdir()) == []
    assert history.read(new / "Historie") == [origin]
    assert files.checksums(old) == before
    assert projects.revisions(tmp_path, HAUBE) == [REV1, REV2]


@posix_only
def test_a_new_revision_of_a_locked_one_is_writable_and_leaves_it_locked(tmp_path: Path) -> None:
    old = _fill(tmp_path)
    protection.protect(old)
    projects.create_revision(tmp_path, REV1, REV2, entries.entry(WHEN, Kind.ORIGIN, "D", ""))
    new = layout.revision_dir(tmp_path, REV2)
    assert protection.is_protected(old)
    assert not protection.is_protected(new)
    files.write(layout.model_file(tmp_path, REV2), b"weiter")
    protection.unprotect(old)


def test_a_snapshot_follows_model_rules_inputs_and_outputs(tmp_path: Path) -> None:
    folder = _fill(tmp_path)
    first = projects.snapshot(tmp_path, REV1)
    assert first.model == files.checksum(layout.model_file(tmp_path, REV1))
    assert set(first.inputs) == {"platine.step", "unter/foto.png"}
    assert set(first.outputs) == {"1_Haube_Rev1.0.step"}
    assert projects.snapshot(tmp_path, REV1) == first

    files.write(layout.model_file(tmp_path, REV1), b"modell 2")
    second = projects.snapshot(tmp_path, REV1)
    assert second.model != first.model
    assert (second.rules, second.inputs, second.outputs) == (
        first.rules,
        first.inputs,
        first.outputs,
    )
    seen = {second.rules}
    for scope in (RubrikRules(Rubrik.ABSCHIRMKAEFIG), DrawingRules(), ProjectRules(REV1)):
        projects.write_rules(tmp_path, scope, ("Neu.",))
        seen.add(projects.snapshot(tmp_path, REV1).rules)
    assert len(seen) == 4
    files.write(folder / "Inputs" / "platine.step", b"input 2")
    assert projects.snapshot(tmp_path, REV1).inputs != first.inputs
    (folder / "Outputs" / "1_Haube_Rev1.0.step").unlink()
    assert projects.snapshot(tmp_path, REV1).outputs == {}


def test_a_revision_without_a_model_has_none(tmp_path: Path) -> None:
    projects.create(tmp_path, HAUBE)
    assert projects.snapshot(tmp_path, REV1).model == ""
    # The rules of another Rubrik do not apply.
    before = projects.snapshot(tmp_path, REV1).rules
    projects.write_rules(tmp_path, RubrikRules(Rubrik.BLECH), ("Nur Blech.",))
    assert projects.snapshot(tmp_path, REV1).rules == before


def test_rule_files_lie_where_the_plan_says(tmp_path: Path) -> None:
    assert layout.rule_file(tmp_path, RubrikRules(Rubrik.ABSCHIRMKAEFIG)) == (
        tmp_path / "Rules" / "Abschirmkäfig.md"
    )
    assert layout.rule_file(tmp_path, DrawingRules()) == tmp_path / "Rules" / "Zeichnungen.md"
    assert layout.rule_file(tmp_path, ProjectRules(REV2)) == (
        tmp_path / "Projects/Abschirmkäfig/1_Haube/Rev2.0/Rules/Projektregeln.md"
    )
    assert projects.read_rules(tmp_path, DrawingRules()) == ()
    # A file edited by hand, with a byte order mark and empty lines.
    files.write(layout.rule_file(tmp_path, DrawingRules()), "\ufeffA\r\n\r\nB".encode())
    assert projects.read_rules(tmp_path, DrawingRules()) == ("A", "B")


def test_changed_is_the_latest_change_in_the_revision(tmp_path: Path) -> None:
    folder = _fill(tmp_path)
    os.utime(folder / "Inputs" / "unter" / "foto.png", (2_000_000_000, 2_000_000_000))
    assert projects.changed(tmp_path, REV1) == 2_000_000_000


@posix_only
def test_write_protection_is_the_lock(tmp_path: Path) -> None:
    folder = _fill(tmp_path)
    assert not protection.is_protected(folder)
    protection.protect(folder)
    assert protection.is_protected(folder)
    for part in ("Inputs/platine.step", "Inputs/unter", "FreeCAD", "Rules/Projektregeln.md"):
        assert not files.is_writable(folder / part), part
    assert files.is_writable(folder / "Historie")
    history.append(folder / "Historie", "x.md", entries.entry(WHEN, Kind.LOCK, "DarkCAD", "{}"))

    # One writable folder of the four: the revision does not count as locked.
    files.set_writable(folder / "Outputs", True)
    assert not protection.is_protected(folder)
    protection.protect(folder)

    protection.unprotect(folder)
    assert not protection.is_protected(folder)
    files.write(folder / "Inputs" / "unter" / "foto.png", b"neu")


@posix_only
@pytest.mark.skipif(
    sys.platform != "win32" and os.geteuid() == 0, reason="root writes whatever the rights say"
)
def test_a_protected_revision_cannot_be_written(tmp_path: Path) -> None:
    folder = _fill(tmp_path)
    protection.protect(folder)
    with pytest.raises(PermissionError):
        files.write(folder / "Inputs" / "neu.step", b"x")
    with pytest.raises(PermissionError):
        files.write(layout.model_file(tmp_path, REV1), b"x")
    protection.unprotect(folder)
