"""The tasks of the core on a practice storage: projects, revisions, rules, report, CAD Lock."""

import itertools
import json
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from darkcad.domain.access import Login
from darkcad.domain.command import Receipt, Request
from darkcad.domain.history import Kind
from darkcad.domain.project import Project, Revision, Rubrik
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.report import Result, RuleResult
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules, Scope
from darkcad.domain.stand import OutputsState, ReportState
from darkcad.services import app, history, projects, release, rules
from darkcad.state import access, locks, operations
from darkcad.store import files, layout, protection

Ask = Callable[..., Request]
WHEN = datetime(2026, 12, 2, 3, 14, 7, tzinfo=timezone(timedelta(hours=1)))
_ticks = itertools.count(1)


def later() -> datetime:
    """A time after every time handed out before, as a running clock gives it."""
    return WHEN + timedelta(seconds=next(_ticks))


ADMIN = Login("admin", "admin")

posix_only = pytest.mark.skipif(
    not protection.SUPPORTED, reason="CAD Lock under Windows comes with the Windows version"
)


def accepted(receipt: Receipt) -> str:
    assert receipt.rejected is None, receipt.text
    return receipt.result


def refused(receipt: Receipt, code: Code) -> None:
    assert receipt.rejected is code, (receipt.rejected, receipt.text)
    assert receipt.text
    assert receipt.result == ""


def new_project(ask: Ask, name: str = "Haube", rubrik: str = "Abschirmkäfig") -> Revision:
    accepted(projects.create(rubrik, name, ask()))
    return projects.find(max(p.number for p, _ in projects.listing()))


def add_rule(scope: Scope, text: str, ask: Ask) -> None:
    accepted(rules.add(scope, text, ask(rules.read(scope)[1])))


def full_report(revision: Revision) -> list[RuleResult]:
    """A report with one result for every rule that applies right now."""
    return [
        RuleResult(name, number, Result.FULFILLED, "gemessen", "1,2 mm")
        for name, scope in (
            ("Rubrik", RubrikRules(revision.project.rubrik)),
            ("Projekt", ProjectRules(revision)),
            ("Zeichnungen", DrawingRules()),
        )
        for number in range(1, len(rules.read(scope)[0]) + 1)
    ]


def lock(revision: Revision, secret: str, ask: Ask) -> Receipt:
    return release.lock(revision, secret, ask(release.state(revision).version), later())


def unlock(revision: Revision, secret: str, login: Login, ask: Ask) -> Receipt:
    return release.unlock(revision, secret, login, ask(release.state(revision).version), later())


# --- projects ------------------------------------------------------------------------------


def test_projects_get_running_numbers_across_all_rubrics(ablage: Path, ask: Ask) -> None:
    assert projects.listing() == []
    assert accepted(projects.create("Abschirmkäfig", " Haube links ", ask())) == (
        "Projects/Abschirmkäfig/1_Haube-links"
    )
    assert accepted(projects.create("blech", "Winkel", ask())) == "Projects/Blech/2_Winkel"
    assert accepted(projects.create("Housing", "Haube links", ask())).endswith("3_Haube-links")
    listed = projects.listing()
    assert [p for p, _ in listed] == [
        Project(Rubrik.ABSCHIRMKAEFIG, 1, "Haube-links"),
        Project(Rubrik.BLECH, 2, "Winkel"),
        Project(Rubrik.HOUSING, 3, "Haube-links"),
    ]
    first = listed[0][1][0]
    assert (first.revision.folder, first.locked) == ("Rev1.0", False)
    assert first.changed.tzinfo is not None


def test_a_name_exists_once_in_a_rubrik(ablage: Path, ask: Ask) -> None:
    new_project(ask, "Haube links")
    refused(projects.create("Abschirmkäfig", "haube_LINKS", ask()), Code.NAME_TAKEN)
    assert len(projects.listing()) == 1


