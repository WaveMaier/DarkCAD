"""Rules: one rule per line of a rule file. The order of the lines is the number of the rule."""

from dataclasses import dataclass

from darkcad.domain.project import Revision, Rubrik
from darkcad.domain.rejection import Code, Rejection

Rules = tuple[str, ...]


@dataclass(frozen=True)
class RubrikRules:
    """The rules for every project of one Rubrik."""

    rubrik: Rubrik


@dataclass(frozen=True)
class DrawingRules:
    """The rules for the drawings of every project (Zeichnungen)."""


@dataclass(frozen=True)
class ProjectRules:
    """The rules of one revision of one project."""

    revision: Revision


Scope = RubrikRules | DrawingRules | ProjectRules


def parse(text: str) -> Rules:
    """The rules of a rule file. Empty lines are no rules, so a file edited by hand reads well."""
    return tuple(line.strip() for line in text.splitlines() if line.strip())


def render(rules: Rules) -> str:
    """The rule file that holds exactly these rules."""
    return "".join(f"{rule}\n" for rule in rules)


def added(rules: Rules, text: str) -> Rules:
    return (*rules, _one_line(text))


def changed(rules: Rules, number: int, text: str) -> Rules:
    index = _index(rules, number)
    return (*rules[:index], _one_line(text), *rules[index + 1 :])


def removed(rules: Rules, number: int) -> Rules:
    index = _index(rules, number)
    return (*rules[:index], *rules[index + 1 :])


def _one_line(text: str) -> str:
    rule = text.strip()
    if not rule:
        raise Rejection(Code.RULE_EMPTY, "Die Regel ist leer.")
    if len(rule.splitlines()) > 1:
        raise Rejection(Code.RULE_INVALID, "Eine Regel steht in einer Zeile, ohne Umbruch.")
    return rule


def _index(rules: Rules, number: int) -> int:
    if not 1 <= number <= len(rules):
        raise Rejection(Code.UNKNOWN_RULE, f"Regel {number} gibt es nicht.")
    return number - 1
