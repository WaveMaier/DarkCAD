"""The connector to FreeCAD: its tools, its documents, and calls passed on to the bridge."""

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from darkcad.connectors.base import ConnectorError, OpenDocument, Tool
from darkcad.connectors.freecad import allowlist
from darkcad.connectors.freecad.bridge import Bridge
from darkcad.domain.door import ToolClass
from darkcad.gate import Call

_LISTING = Path(__file__).with_name("tools.json")
# The arguments of the bridge tools that name the document and a file to read.
_DOCUMENT = "doc_name"
_FILE = "file_path"


class FreecadConnector:
    """FreeCAD through the server of the Robust MCP Bridge."""

    def __init__(self) -> None:
        self._bridge = Bridge()
        listing = json.loads(_LISTING.read_text(encoding="utf-8"))
        self._listed: dict[str, dict[str, Any]] = {tool["name"]: tool for tool in listing["tools"]}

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

    def documents(self) -> list[OpenDocument]:
        listed = _value(self._bridge.call("list_documents", {}))
        return [
            OpenDocument(
                name=str(document["name"]),
                path=os.path.realpath(document["path"]) if document.get("path") else None,
                unsaved=bool(document.get("is_modified")),
            )
            for document in listed or []
        ]

    def open_model(self, model: Path, identifier: str) -> None:
        if model.is_file():
            _value(self._bridge.call("open_document", {"path": str(model)}))
            return
        created = _value(self._bridge.call("create_document", {"name": identifier}))
        saved = {_DOCUMENT: created["name"], "path": str(model)}
        _value(self._bridge.call("save_document", saved))

    def save(self, document: str) -> None:
        _value(self._bridge.call("save_document", {_DOCUMENT: document}))

    def close(self, document: str) -> None:
        _value(self._bridge.call("close_document", {_DOCUMENT: document, "save_changes": False}))

    def call(self, tool: str, arguments: Mapping[str, object], document: str) -> dict[str, Any]:
        passed = dict(arguments)
        if _DOCUMENT in self._listed[tool]["inputSchema"].get("properties", {}):
            passed[_DOCUMENT] = document
        return self._bridge.call(tool, passed)

    def end(self) -> None:
        self._bridge.end()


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
