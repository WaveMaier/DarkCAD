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

    def save(self, document: str) -> None:
        """Saves a document where it lies."""

    def close(self, document: str) -> None:
        """Closes a document without saving it."""

    def call(self, tool: str, arguments: Mapping[str, object], document: str) -> dict[str, object]:
        """Runs a tool on that document and returns its answer as the AI gets it."""

    def end(self) -> None:
        """Lets go of the CAD program. It keeps running."""
