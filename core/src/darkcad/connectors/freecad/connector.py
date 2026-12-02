"""The connector to FreeCAD: its tools, its documents, and calls passed on to the bridge."""

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from darkcad.connectors.base import ConnectorError, OpenDocument, Step, Tool
from darkcad.connectors.freecad import allowlist, drawing, headless, program
from darkcad.connectors.freecad.bridge import Bridge
from darkcad.domain.door import ToolClass
from darkcad.gate import Call
from darkcad.store import files

_LISTING = Path(__file__).with_name("tools.json")
# The arguments of the bridge tools that name the document and a file to read.
_DOCUMENT = "doc_name"
_FILE = "file_path"
# Below this volume in mm³ a body counts as none, and sizes may differ by this many mm.
_SMALLEST_VOLUME = 1e-6
_SIZE_TOLERANCE = 0.02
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
            name = program.document_name(identifier)
            headless.run("create", model=model, identifier=identifier, document=name)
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
        answer = self._ask(tool, passed)
        if allowlist.classify(tool) is ToolClass.READ_FILE and not answer.get("isError"):
            self._mark_as_input(document, _value(answer), str(arguments.get(_FILE, "")))
        return answer

    def _mark_as_input(self, document: str, imported: Any, file: str) -> None:
        """Notes at every part that was read in which file of Inputs/ it comes from.

        Such a part appears in the exploded drawing, but not in STEP and DXF.
        """
        read_in = imported if isinstance(imported, dict) else {}
        names = [name for name in (*read_in.get("objects", []), read_in.get("object")) if name]
        if not names:
            return
        prop = headless.INPUT_PROPERTY
        mark = (
            "import FreeCAD\n"
            f"document = FreeCAD.getDocument({document!r})\n"
            f"for name in {names!r}:\n"
            "    part = document.getObject(name)\n"
            "    if part is None:\n"
            "        continue\n"
            f"    if {prop!r} not in part.PropertiesList:\n"
            f"        part.addProperty('App::PropertyString', {prop!r}, 'DarkCAD')\n"
            f"    setattr(part, {prop!r}, {Path(file).name!r})\n"
        )
        self._python(mark)

    def set_material(self, document: str, part: str, material: str) -> None:
        prop = headless.MATERIAL_PROPERTY
        note = (
            "import FreeCAD\n"
            f"document = FreeCAD.getDocument({document!r})\n"
            f"found = [one for one in document.Objects if {part!r} in (one.Label, one.Name)]\n"
            "for part in found:\n"
            f"    if {prop!r} not in part.PropertiesList:\n"
            f"        part.addProperty('App::PropertyString', {prop!r}, 'DarkCAD')\n"
            f"    setattr(part, {prop!r}, {material!r})\n"
            "_result_ = [part.Label for part in found]\n"
        )
        if not self._python(note):
            raise ConnectorError(
                f"Das Teil „{part}“ gibt es im Modell nicht. Der Name steht im Modellbaum."
            )

    def _python(self, code: str) -> Any:
        """Runs Python of DarkCAD itself in FreeCAD; returns what it assigned to `_result_`."""
        answer = self._ask("execute_python", {"code": code})
        _value(answer)
        done = answer.get("structuredContent")
        if not isinstance(done, dict) or not done.get("success"):
            told = done.get("error_traceback") if isinstance(done, dict) else None
            last = str(told or "ohne Meldung").strip().splitlines()[-1]
            raise ConnectorError(f"FreeCAD meldet: {last}")
        return done.get("result")

    def running(self) -> bool:
        return program.bridge_answers()

    def measure(self, model: Path, what: str, details: Mapping[str, str]) -> dict[str, Any]:
        return headless.run(what, model=model, **details)

    def preview(self, model: Path, target: Path) -> None:
        headless.run("preview", model=model, step=target)

    def make_outputs(self, model: Path, identifier: str, folder: Path, date: str) -> list[str]:
        made = headless.run("outputs", model=model, folder=folder, identifier=identifier)
        drawing_name = f"{identifier}_Explosionszeichnung.pdf"
        files.write(
            folder / drawing_name, drawing.explosion_pdf(made["explosion"], identifier, date)
        )
        step = f"{identifier}.step"
        sides = {side: f"{identifier}_{side}.dxf" for side in made["views"]}
        missing = [name for name in (step, *sides.values()) if not (folder / name).is_file()]
        if missing:
            raise ConnectorError(
                f"FreeCAD hat nicht alle Ausgaben geschrieben. Es fehlt: {missing}."
            )
        _prove_step(folder / step, made)
        _prove_dxf({side: folder / name for side, name in sides.items()}, made["views"])
        return [step, *sides.values(), drawing_name]

    def end(self) -> None:
        self._bridge.end()


def _prove_step(step: Path, made: Mapping[str, Any]) -> None:
    """Reads the STEP back: the same number of parts, the same volume, the same size."""
    back = headless.run("check", step=step)
    own, total = made["own"], made["own_total"]["size"]
    volume = sum(part["volume"] for part in own)
    read_volume = sum(part["volume"] for part in back["parts"])
    read_total = back.get("total", {}).get("size", [0.0, 0.0, 0.0])
    same_size = _same_size(total, read_total, _SIZE_TOLERANCE)
    same_volume = abs(volume - read_volume) <= max(volume * 1e-4, _SMALLEST_VOLUME)
    if len(back["parts"]) != len(own) or not same_size or not same_volume:
        raise ConnectorError(
            f"Die STEP-Datei stimmt nicht mit dem Modell überein: {len(back['parts'])} statt "
            f"{len(own)} Teile, Volumen {read_volume:.3f} statt {volume:.3f} mm³, Maße "
            f"{_shown(read_total)} statt {_shown(total)} mm."
        )


def _prove_dxf(drawings: Mapping[str, Path], views: Mapping[str, list[float]]) -> None:
    """Reads every DXF back: it has lines, and it is as large as the view of the parts."""
    sizes = []
    for side, file in drawings.items():
        expected = views[side]
        size = drawing.dxf_size(file.read_text(encoding="utf-8"))
        if size is None:
            raise ConnectorError(f"{file.name} enthält keine Linien.")
        if not _same_size(size, expected, _SIZE_TOLERANCE + 0.01 * max(expected)):
            raise ConnectorError(
                f"{file.name} ist {_shown(size)} mm groß, die Ansicht der Teile {_shown(expected)}."
            )
        sizes.append((side, size))
    # Views that face each other show the same outline.
    for (side, size), (other, other_size) in zip(sizes[0::2], sizes[1::2], strict=True):
        if not _same_size(size, other_size, _SIZE_TOLERANCE):
            raise ConnectorError(f"Die Ansichten {side} und {other} sind nicht gleich groß.")


def _same_size(one: Any, other: Any, tolerance: float) -> bool:
    return all(abs(a - b) <= tolerance for a, b in zip(one, other, strict=True))


def _shown(size: Any) -> str:
    return " x ".join(f"{value:.2f}" for value in size)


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
