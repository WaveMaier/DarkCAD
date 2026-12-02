"""Projects and revisions: what they are and how their folders are called."""

import re
from dataclasses import dataclass
from enum import Enum

from darkcad.domain import names
from darkcad.domain.rejection import Code, Rejection

_PROJECT_FOLDER = re.compile(r"^([1-9][0-9]*)_(.+)$")
_REVISION_FOLDER = re.compile(r"^Rev([1-9][0-9]*)\.0$")
FIRST_REVISION = 1


class Rubrik(Enum):
    """The kind of part a project builds. Its value is the name of its folder and rule file."""

    COVERPLATE = "Coverplate"
    BLECH = "Blech"
    ABSCHIRMKAEFIG = "Abschirmkäfig"
    HOUSING = "Housing"
    OTHERS = "Others"

    @property
    def has_rules(self) -> bool:
        """Others is the open design: it has no rules of its own."""
        return self is not Rubrik.OTHERS


def rubrik(name: str) -> Rubrik:
    """The Rubrik of that name, whatever its case and Unicode form."""
    for known in Rubrik:
        if names.same_name(known.value, name):
            return known
    known_names = ", ".join(r.value for r in Rubrik)
    raise Rejection(
        Code.UNKNOWN_RUBRIK, f"Die Rubrik „{name}“ gibt es nicht. Es gibt: {known_names}."
    )


@dataclass(frozen=True)
class Project:
    """A project: a folder with a fixed number that holds all its revisions."""

    rubrik: Rubrik
    number: int
    name: str

    @property
    def folder(self) -> str:
        return f"{self.number}_{self.name}"


@dataclass(frozen=True)
class Revision:
    """One revision of a project. All work happens in a revision."""

    project: Project
    number: int

    @property
    def folder(self) -> str:
        return f"Rev{self.number}.0"

    @property
    def identifier(self) -> str:
        """The Kennung: model and outputs carry it in their file names."""
        return f"{self.project.folder}_{self.folder}"


def project_of_folder(rubrik: Rubrik, folder: str) -> Project | None:
    """The project a folder name stands for, or `None` if it is no project folder."""
    match = _PROJECT_FOLDER.match(folder)
    return Project(rubrik, int(match[1]), match[2]) if match else None


def revision_of_folder(folder: str) -> int | None:
    """The number of the revision a folder name stands for, or `None`."""
    match = _REVISION_FOLDER.match(folder)
    return int(match[1]) if match else None
