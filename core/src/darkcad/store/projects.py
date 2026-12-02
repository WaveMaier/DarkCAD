"""Projects and revisions in the storage folder: find them, create them, sum them up."""

from pathlib import Path

from darkcad.domain import project as naming
from darkcad.domain import rules, version
from darkcad.domain.history import Entry, file_name
from darkcad.domain.project import FIRST_REVISION, Project, Revision, Rubrik
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules
from darkcad.domain.stand import Snapshot
from darkcad.store import files, history, layout


def projects(root: Path) -> list[Project]:
    """Every project of the storage, by its number."""
    found = []
    for rubrik in Rubrik:
        folder = layout.rubrik_dir(root, rubrik)
        for entry in folder.iterdir() if folder.is_dir() else []:
            project = naming.project_of_folder(rubrik, entry.name)
            if project is not None and entry.is_dir():
                found.append(project)
    return sorted(found, key=lambda p: p.number)


def revisions(root: Path, project: Project) -> list[Revision]:
    """The revisions of a project, the first one first."""
    folder = layout.project_dir(root, project)
    numbers = (naming.revision_of_folder(e.name) for e in folder.iterdir() if e.is_dir())
    return [Revision(project, number) for number in sorted(n for n in numbers if n is not None)]


def create(root: Path, project: Project) -> Revision:
    """Creates a project with its first revision. It is there completely or not at all."""
    first = Revision(project, FIRST_REVISION)
    place = layout.project_dir(root, project)
    files.remove_unfinished(place.parent)
    built = files.unfinished(place)
    files.make_folders(built / first.folder, layout.REVISION_FOLDERS)
    files.move_into_place(built, place)
    return first


def create_revision(root: Path, source: Revision, target: Revision, origin: Entry) -> None:
    """Creates a revision from another one of the same project, completely or not at all.

    It takes over the inputs, the model under its own identifier and the project rules. Its
    outputs are empty, and its history begins with `origin`. The source stays untouched.
    """
    place = layout.revision_dir(root, target)
    files.remove_unfinished(place.parent)
    built = files.unfinished(place)
    files.make_folders(built, layout.REVISION_FOLDERS)
    old = layout.revision_dir(root, source)
    for folder in (layout.INPUTS, layout.RULES):
        for name in files.checksums(old / folder):
            files.copy(old / folder / name, built / folder / name)
    model = layout.model_file(root, source)
    if model.is_file():
        files.copy(model, built / layout.MODEL / layout.model_file(root, target).name)
    history.append(built / layout.HISTORY, file_name(origin.time, origin.who), origin)
    files.move_into_place(built, place)


def snapshot(root: Path, revision: Revision) -> Snapshot:
    """The checksums of the state a revision is in right now."""
    folder = layout.revision_dir(root, revision)
    model = layout.model_file(root, revision)
    return Snapshot(
        model=files.checksum(model) if model.is_file() else "",
        rules=version.of_parts(wording(root, revision)),
        inputs=files.checksums(folder / layout.INPUTS),
        outputs=files.checksums(folder / layout.OUTPUTS),
    )


def replace_outputs(
    root: Path, revision: Revision, prepared: Path, expected: dict[str, str]
) -> bool:
    """Puts prepared outputs in the place of the outputs of a revision.

    The old outputs are removed only when the new ones lie in their place. Every step can be
    repeated after an interruption. Returns whether the expected outputs lie in place.
    """
    folder = layout.revision_dir(root, revision)
    place = folder / layout.OUTPUTS
    built = folder / f"{files.UNFINISHED}{layout.OUTPUTS}"
    old = folder / f"{files.UNFINISHED}{layout.OUTPUTS}-alt"
    if files.checksums(place) != expected:
        if files.checksums(prepared) != expected:
            if not place.is_dir() and old.is_dir():
                files.move_into_place(old, place)
            return False
        files.remove_folder(built)
        files.make_folders(folder, (built.name,))
        for name in expected:
            files.copy(prepared / name, built / name)
        if place.is_dir():
            # Left by an earlier interruption. As long as the place exists, it holds the
            # outputs that count.
            files.remove_folder(old)
            files.move_into_place(place, old)
        files.move_into_place(built, place)
    files.remove_folder(old)
    files.remove_folder(built)
    return True


def file_in(root: Path, revision: Revision, area: str, name: str) -> Path | None:
    """A file of a revision by its area and its name, never by a path.

    `None` for a name that is no plain file name, for a link, and for anything that does not
    lie directly in that folder of the revision.
    """
    folder = layout.revision_dir(root, revision) / area
    if not name or name != Path(name).name or name in (".", ".."):
        return None
    file = folder / name
    inside = file.resolve().parent == folder.resolve()
    return file if inside and file.is_file() and not file.is_symlink() else None


def wording(root: Path, revision: Revision) -> dict[str, str]:
    """The wording of all rules that apply to a revision, by the name of their rule file."""
    scopes: dict[str, rules.Scope] = {
        "Rubrik": RubrikRules(revision.project.rubrik),
        "Projekt": ProjectRules(revision),
        "Zeichnungen": DrawingRules(),
    }
    return {name: rules.render(read_rules(root, scope)) for name, scope in scopes.items()}


def read_rules(root: Path, scope: rules.Scope) -> rules.Rules:
    """The rules of a rule file. A file that does not exist has no rules."""
    content = files.read(layout.rule_file(root, scope))
    return rules.parse(content.decode("utf-8-sig")) if content is not None else ()


def write_rules(root: Path, scope: rules.Scope, new: rules.Rules) -> None:
    files.write(layout.rule_file(root, scope), rules.render(new).encode())


def changed(root: Path, revision: Revision) -> float:
    """When a revision was changed last: the latest change time of anything in it."""
    folder = layout.revision_dir(root, revision)
    return max(path.stat().st_mtime for path in (folder, *folder.rglob("*")))
