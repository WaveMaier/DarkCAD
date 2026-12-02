"""Projects and revisions: list them, find them, create them."""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from darkcad.domain import history, names
from darkcad.domain import project as naming
from darkcad.domain.command import Receipt, Request
from darkcad.domain.history import Kind
from darkcad.domain.project import Project, Revision
from darkcad.domain.rejection import Code, Rejection
from darkcad.services import commands
from darkcad.services.commands import Change
from darkcad.state import locks
from darkcad.store import files, layout, projects, protection

# Who writes the entries DarkCAD makes itself.
WRITER = "DarkCAD"


@dataclass(frozen=True)
class Listed:
    """A revision as the overview shows it."""

    revision: Revision
    locked: bool
    changed: datetime


def listing() -> list[tuple[Project, list[Listed]]]:
    """Every project with its revisions, by number."""
    root = commands.root()
    return [
        (project, [_listed(root, revision) for revision in projects.revisions(root, project)])
        for project in projects.projects(root)
    ]


def _listed(root: Path, revision: Revision) -> Listed:
    locked = protection.is_protected(layout.revision_dir(root, revision))
    changed = datetime.fromtimestamp(projects.changed(root, revision)).astimezone()
    return Listed(revision, locked, changed)


def find(number: int, revision: int | None = None) -> Revision:
    """A revision by the number of its project; without a revision number: the latest one."""
    root = commands.root()
    project = next((p for p in projects.projects(root) if p.number == number), None)
    if project is None:
        raise Rejection(Code.UNKNOWN_PROJECT, f"Ein Projekt mit der Nummer {number} gibt es nicht.")
    known = projects.revisions(root, project)
    wanted = known[-1].number if revision is None and known else revision
    found = next((r for r in known if r.number == wanted), None)
    if found is None:
        there = ", ".join(r.folder for r in known) or "keine"
        raise Rejection(
            Code.UNKNOWN_REVISION,
            f"Das Projekt {project.folder} hat keine Revision {wanted}. Es gibt: {there}.",
        )
    return found


def create(rubrik: str, name: str, request: Request) -> Receipt:
    """Creates a project with the next free number and its first revision."""
    root = commands.root()

    def plan() -> str:
        new_rubrik, new_name = naming.rubrik(rubrik), names.project_name(name)
        known = projects.projects(root)
        twin = next(
            (p for p in known if p.rubrik is new_rubrik and names.same_name(p.name, new_name)),
            None,
        )
        if twin is not None:
            where = _place(twin)
            raise Rejection(Code.NAME_TAKEN, f"Dieses Projekt gibt es schon: {where}/")
        number = max((p.number for p in known), default=0) + 1
        return _place(Project(new_rubrik, number, new_name))

    def apply(planned: str) -> None:
        projects.create(root, _first(planned).project)

    return commands.run(
        request,
        Change(
            action="Projekt anlegen",
            target=layout.PROJECTS,
            locks=(locks.CREATION,),
            details={"rubrik": rubrik, "name": name},
            current=lambda: "",
            plan=plan,
            apply=apply,
            is_done=lambda planned: (root / planned).is_dir(),
            describe=lambda planned: f"Angelegt: {planned}/{_first(planned).folder}/",
        ),
    )


def create_revision(source: Revision, request: Request, now: datetime) -> Receipt:
    """Creates the next revision of a project from one of its revisions."""
    root = commands.root()

    def plan() -> str:
        latest = projects.revisions(root, source.project)[-1]
        return _place(source.project) + "/" + Revision(source.project, latest.number + 1).folder

    def apply(planned: str) -> None:
        target = Revision(source.project, _revision_number(planned))
        folder = layout.revision_dir(root, source)
        taken = {
            f"{part}/{name}": checksum
            for part in (layout.INPUTS, layout.RULES)
            for name, checksum in files.checksums(folder / part).items()
        }
        model = layout.model_file(root, source)
        if model.is_file():
            new_name = layout.model_file(root, target).name
            taken[f"{layout.MODEL}/{new_name}"] = files.checksum(model)
        origin = json.dumps(
            {"aus": source.identifier, "dateien": taken}, ensure_ascii=False, indent=2
        )
        entry = history.entry(now, Kind.ORIGIN, WRITER, origin)
        projects.create_revision(root, source, target, entry)

    return commands.run(
        request,
        Change(
            action="Neue Revision",
            target=_place(source.project),
            # The source is held as well: nobody changes it while it is copied.
            locks=(locks.CREATION, locks.revision(source)),
            details={"aus": source.folder},
            current=lambda: "",
            plan=plan,
            apply=apply,
            is_done=lambda planned: (root / planned).is_dir(),
            describe=lambda planned: f"Angelegt: {planned}/",
        ),
    )


def _place(project: Project) -> str:
    """Where a project lies, from the storage folder, as the receipts and texts name it."""
    return f"{layout.PROJECTS}/{project.rubrik.value}/{project.folder}"


def _first(place: str) -> Revision:
    """The first revision of the project at a place."""
    _, rubrik, folder = place.split("/")
    found = naming.project_of_folder(naming.rubrik(rubrik), folder)
    assert found is not None, place
    return Revision(found, naming.FIRST_REVISION)


def _revision_number(place: str) -> int:
    number = naming.revision_of_folder(place.rsplit("/", 1)[1])
    assert number is not None, place
    return number
