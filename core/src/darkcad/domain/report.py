"""The report of the checker: one result for every rule that applies to a revision."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from darkcad.domain import rules


class Result(Enum):
    """What the checker found for one rule. The value is what stands in the history."""

    FULFILLED = "erfüllt"
    NOT_FULFILLED = "nicht erfüllt"
    NOT_CHECKABLE = "nicht prüfbar"


@dataclass(frozen=True)
class RuleResult:
    # Which rule: the name of its rule file ("Rubrik", "Projekt", "Zeichnungen") and its number.
    rules: str
    number: int
    result: Result
    reason: str
    # The measured value the result rests on, where there is one.
    measured: str = ""


def missing(wording: Mapping[str, str], results: list[RuleResult]) -> list[tuple[str, int]]:
    """The rules a report says nothing about, or says something about more than once."""
    reported = [(r.rules, r.number) for r in results]
    expected = [
        (name, number)
        for name, text in wording.items()
        for number in range(1, len(rules.parse(text)) + 1)
    ]
    wrong = [rule for rule in expected if reported.count(rule) != 1]
    return wrong + [rule for rule in dict.fromkeys(reported) if rule not in expected]
