"""The door between an AI and a CAD program: the roles and the classes of tools (plan 5.1, 5.2)."""

from enum import Enum


class Role(Enum):
    """What an agent is there for. DarkCAD or the user gives the role, never the AI."""

    CONSTRUCTOR = "Konstrukteur"
    CHECKER = "Prüfer"


class ToolClass(Enum):
    """What a tool of the CAD program does, as far as the door cares."""

    # Looks only: allowed as soon as a project is open, also under CAD Lock.
    VIEW = "ansehen"
    # Changes the model: allowed while the project is open and not locked.
    CHANGE = "ändern"
    # Reads a file into the model: only from Inputs/ of the project.
    READ_FILE = "Datei lesen"
    # Runs code of the AI: checked afterwards, kept word for word in the history.
    PYTHON = "Python"
    # Never offered to an AI.
    BLOCKED = "gesperrt"
