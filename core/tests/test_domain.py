"""The terms of the core without any file access: projects, rules, versions, commands, states."""

import pytest

from darkcad.domain import access, command, project, rules, stand, version
from darkcad.domain.access import Login
from darkcad.domain.project import Project, Revision, Rubrik
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.stand import OutputsState, ReportState, Snapshot


def rejected(code: Code) -> "pytest.RaisesExc[Rejection]":
    return pytest.RaisesExc(Rejection, check=lambda r: r.code is code and bool(r.text))


def test_a_revision_is_known_by_its_identifier() -> None:
    revision = Revision(Project(Rubrik.ABSCHIRMKAEFIG, 7, "Haube-links"), 2)
    assert revision.project.folder == "7_Haube-links"
    assert revision.folder == "Rev2.0"
    assert revision.identifier == "7_Haube-links_Rev2.0"


def test_folder_names_are_read_back() -> None:
    assert project.project_of_folder(Rubrik.BLECH, "12_a_b") == Project(Rubrik.BLECH, 12, "a_b")
    assert project.revision_of_folder("Rev10.0") == 10
    for no_project in ("Haube", "_Haube", "0_Haube", "07_Haube", "7_"):
        assert project.project_of_folder(Rubrik.BLECH, no_project) is None
    for no_revision in ("Rev1", "Rev0.0", "Rev1.1", "rev1.0", "Rev1.0.bak"):
        assert project.revision_of_folder(no_revision) is None


def test_a_rubrik_is_found_whatever_its_case_and_unicode_form() -> None:
    assert project.rubrik("abschirmka" + chr(0x308) + "fig") is Rubrik.ABSCHIRMKAEFIG
    assert project.rubrik("COVERPLATE") is Rubrik.COVERPLATE
    assert [r.has_rules for r in Rubrik] == [True, True, True, True, False]
    with rejected(Code.UNKNOWN_RUBRIK):
        project.rubrik("Gussteil")


def test_rules_are_the_lines_of_their_file() -> None:
    text = "Immer Messing.\r\n\n  Wand mindestens 1 mm.  \n"
    parsed = rules.parse(text)
    assert parsed == ("Immer Messing.", "Wand mindestens 1 mm.")
    assert rules.render(parsed) == "Immer Messing.\nWand mindestens 1 mm.\n"
    assert rules.parse(rules.render(parsed)) == parsed
    assert rules.parse("") == ()


def test_rules_are_added_changed_and_removed_by_number() -> None:
    two = rules.added(rules.added((), " a "), "b")
    assert two == ("a", "b")
    assert rules.changed(two, 2, "c") == ("a", "c")
    assert rules.removed(two, 1) == ("b",)
    for number in (0, 3):
        with rejected(Code.UNKNOWN_RULE):
            rules.changed(two, number, "c")
        with rejected(Code.UNKNOWN_RULE):
            rules.removed(two, number)
    with rejected(Code.RULE_EMPTY):
        rules.added(two, "  ")
    with rejected(Code.RULE_INVALID):
        rules.added(two, "eine\nzwei")


def test_a_version_follows_the_content() -> None:
    assert version.of(b"a") == version.of(b"a") != version.of(b"b")
    parts = {"x": "1", "y": "2"}
    assert version.of_parts(parts) == version.of_parts({"y": "2", "x": "1"})
    assert version.of_parts(parts) != version.of_parts({"x": "1", "y": "3"})
    assert version.of_parts(parts) != version.of_parts({"x": "1"})
    # Names and versions do not run into each other.
    assert version.of_parts({"a": "bc"}) != version.of_parts({"ab": "c"})


def test_a_request_id_is_checked() -> None:
    assert command.request_id("0b8f6c1e-41f2-4a8e") == "0b8f6c1e-41f2-4a8e"
    for wrong in ("", "kurz", "-12345678", "../../etc/passwd", "a" * 65, "abc def gh"):
        with rejected(Code.REQUEST_ID_INVALID):
            command.request_id(wrong)


def test_a_fingerprint_tells_commands_apart() -> None:
    same = command.fingerprint("regel", "Rules/Blech.md", "v1", {"text": "a", "n": "1"})
    assert same == command.fingerprint("regel", "Rules/Blech.md", "v1", {"n": "1", "text": "a"})
    others = [
        command.fingerprint("anders", "Rules/Blech.md", "v1", {"text": "a", "n": "1"}),
        command.fingerprint("regel", "Rules/Housing.md", "v1", {"text": "a", "n": "1"}),
        command.fingerprint("regel", "Rules/Blech.md", "v2", {"text": "a", "n": "1"}),
        command.fingerprint("regel", "Rules/Blech.md", "v1", {"text": "b", "n": "1"}),
    ]
    assert len({same, *others}) == 5


NOW = Snapshot(model="m1", rules="r1", inputs={"a.step": "i1"}, outputs={"x.dxf": "o1"})


def test_a_report_is_valid_for_exactly_its_model_and_rules() -> None:
    assert stand.report_state(None, NOW) is ReportState.NONE
    assert stand.report_state(NOW, NOW) is ReportState.VALID
    # Inputs and outputs are no part of what the checker checks.
    other_files = Snapshot("m1", "r1", {}, {})
    assert stand.report_state(other_files, NOW) is ReportState.VALID
    assert stand.report_state(Snapshot("m2", "r1", {}, {}), NOW) is ReportState.OUTDATED
    assert stand.report_state(Snapshot("m1", "r2", {}, {}), NOW) is ReportState.OUTDATED


def test_outputs_are_outdated_or_changed() -> None:
    assert stand.outputs_state(None, NOW) is OutputsState.NONE
    assert stand.outputs_state(NOW, NOW) is OutputsState.CURRENT
    for changed_basis in (
        Snapshot("m2", "r1", NOW.inputs, NOW.outputs),
        Snapshot("m1", "r2", NOW.inputs, NOW.outputs),
        Snapshot("m1", "r1", {"a.step": "i2"}, NOW.outputs),
        Snapshot("m1", "r1", {}, NOW.outputs),
    ):
        assert stand.outputs_state(NOW, changed_basis) is OutputsState.OUTDATED
    for changed_output in ({"x.dxf": "o2"}, {}, {"x.dxf": "o1", "y.dxf": "o3"}):
        now = Snapshot("m2", "r1", NOW.inputs, changed_output)
        assert stand.outputs_state(NOW, now) is OutputsState.CHANGED


def test_credentials_match_only_their_user_and_password() -> None:
    kept = access.credentials("admin", "geheim", b"salt-1")
    assert kept.match(Login("admin", "geheim"))
    assert not kept.match(Login("admin", "Geheim"))
    assert not kept.match(Login("Admin", "geheim"))
    assert kept.password_hash != access.credentials("admin", "geheim", b"salt-2").password_hash
    assert b"geheim" not in kept.password_hash
