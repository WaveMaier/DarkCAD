"""The door: what passes, what is refused, and that every refusal says what to do next."""

from dataclasses import replace

import pytest

from darkcad import gate
from darkcad.domain.door import Role, ToolClass
from darkcad.domain.project import Project, Revision, Rubrik
from darkcad.domain.rejection import Code, Rejection
from darkcad.gate import Call, Document, Situation

REVISION = Revision(Project(Rubrik.BLECH, 7, "Winkel"), 2)
MODEL = Document("_7_Winkel_Rev2_0", unsaved=False)
INPUT = "/ablage/Projects/Blech/7_Winkel/Rev2.0/Inputs/platine.step"
OPEN = Situation(
    role=Role.CONSTRUCTOR,
    stopped=None,
    revision=REVISION,
    taken_over_by=None,
    locked=False,
    model=MODEL,
    others=(),
    inputs=(INPUT,),
)


def call(tool_class: ToolClass | None, **more: str | None) -> Call:
    described = {"document": None, "file": None, "blocked_because": ""} | more
    return Call("werkzeug", tool_class, **described)  # type: ignore[arg-type]


def refused(a_call: Call, now: Situation, code: Code, *says: str) -> None:
    with pytest.raises(Rejection) as rejected:
        gate.admit(a_call, now)
    assert rejected.value.code is code
    for text in says:
        assert text in rejected.value.text


def test_with_an_open_project_every_allowed_kind_of_tool_passes() -> None:
    for tool_class in (ToolClass.VIEW, ToolClass.CHANGE, ToolClass.PYTHON):
        gate.admit(call(tool_class), OPEN)
        gate.admit(call(tool_class, document=MODEL.name), OPEN)
    gate.admit(call(ToolClass.READ_FILE, file=INPUT), OPEN)


def test_without_a_project_nothing_passes_and_the_refusal_says_how_to_open_one() -> None:
    closed = replace(OPEN, revision=None, model=None)
    for tool_class in ToolClass:
        refused(call(tool_class), closed, Code.NO_PROJECT, "darkcad_projekt_oeffnen")
    refused(call(None), closed, Code.NO_PROJECT, "darkcad_projekte")


def test_a_stopped_session_works_no_further() -> None:
    stopped = replace(OPEN, stopped="Python hat Inputs/platine.step geändert.")
    refused(call(ToolClass.VIEW), stopped, Code.SESSION_STOPPED, "Inputs/platine.step", "Historie")


def test_the_checker_gets_no_tool_of_the_running_cad_program() -> None:
    checker = replace(OPEN, role=Role.CHECKER)
    for tool_class in (ToolClass.VIEW, ToolClass.CHANGE, ToolClass.PYTHON, ToolClass.READ_FILE):
        refused(call(tool_class, file=INPUT), checker, Code.WRONG_ROLE, "darkcad_pruefbericht")


def test_a_session_that_lost_its_revision_has_to_open_again() -> None:
    lost = replace(OPEN, taken_over_by="Codex hat sie um 14:02 übernommen.")
    refused(
        call(ToolClass.VIEW),
        lost,
        Code.TAKEN_OVER,
        "7_Winkel_Rev2.0",
        "Codex hat sie um 14:02 übernommen.",
        "darkcad_projekt_oeffnen",
    )


def test_an_unknown_tool_and_a_blocked_tool_are_refused() -> None:
    refused(call(None), OPEN, Code.TOOL_UNKNOWN, "werkzeug", "eingestuft")
    blocked = call(ToolClass.BLOCKED, blocked_because="Ausgaben entstehen nur bei CAD Lock.")
    refused(blocked, OPEN, Code.TOOL_BLOCKED, "Ausgaben entstehen nur bei CAD Lock.")


def test_under_cad_lock_only_looking_passes() -> None:
    locked = replace(OPEN, locked=True)
    gate.admit(call(ToolClass.VIEW), locked)
    for tool_class in (ToolClass.CHANGE, ToolClass.PYTHON):
        refused(call(tool_class), locked, Code.LOCKED, "Ansehen geht", "Benutzer")
    refused(call(ToolClass.READ_FILE, file=INPUT), locked, Code.LOCKED)


def test_only_the_model_of_the_project_is_worked_on() -> None:
    refused(call(ToolClass.VIEW), replace(OPEN, model=None), Code.MODEL_NOT_OPEN, "öffnet es")
    foreign = call(ToolClass.CHANGE, document="Unbenannt")
    refused(foreign, OPEN, Code.WRONG_DOCUMENT, MODEL.name, "weglassen")


def test_other_open_documents_stop_every_change_and_are_named() -> None:
    crowded = replace(OPEN, others=("Unbenannt", "Kunde_X"))
    gate.admit(call(ToolClass.VIEW), crowded)
    for tool_class in (ToolClass.CHANGE, ToolClass.PYTHON):
        refused(call(tool_class), crowded, Code.OTHER_DOCUMENTS_OPEN, "Unbenannt, Kunde_X")
    refused(call(ToolClass.READ_FILE, file=INPUT), crowded, Code.OTHER_DOCUMENTS_OPEN)


def test_a_file_comes_only_from_the_inputs_of_the_project() -> None:
    outside = call(ToolClass.READ_FILE, file="/Users/x/Desktop/geheim.step")
    refused(outside, OPEN, Code.FILE_OUTSIDE_INPUTS, "Inputs/", INPUT)
    refused(call(ToolClass.READ_FILE), OPEN, Code.FILE_OUTSIDE_INPUTS)
    empty = replace(OPEN, inputs=())
    refused(call(ToolClass.READ_FILE, file=INPUT), empty, Code.FILE_OUTSIDE_INPUTS, "keine")


def test_a_refusal_comes_in_a_fixed_order() -> None:
    # The session first, then the tool, then what it would work on.
    everything_wrong = replace(OPEN, stopped="x", revision=None, locked=True, model=None)
    refused(call(None), everything_wrong, Code.SESSION_STOPPED)
    refused(call(None), replace(everything_wrong, stopped=None), Code.NO_PROJECT)
    locked_and_closed = replace(OPEN, locked=True, model=None)
    refused(call(ToolClass.BLOCKED), locked_and_closed, Code.TOOL_BLOCKED)
    refused(call(ToolClass.CHANGE), locked_and_closed, Code.LOCKED)
    refused(call(ToolClass.VIEW), locked_and_closed, Code.MODEL_NOT_OPEN)
