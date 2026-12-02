"""The state a report and the outputs belong to, and whether they still belong to it.

A report of the checker and the outputs of CAD Lock are made for exactly one state of a revision.
That state is kept as checksums. Once model, rules or inputs change, they are out of date.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class Snapshot:
    """The checksums of one state of a revision."""

    # The model file; empty as long as the revision has no model.
    model: str
    # The wording of all rules that apply: of the Rubrik, of the project and for drawings.
    rules: str
    # Every file in Inputs/ and in Outputs/, by name.
    inputs: Mapping[str, str]
    outputs: Mapping[str, str]


class ReportState(Enum):
    NONE = "none"
    VALID = "valid"
    OUTDATED = "outdated"


class OutputsState(Enum):
    """`OUTDATED`: model, a rule or an input has changed. `CHANGED`: an output file itself."""

    NONE = "none"
    CURRENT = "current"
    OUTDATED = "outdated"
    CHANGED = "changed"


def report_state(reported: Snapshot | None, now: Snapshot) -> ReportState:
    """A report is valid for exactly the model and the rules it has checked."""
    if reported is None:
        return ReportState.NONE
    same = (reported.model, reported.rules) == (now.model, now.rules)
    return ReportState.VALID if same else ReportState.OUTDATED


def outputs_state(locked: Snapshot | None, now: Snapshot) -> OutputsState:
    """Whether the outputs still are the ones of the last CAD Lock and still fit the revision."""
    if locked is None:
        return OutputsState.NONE
    if dict(locked.outputs) != dict(now.outputs):
        return OutputsState.CHANGED
    same = (locked.model, locked.rules, dict(locked.inputs)) == (
        now.model,
        now.rules,
        dict(now.inputs),
    )
    return OutputsState.CURRENT if same else OutputsState.OUTDATED