@pytest.mark.parametrize(
    ("rubrik", "name", "code"),
    [
        ("Blech", "  ", Code.NAME_MISSING),
        ("Blech", "Ende.", Code.NAME_INVALID),
        ("Blech", "x" * 61, Code.NAME_INVALID),
        ("Gussteil", "Winkel", Code.UNKNOWN_RUBRIK),
    ],
)
def test_a_project_that_cannot_be_named_is_refused(
    ablage: Path, ask: Ask, rubrik: str, name: str, code: Code
) -> None:
    refused(projects.create(rubrik, name, ask()), code)
    assert projects.listing() == []


def test_the_same_request_gets_the_same_receipt_and_runs_once(ablage: Path, ask: Ask) -> None:
    request = ask()
    first = projects.create("Blech", "Winkel", request)
    assert projects.create("Blech", "Winkel", request) == first
    assert len(projects.listing()) == 1
    # A refused command keeps its receipt as well.
    request = ask()
    twin = projects.create("Blech", "Winkel", request)
    refused(twin, Code.NAME_TAKEN)
    assert projects.create("Blech", "Winkel", request) == twin


def test_a_request_id_with_another_content_is_refused_and_runs_nothing(
    ablage: Path, ask: Ask
) -> None:
    request = ask()
    accepted(projects.create("Blech", "Winkel", request))
    with pytest.raises(Rejection) as rejected:
        projects.create("Blech", "Halter", request)
    assert rejected.value.code is Code.REQUEST_REUSED
    assert len(projects.listing()) == 1
    with pytest.raises(Rejection) as rejected:
        projects.create("Blech", "Halter", Request("../kurz"))
    assert rejected.value.code is Code.REQUEST_ID_INVALID


def test_a_project_or_revision_that_is_not_there_is_refused(ablage: Path, ask: Ask) -> None:
    revision = new_project(ask)
    assert projects.find(1, 1) == revision
    with pytest.raises(Rejection) as rejected:
        projects.find(2)
    assert rejected.value.code is Code.UNKNOWN_PROJECT
    with pytest.raises(Rejection) as rejected:
        projects.find(1, 2)
    assert rejected.value.code is Code.UNKNOWN_REVISION
    assert "Rev1.0" in rejected.value.text


