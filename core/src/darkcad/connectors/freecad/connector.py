"""The connector to FreeCAD: its tools, its documents, and calls passed on to the bridge."""

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from darkcad.connectors.base import ConnectorError, OpenDocument, Step, Tool
from darkcad.connectors.freecad import allowlist, program
from darkcad.connectors.freecad.bridge import Bridge
from darkcad.domain.door import ToolClass
from darkcad.gate import Call

_LISTING = Path(__file__).with_name("tools.json")
# The arguments of the bridge tools that name the document and a file to read.
_DOCUMENT = "doc_name"
_FILE = "file_path"
# The bridge needs at least this FreeCAD.
_OLDEST_FREECAD = (1, 0, 2)


class FreecadConnector:
    """FreeCAD through the server of the Robust MCP Bridge."""

    def __init__(self) -> None:
        self._bridge = Bridge()
        listing = json.loads(_LISTING.read_text(encoding="utf-8"))
        self._listed: dict[str, dict[str, Any]] = {tool["name"]: tool for tool in listing["tools"]}
        self._server = str(listing["server"])

    def tools(self) -> list[Tool]:
        """Every classified tool of the bridge server, from the list DarkCAD carries."""
        found = []
        for name, listed in self._listed.items():
            tool_class = allowlist.classify(name)
            if tool_class is not None:
                found.append(Tool(name, listed["description"], listed["inputSchema"], tool_class))
        return found

    def describe(self, tool: str, arguments: Mapping[str, object]) -> Call:
        tool_class = allowlist.classify(tool) if tool in self._listed else None
        reason = allowlist.why_blocked(tool) if tool_class is ToolClass.BLOCKED else ""
        document = arguments.get(_DOCUMENT)
        file = arguments.get(_FILE)
        return Call(
            tool=tool,
            tool_class=tool_class,
            blocked_because=reason,
            document=document if isinstance(document, str) else None,
            # The real place of the file: a link out of Inputs/ does not count as inside.
            file=os.path.realpath(file) if isinstance(file, str) else None,
        )

    def _ask(self, tool: str, arguments: Mapping[str, object]) -> dict[str, Any]:
        """Runs a tool of the bridge server. If FreeCAD is closed, it is started first."""
        try:
            return self._bridge.call(tool, arguments)
        except ConnectorError:
            if program.bridge_answers():
                raise
        program.start()
        return self._bridge.call(tool, arguments)

    def documents(self) -> list[OpenDocument]:
        listed = _value(self._ask("list_documents", {}))
        return [
            OpenDocument(
                name=str(document["name"]),
                path=os.path.realpath(document["path"]) if document.get("path") else None,
                unsaved=bool(document.get("is_modified")),
            )
            for document in listed or []
        ]

    def open_model(self, model: Path, identifier: str) -> None:
        if not model.is_file():
            self._create(model, identifier)
        _value(self._ask("open_document", {"path": str(model)}))

    def _create(self, model: Path, identifier: str) -> None:
        """A new model: made by FreeCAD without a window. Without that program, by the bridge."""
        try:
            program.create_model(model, identifier)
        except ConnectorError:
            created = _value(self._ask("create_document", {"name": identifier}))
            saved = {_DOCUMENT: created["name"], "path": str(model)}
            _value(self._ask("save_document", saved))
            _value(self._ask("close_document", {_DOCUMENT: created["name"]}))

    def save(self, document: str, model: Path) -> None:
        before = _written(model)
        _value(self._ask("save_document", {_DOCUMENT: document}))
        if _written(model) == before:
            raise ConnectorError(
                f"FreeCAD hat {model.name} nicht neu geschrieben. Das Modell ist nicht "
                "gespeichert. Bitte noch einmal speichern."
            )

    def close(self, document: str) -> None:
        _value(self._ask("close_document", {_DOCUMENT: document, "save_changes": False}))

    def check(self, model: Path | None) -> list[Step]:
        steps: list[Step] = []
        for name, step in (
            ("FreeCAD", self._installed),
            ("Bridge", self._bridge_ready),
            ("Abfrage", self._answers),
            ("Projektmodell", lambda: self._only(model)),
            ("Ohne Nachfrage", self._no_reviews),
        ):
            try:
                steps.append(Step(name, True, step()))
            except ConnectorError as failed:
                steps.append(Step(name, False, str(failed)))
                break
        return steps

    def _installed(self) -> str:
        found = program.version()
        if found is None:
            raise ConnectorError(
                f"FreeCAD ist nicht installiert unter {program.location()}. Der Ort lässt sich "
                "in den Einstellungen von DarkCAD angeben."
            )
        shown = ".".join(str(part) for part in found)
        if found < _OLDEST_FREECAD:
            needed = ".".join(str(part) for part in _OLDEST_FREECAD)
            raise ConnectorError(f"FreeCAD {shown} ist zu alt. Nötig ist mindestens {needed}.")
        return f"FreeCAD {shown} ist installiert."

    def _bridge_ready(self) -> str:
        program.start()
        if not program.has_pairing_key():
            raise ConnectorError(
                "Die Bridge läuft, aber der Kopplungsschlüssel fehlt. In FreeCAD in der Werkbank "
                "„Robust MCP Bridge“ die Kopplung einrichten. DarkCAD legt keinen Schlüssel an "
                "und ersetzt keinen."
            )
        return "FreeCAD läuft, die Bridge antwortet, der Kopplungsschlüssel ist da."

    def _answers(self) -> str:
        running = _value(self._ask("get_freecad_version", {})).get("version", "unbekannt")
        return f"Eine Abfrage kommt zurück (FreeCAD {running}, Server {self._server})."

    def _only(self, model: Path | None) -> str:
        if model is None:
            return "Kein Projekt gewählt."
        documents = self.documents()
        place = os.path.realpath(model)
        others = [document.name for document in documents if document.path != place]
        if len(others) == len(documents):
            raise ConnectorError(f"{model.name} ist in FreeCAD nicht offen.")
        if others:
            raise ConnectorError(
                f"In FreeCAD sind weitere Dokumente offen: {', '.join(others)}. Bitte schließen."
            )
        return f"{model.name} ist offen, und nur dieses."

    def _no_reviews(self) -> str:
        still_on = program.reviews_on()
        if still_on:
            switches = " und ".join(f"„{switch}“" for switch in still_on)
            raise ConnectorError(
                f"FreeCAD fragt noch nach. In FreeCAD in den Einstellungen der Robust MCP Bridge, "
                f"Gruppe „Local review“, den Haken herausnehmen bei {switches} und die Bridge "
                "neu starten. DarkCAD ändert diese Einstellungen nicht selbst."
            )
        return "FreeCAD fragt bei keinem Aufruf nach."

    def call(self, tool: str, arguments: Mapping[str, object], document: str) -> dict[str, Any]:
        passed = dict(arguments)
        if _DOCUMENT in self._listed[tool]["inputSchema"].get("properties", {}):
            passed[_DOCUMENT] = document
        return self._ask(tool, passed)

    def end(self) -> None:
        self._bridge.end()


def _written(model: Path) -> tuple[int, int] | None:
    """When and how large a file was written last; `None` if it is not there."""
    try:
        seen = model.stat()
    except OSError:
        return None
    return seen.st_mtime_ns, seen.st_size


def _value(answer: Mapping[str, Any]) -> Any:
    """What a tool of the bridge server has returned, or the error it has reported."""
    texts = [
        part.get("text", "") for part in answer.get("content") or [] if part.get("type") == "text"
    ]
    if answer.get("isError"):
        raise ConnectorError("FreeCAD meldet: " + (" ".join(texts) or "einen Fehler ohne Text"))
    structured = answer.get("structuredContent")
    if isinstance(structured, dict):
        # The server wraps a value that is no object in {"result": ...}.
        return structured.get("result", structured)
    try:
        return json.loads(texts[0]) if texts else None
    except ValueError:
        return texts[0]
