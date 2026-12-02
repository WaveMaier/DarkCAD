"""Rules: read them, and add, change or remove one."""

from collections.abc import Callable
from functools import partial

from darkcad.domain import rules, version
from darkcad.domain.command import Receipt, Request
from darkcad.domain.project import Revision
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules, Rules, Scope
from darkcad.services import commands, release
from darkcad.services.commands import Change
from darkcad.state import locks
from darkcad.store import layout, projects


def read(scope: Scope) -> tuple[Rules, str]:
    """The rules of a rule file and their version."""
    current = projects.read_rules(commands.root(), scope)
    return current, _version(current)


def scopes_of(revision: Revision) -> dict[str, Scope]:
    """Every rule file that applies to a revision, by the name a report uses for it."""
    return {
        "Rubrik": RubrikRules(revision.project.rubrik),
        "Projekt": ProjectRules(revision),
        "Zeichnungen": DrawingRules(),
    }


def add(scope: Scope, text: str, request: Request) -> Receipt:
    edit = partial(rules.added, text=text)
    return _edit(scope, "Regel hinzufügen", {"text": text}, edit, request)


def change(scope: Scope, number: int, text: str, request: Request) -> Receipt:
    edit = partial(rules.changed, number=number, text=text)
    details = {"nummer": str(number), "text": text}
    return _edit(scope, "Regel ändern", details, edit, request)


def remove(scope: Scope, number: int, request: Request) -> Receipt:
    edit = partial(rules.removed, number=number)
    return _edit(scope, "Regel löschen", {"nummer": str(number)}, edit, request)


def _version(current: Rules) -> str:
    return version.of(rules.render(current).encode())


def _edit(
    scope: Scope,
    action: str,
    details: dict[str, str],
    edit: Callable[[Rules], Rules],
    request: Request,
) -> Receipt:
    root = commands.root()
    # What `plan` has worked out and `apply` writes.
    new: list[Rules] = []

    def plan() -> str:
        if isinstance(scope, RubrikRules) and not scope.rubrik.has_rules:
            raise Rejection(
                Code.NO_RULES, f"{scope.rubrik.value} hat keine Regeln: offenes Design."
            )
        if isinstance(scope, ProjectRules):
            release.refuse_if_locked(root, scope.revision)
        new.append(edit(projects.read_rules(root, scope)))
        return _version(new[-1])

    def prepare() -> None:
        if isinstance(scope, ProjectRules):
            release.recover(scope.revision)

    return commands.run(
        request,
        Change(
            action=action,
            target=layout.rule_file(root, scope).relative_to(root).as_posix(),
            locks=(locks.rules(scope),),
            details=details,
            prepare=prepare,
            current=lambda: _version(projects.read_rules(root, scope)),
            plan=plan,
            apply=lambda _planned: projects.write_rules(root, scope, new[-1]),
            is_done=lambda planned: _version(projects.read_rules(root, scope)) == planned,
            describe=lambda _planned: f"{action}: erledigt.",
        ),
    )