def test_without_a_storage_folder_every_command_is_refused(
    ablage: Path, ask: Ask, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DARKCAD_ABLAGE", str(ablage / "fehlt"))
    with pytest.raises(Rejection) as rejected:
        projects.create("Blech", "Winkel", ask())
    assert rejected.value.code is Code.STORAGE_UNAVAILABLE


# --- revisions -----------------------------------------------------------------------------


def test_revisions_follow_each_other_and_take_over_their_source(ablage: Path, ask: Ask) -> None:
    rev1 = new_project(ask)
    folder = layout.revision_dir(ablage, rev1)
    files.write(folder / "Inputs" / "platine.step", b"input")
    files.write(layout.model_file(ablage, rev1), b"modell")
    files.write(folder / "Outputs" / "alt.dxf", b"ausgabe")
    add_rule(ProjectRules(rev1), "Immer Messing.", ask)
    before = files.checksums(folder)

    assert accepted(projects.create_revision(rev1, ask(), WHEN)).endswith("1_Haube/Rev2.0")
    rev2 = projects.find(1)
    assert rev2 == Revision(rev1.project, 2)
    # The third one from the first one: it still gets the next number.
    assert accepted(projects.create_revision(rev1, ask(), WHEN)).endswith("1_Haube/Rev3.0")

    for new in (rev2, projects.find(1, 3)):
        there = layout.revision_dir(ablage, new)
        assert files.checksums(there / "Inputs") == files.checksums(folder / "Inputs")
        assert layout.model_file(ablage, new).read_bytes() == b"modell"
        assert rules.read(ProjectRules(new))[0] == ("Immer Messing.",)
        assert files.checksums(there / "Outputs") == {}
        state = release.state(new)
        assert (state.locked, state.report, state.outputs) == (
            False,
            ReportState.NONE,
            OutputsState.NONE,
        )
        (origin,) = history.read(new)
        assert (origin.kind, origin.who, origin.time) == (Kind.ORIGIN, "DarkCAD", WHEN)
        proof = json.loads(origin.text)
        assert proof["aus"] == "1_Haube_Rev1.0"
        assert proof["dateien"] == {
            "Inputs/platine.step": files.checksum(folder / "Inputs" / "platine.step"),
            "Rules/Projektregeln.md": files.checksum(folder / "Rules" / "Projektregeln.md"),
            f"FreeCAD/{new.identifier}.FCStd": files.checksum(layout.model_file(ablage, rev1)),
        }
    assert files.checksums(folder) == before


# --- rules ---------------------------------------------------------------------------------


def test_rules_are_changed_against_the_version_that_was_seen(ablage: Path, ask: Ask) -> None:
    scope = RubrikRules(Rubrik.BLECH)
    empty, seen = rules.read(scope)
    assert empty == ()
    after_first = accepted(rules.add(scope, " Immer Messing. ", ask(seen)))
    assert rules.read(scope) == (("Immer Messing.",), after_first)

    # Somebody who still has the old version is refused and changes nothing.
    stale = rules.add(scope, "Zu spät.", ask(seen))
    refused(stale, Code.VERSION_CONFLICT)
    assert "Rules/Blech.md" in stale.text
    assert rules.read(scope)[0] == ("Immer Messing.",)

    add_rule(scope, "Wand mindestens 1 mm.", ask)
    accepted(rules.change(scope, 1, "Immer Kupfer.", ask(rules.read(scope)[1])))
    accepted(rules.remove(scope, 2, ask(rules.read(scope)[1])))
    assert rules.read(scope)[0] == ("Immer Kupfer.",)
    assert (ablage / "Rules" / "Blech.md").read_bytes() == b"Immer Kupfer.\n"
    refused(rules.remove(scope, 5, ask(rules.read(scope)[1])), Code.UNKNOWN_RULE)
    refused(rules.add(scope, "  ", ask(rules.read(scope)[1])), Code.RULE_EMPTY)


def test_a_change_by_hand_counts_as_a_change(ablage: Path, ask: Ask) -> None:
    scope = DrawingRules()
    seen = rules.read(scope)[1]
    files.write(ablage / "Rules" / "Zeichnungen.md", b"Von Hand.\n")
    refused(rules.add(scope, "Zu spät.", ask(seen)), Code.VERSION_CONFLICT)
    add_rule(scope, "Danach.", ask)
    assert rules.read(scope)[0] == ("Von Hand.", "Danach.")


def test_others_has_no_rules(ablage: Path, ask: Ask) -> None:
    scope = RubrikRules(Rubrik.OTHERS)
    refused(rules.add(scope, "Eine Regel.", ask(rules.read(scope)[1])), Code.NO_RULES)
    assert not (ablage / "Rules" / "Others.md").exists()
    # A project of that Rubrik has rules of its own all the same.
    revision = new_project(ask, "Frei", "Others")
    add_rule(ProjectRules(revision), "Nur für dieses Projekt.", ask)


def test_every_rule_file_has_a_version_of_its_own(ablage: Path, ask: Ask) -> None:
    revision = new_project(ask)
    seen = rules.read(RubrikRules(Rubrik.BLECH))[1]
    add_rule(ProjectRules(revision), "Im Projekt.", ask)
    add_rule(DrawingRules(), "Für Zeichnungen.", ask)
    accepted(rules.add(RubrikRules(Rubrik.BLECH), "Für Blech.", ask(seen)))


# --- history -------------------------------------------------------------------------------


def test_the_history_keeps_what_was_written_into_it(ablage: Path, ask: Ask) -> None:
    revision = new_project(ask)
    assert history.read(revision) == []
    history.add(revision, "Claude Code", "Wand auf 1,2 mm verstärkt.\nBohrung ergänzt.", WHEN)
    history.add(revision, "Codex", "Fase ergänzt.", WHEN + timedelta(minutes=1))
    first, second = history.read(revision)
    assert (first.time, first.kind, first.who) == (WHEN, Kind.TEXT, "Claude Code")
    assert first.text == "Wand auf 1,2 mm verstärkt.\nBohrung ergänzt."
    assert second.who == "Codex"
    files_there = sorted(
        p.name for p in (layout.revision_dir(ablage, revision) / "Historie").iterdir()
    )
    assert files_there == ["2026-12-02_03-14-07_Claude-Code.md", "2026-12-02_03-15-07_Codex.md"]


# --- report --------------------------------------------------------------------------------


def test_a_report_needs_one_result_for_every_rule(ablage: Path, ask: Ask) -> None:
    revision = new_project(ask)
    add_rule(RubrikRules(Rubrik.ABSCHIRMKAEFIG), "Immer Messing.", ask)
    add_rule(ProjectRules(revision), "Wand mindestens 1 mm.", ask)
    add_rule(DrawingRules(), "Maßstab 1:1.", ask)
    complete = full_report(revision)
    assert len(complete) == 3
    twice = [*complete, complete[0]]
    unknown = [*complete, RuleResult("Projekt", 2, Result.FULFILLED, "gibt es nicht")]
    no_reason = [RuleResult(r.rules, r.number, Result.NOT_CHECKABLE, " ") for r in complete]
    for incomplete in (complete[:2], [], twice, unknown, no_reason):
        with pytest.raises(Rejection) as rejected:
            release.report(revision, "Prüfer", incomplete, later())
        assert rejected.value.code is Code.REPORT_INCOMPLETE
        # The rejection names the current wording.
        assert "Wand mindestens 1 mm." in rejected.value.text
    assert release.state(revision).report is ReportState.NONE

    mixed = [
        RuleResult("Rubrik", 1, Result.FULFILLED, "Material am Teil: Messing"),
        RuleResult("Projekt", 1, Result.NOT_FULFILLED, "dünnste Stelle zu dünn", "0,8 mm"),
        RuleResult("Zeichnungen", 1, Result.NOT_CHECKABLE, "am Modell nicht messbar"),
    ]
    release.report(revision, "Prüfer", mixed, later())
    assert release.state(revision).report is ReportState.VALID
    kept = json.loads(history.read(revision)[-1].text)
    assert [r["ergebnis"] for r in kept["ergebnisse"]] == [
        "erfüllt",
        "nicht erfüllt",
        "nicht prüfbar",
    ]
    assert kept["ergebnisse"][1]["messwert"] == "0,8 mm"


def test_a_report_is_out_of_date_once_model_or_a_rule_changes(ablage: Path, ask: Ask) -> None:
    revision = new_project(ask)
    files.write(layout.model_file(ablage, revision), b"modell")
    release.report(revision, "Prüfer", full_report(revision), later())
    assert release.state(revision).report is ReportState.VALID
    # An input is no part of what the checker has checked.
    files.write(layout.revision_dir(ablage, revision) / "Inputs" / "neu.step", b"x")
    assert release.state(revision).report is ReportState.VALID

    files.write(layout.model_file(ablage, revision), b"modell 2")
    assert release.state(revision).report is ReportState.OUTDATED
    release.report(revision, "Prüfer", full_report(revision), later())
    assert release.state(revision).report is ReportState.VALID
    scopes: tuple[Scope, ...] = (
        RubrikRules(Rubrik.ABSCHIRMKAEFIG),
        ProjectRules(revision),
        DrawingRules(),
    )
    for scope in scopes:
        add_rule(scope, "Neu.", ask)
        assert release.state(revision).report is ReportState.OUTDATED
        release.report(revision, "Prüfer", full_report(revision), later())
        assert release.state(revision).report is ReportState.VALID


# --- CAD Lock ------------------------------------------------------------------------------


def checked_project(ablage: Path, ask: Ask) -> Revision:
    """A project with a model, an input, an output, rules and a valid report."""
    revision = new_project(ask)
    folder = layout.revision_dir(ablage, revision)
    files.write(layout.model_file(ablage, revision), b"modell")
    files.write(folder / "Inputs" / "platine.step", b"input")
    files.write(folder / "Outputs" / f"{revision.identifier}.step", b"ausgabe")
    add_rule(RubrikRules(Rubrik.ABSCHIRMKAEFIG), "Immer Messing.", ask)
    add_rule(ProjectRules(revision), "Wand mindestens 1 mm.", ask)
    release.report(revision, "Prüfer", full_report(revision), WHEN)
    return revision


@posix_only
def test_cad_lock_needs_the_running_app(ablage: Path, ask: Ask) -> None:
    revision = checked_project(ablage, ask)
    # No app runs.
    refused(lock(revision, "geraten", ask), Code.APP_REQUIRED)
    access.app_started("0" * 64)
    refused(lock(revision, "geraten", ask), Code.APP_REQUIRED)
    refused(lock(revision, "", ask), Code.APP_REQUIRED)
    assert not release.state(revision).locked


@posix_only
def test_cad_lock_needs_a_valid_report(ablage: Path, ask: Ask, running_app: str) -> None:
    revision = new_project(ask)
    files.write(layout.model_file(ablage, revision), b"modell")
    none = lock(revision, running_app, ask)
    refused(none, Code.REPORT_REQUIRED)
    assert "kein Prüfbericht" in none.text
    release.report(revision, "Prüfer", full_report(revision), later())
    files.write(layout.model_file(ablage, revision), b"modell 2")
    outdated = lock(revision, running_app, ask)
    refused(outdated, Code.REPORT_REQUIRED)
    assert "veraltet" in outdated.text
    assert not release.state(revision).locked


@posix_only
def test_cad_lock_protects_the_revision_and_keeps_the_proof(
    ablage: Path, ask: Ask, running_app: str
) -> None:
    revision = checked_project(ablage, ask)
    folder = layout.revision_dir(ablage, revision)
    seen = release.state(revision)
    seen_model = files.checksum(layout.model_file(ablage, revision))
    locked = accepted(release.lock(revision, running_app, ask(seen.version), later()))

    state = release.state(revision)
    assert (state.locked, state.version) == (True, locked)
    assert (state.report, state.outputs) == (ReportState.VALID, OutputsState.CURRENT)
    assert protection.is_protected(folder)
    assert projects.listing()[0][1][0].locked

    proof_entry = history.read(revision)[-1]
    assert (proof_entry.kind, proof_entry.who) == (Kind.LOCK, "DarkCAD")
    proof = json.loads(proof_entry.text)
    assert proof["modell"] == files.checksum(layout.model_file(ablage, revision))
    assert proof["inputs"] == files.checksums(folder / "Inputs")
    assert proof["outputs"] == files.checksums(folder / "Outputs")
    # The outputs are the new ones: STEP, six DXF and the exploded drawing. The model is as
    # it was checked.
    identifier = revision.identifier
    sides = ("Vorne", "Hinten", "Links", "Rechts", "Oben", "Unten")
    assert sorted(proof["outputs"]) == sorted(
        [
            f"{identifier}.step",
            f"{identifier}_Explosionszeichnung.pdf",
            *(f"{identifier}_{side}.dxf" for side in sides),
        ]
    )
    drawing = folder / "Outputs" / f"{identifier}_Explosionszeichnung.pdf"
    assert drawing.read_bytes()[:5] == b"%PDF-"
    assert proof["modell"] == seen_model
    assert proof["wortlaut"] == {
        "Rubrik": "Immer Messing.\n",
        "Projekt": "Wand mindestens 1 mm.\n",
        "Zeichnungen": "",
    }
    assert proof["pruefbericht"] == {"zeit": WHEN.isoformat(), "von": "Prüfer"}

    # Locked means locked: no change of its rules, no second lock. Looking still works.
    refused(
        rules.add(ProjectRules(revision), "Neu.", ask(rules.read(ProjectRules(revision))[1])),
        Code.LOCKED,
    )
    refused(lock(revision, running_app, ask), Code.LOCKED)
    history.add(revision, "Claude Code", "Nur angesehen.", later())
    # The rules for all projects stay changeable; the lock then shows what has changed since.
    add_rule(RubrikRules(Rubrik.ABSCHIRMKAEFIG), "Neu für alle.", ask)
    assert release.state(revision).outputs is OutputsState.OUTDATED


@posix_only
@pytest.mark.parametrize(
    ("model", "code"),
    [
        (b"kaputt", Code.OUTPUTS_FAILED),
        (b"falsche-dxf", Code.OUTPUTS_FAILED),
        (b"aendert-sich", Code.CHANGED_MEANWHILE),
        (None, Code.NO_MODEL),
    ],
)
def test_cad_lock_ends_without_a_change_if_the_outputs_are_not_right(
    ablage: Path, ask: Ask, running_app: str, model: bytes | None, code: Code
) -> None:
    revision = new_project(ask)
    old = layout.revision_dir(ablage, revision) / "Outputs" / "alt.dxf"
    files.write(old, b"ausgabe")
    if model is not None:
        files.write(layout.model_file(ablage, revision), model)
    release.report(revision, "Prüfer", full_report(revision), later())

    refused(lock(revision, running_app, ask), code)
    assert not release.state(revision).locked
    assert files.checksums(old.parent) == {"alt.dxf": files.checksum(old)}
    assert not operations.prepared(locks.revision(revision)).exists()
    assert history.read(revision)[-1].kind is Kind.REPORT


@posix_only
def test_a_command_with_an_old_version_does_not_lock(
    ablage: Path, ask: Ask, running_app: str
) -> None:
    revision = checked_project(ablage, ask)
    seen = release.state(revision).version
    files.write(layout.revision_dir(ablage, revision) / "Inputs" / "neu.step", b"x")
    refused(release.lock(revision, running_app, ask(seen), later()), Code.VERSION_CONFLICT)
    assert not release.state(revision).locked


@posix_only
def test_unlocking_needs_the_app_the_user_and_the_password(
    ablage: Path, ask: Ask, running_app: str
) -> None:
    revision = checked_project(ablage, ask)
    refused(unlock(revision, running_app, ADMIN, ask), Code.NOT_LOCKED)
    accepted(lock(revision, running_app, ask))

    refused(unlock(revision, "geraten", ADMIN, ask), Code.APP_REQUIRED)
    refused(
        unlock(revision, running_app, Login("admin", "geraten-123"), ask), Code.WRONG_CREDENTIALS
    )
    refused(unlock(revision, running_app, Login("root", "admin"), ask), Code.WRONG_CREDENTIALS)
    assert release.state(revision).locked

    accepted(unlock(revision, running_app, ADMIN, ask))
    state = release.state(revision)
    assert (state.locked, state.outputs) == (False, OutputsState.CURRENT)
    unlocked = history.read(revision)[-1]
    assert unlocked.kind is Kind.UNLOCK
    assert json.loads(unlocked.text)["benutzer"] == "admin"
    # The password stands nowhere: not in the history, not in the receipts.
    kept = "".join(
        p.read_text(encoding="utf-8")
        for p in ablage.parent.rglob("*")
        if p.is_file() and p.suffix in (".md", ".json")
    )
    assert "geraten-123" not in kept
    assert '"admin"' in kept
    assert "password" not in kept.lower()

    add_rule(ProjectRules(revision), "Wieder änderbar.", ask)
    assert release.state(revision).outputs is OutputsState.OUTDATED


@posix_only
def test_outputs_show_what_has_changed_since_cad_lock(
    ablage: Path, ask: Ask, running_app: str
) -> None:
    revision = checked_project(ablage, ask)
    folder = layout.revision_dir(ablage, revision)
    accepted(lock(revision, running_app, ask))
    accepted(unlock(revision, running_app, ADMIN, ask))
    assert release.state(revision).outputs is OutputsState.CURRENT

    files.write(folder / "Inputs" / "platine.step", b"input 2")
    assert release.state(revision).outputs is OutputsState.OUTDATED
    files.write(folder / "Outputs" / f"{revision.identifier}.step", b"von Hand")
    assert release.state(revision).outputs is OutputsState.CHANGED
    (folder / "Outputs" / f"{revision.identifier}.step").unlink()
    assert release.state(revision).outputs is OutputsState.CHANGED

    # The next CAD Lock makes the outputs the current ones again.
    release.report(revision, "Prüfer", full_report(revision), later())
    accepted(release.lock(revision, running_app, ask(release.state(revision).version), later()))
    assert release.state(revision).outputs is OutputsState.CURRENT


@posix_only
def test_a_new_revision_of_a_locked_one_starts_open_and_without_a_report(
    ablage: Path, ask: Ask, running_app: str
) -> None:
    revision = checked_project(ablage, ask)
    accepted(lock(revision, running_app, ask))
    before = files.checksums(layout.revision_dir(ablage, revision))
    accepted(projects.create_revision(revision, ask(), later()))
    new = release.state(projects.find(1))
    assert (new.locked, new.report, new.outputs) == (False, ReportState.NONE, OutputsState.NONE)
    assert release.state(revision).locked
    assert files.checksums(layout.revision_dir(ablage, revision)) == before


@pytest.mark.skipif(protection.SUPPORTED, reason="only where CAD Lock is not available yet")
def test_cad_lock_is_refused_in_plain_text_where_it_is_not_available(
    ablage: Path, ask: Ask, running_app: str
) -> None:
    revision = new_project(ask)
    with pytest.raises(Rejection) as rejected:
        lock(revision, running_app, ask)
    assert rejected.value.code is Code.NOT_SUPPORTED


# --- the user for unlocking, the app -------------------------------------------------------


def test_user_and_password_are_changed_by_who_knows_the_old_ones(ablage: Path) -> None:
    assert access.credentials().match(ADMIN)
    with pytest.raises(Rejection) as rejected:
        app.change_login(Login("admin", "falsch"), Login("chef", "neu"))
    assert rejected.value.code is Code.WRONG_CREDENTIALS
    with pytest.raises(Rejection):
        app.change_login(ADMIN, Login("chef", ""))
    app.change_login(ADMIN, Login(" chef ", "neues Passwort"))
    kept = access.credentials()
    assert kept.match(Login("chef", "neues Passwort"))
    assert not kept.match(ADMIN)
    stored = "".join(p.read_text() for p in (ablage.parent / "app-data").glob("*.json"))
    assert "neues Passwort" not in stored


def test_the_secret_counts_only_while_the_app_runs(ablage: Path, running_app: str) -> None:
    assert access.is_running_app(running_app)
    assert not access.is_running_app(running_app + "x")
    app.ended()
    assert not access.is_running_app(running_app)


@posix_only
def test_the_start_of_the_app_finishes_what_was_interrupted(
    ablage: Path, ask: Ask, running_app: str
) -> None:
    revision = checked_project(ablage, ask)
    outputs = files.checksums(layout.revision_dir(ablage, revision) / "Outputs")
    proof = json.dumps(
        {"anfrage": "test-abgebrochen", "modell": "", "regeln": "", "outputs": outputs}
    )
    interrupted = {"kind": Kind.LOCK.value, "time": later().isoformat(), "text": proof}
    operations.begin(locks.revision(revision), interrupted)
    # An operation whose revision is gone is left alone.
    operations.begin("revision-99-1", interrupted)
    assert not release.state(revision).locked

    app.started(None)
    assert release.state(revision).locked
    assert history.read(revision)[-1].text == proof
    assert operations.pending(locks.revision(revision)) is None
    # Starting again changes nothing.
    entries = history.read(revision)
    app.started(None)
    assert history.read(revision) == entries


HOLDER = """
import sys
from darkcad.domain.project import Project, Revision, Rubrik
from darkcad.state import locks
revision = Revision(Project(Rubrik.ABSCHIRMKAEFIG, 1, "Haube"), 1)
with locks.held((locks.revision(revision),), holder="ein anderer Prozess"):
    print("held", flush=True)
    sys.stdin.read()
"""


def test_somebody_who_waits_too_long_for_a_lock_is_told_who_writes(
    ablage: Path, ask: Ask, monkeypatch: pytest.MonkeyPatch
) -> None:
    revision = new_project(ask)
    monkeypatch.setattr(locks, "WAIT", 0.2)
    with subprocess.Popen(
        [sys.executable, "-c", HOLDER], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as other:
        assert other.stdout is not None
        assert other.stdin is not None
        assert other.stdout.readline().strip() == b"held"
        with pytest.raises(Rejection) as rejected:
            history.add(revision, "Claude Code", "wartet", WHEN)
        assert rejected.value.code is Code.BUSY
        assert "ein anderer Prozess" in rejected.value.text
        other.stdin.close()
        other.wait(timeout=15)
    history.add(revision, "Claude Code", "jetzt frei", WHEN)
    # A process does not wait for a lock it holds itself.
    with locks.held((locks.revision(revision),), holder="dieser Test"):
        history.add(revision, "Claude Code", "im eigenen Schutz", later())
