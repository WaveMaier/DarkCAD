"""What every connector to a CAD program fulfils (plan, section 4.2).

The door works with this interface only. A further program (KiCad, Qucs, Altium) is a further
folder beside `freecad` that fulfils it.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from darkcad.domain.door import ToolClass
from darkcad.gate import Call


@dataclass(frozen=True)
class Tool:
    """A tool of the CAD program as an AI is offered it."""

    name: str
    description: str
    # The JSON schema of its arguments.
    schema: Mapping[str, object]
    tool_class: ToolClass


@dataclass(frozen=True)
class OpenDocument:
    """A document that is open in the CAD program."""

    name: str
    # Where it is saved. `None` for a document that was never saved.
    path: str | None
    unsaved: bool


@dataclass(frozen=True)
class Step:
    """One step of the check of the connection, with what it found."""

    name: str
    passed: bool
    text: str


def document_of(documents: list[OpenDocument], model: Path) -> OpenDocument | None:
    """The open document that is the model file of a revision, by where it is saved."""
    place = str(model.resolve())
    return next((document for document in documents if document.path == place), None)


class ConnectorError(Exception):
    """The CAD program cannot be reached. The text says so to the AI, and what to do."""


class Connector(Protocol):
    def tools(self) -> list[Tool]:
        """Every classified tool of the CAD program. Needs no running CAD program."""

    def describe(self, tool: str, arguments: Mapping[str, object]) -> Call:
        """A call as the door needs to see it."""

    def documents(self) -> list[OpenDocument]:
        """What is open in the CAD program right now."""

    def open_model(self, model: Path, identifier: str) -> None:
        """Opens the model of a revision; creates it first if the revision has none yet."""

    def save(self, document: str, model: Path) -> None:
        """Saves a document to its model file and makes sure the file was really written."""

    def close(self, document: str) -> None:
        """Closes a document without saving it."""

    def call(self, tool: str, arguments: Mapping[str, object], document: str) -> dict[str, object]:
        """Runs a tool on that document and returns its answer as the AI gets it."""

    def set_material(self, document: str, part: str, material: str) -> None:
        """Notes the material at a part of the open model. It appears in the parts list."""

    def running(self) -> bool:
        """Whether the CAD program runs right now. Asking does not start it."""

    def measure(self, model: Path, what: str, details: Mapping[str, str]) -> dict[str, object]:
        """Measures the saved model without changing it: parts, walls, holes, distance,
        collisions."""

    def preview(self, model: Path, target: Path) -> None:
        """Writes the saved model as a file the interface can show in 3D."""

    def make_outputs(self, model: Path, identifier: str, folder: Path, date: str) -> list[str]:
        """Writes the outputs of CAD Lock for a saved model into a folder and proves them.

        Returns the names of the files it has made. Raises `ConnectorError` with a plain text
        if the model or an output is not right.
        """

    def check(self, model: Path | None) -> list[Step]:
        """Connects, starting the CAD program if it is closed, and checks step by step.

        With a model: also that it is open, and nothing else. The check ends at the first step
        that fails; its text says what to do.
        """

    def end(self) -> None:
        """Lets go of the CAD program. It keeps running."""
