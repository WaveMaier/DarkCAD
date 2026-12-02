"""The door as an AI meets it: `darkcad mcp` as a real process, with a stand-in for FreeCAD."""

import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from darkcad.domain.command import Request
from darkcad.domain.door import Role
from darkcad.domain.history import Kind
from darkcad.domain.report import Result, RuleResult
from darkcad.domain.rules import ProjectRules
from darkcad.services import history, projects, release, rules
from darkcad.state import sessions
from darkcad.state.sessions import Ticket
from darkcad.store import files, layout, protection

HERE = Path(__file__).parent
Ask = Callable[..., Request]


class Ai:
    """An AI that talks to its own `darkcad mcp`."""

    def __init__(self, name: str, ticket: str = "") -> None:
        env = {**os.environ, "DARKCAD_MCP_TICKET": ticket}
        self._door = subprocess.Popen(
            [sys.executable, "-m", "darkcad", "mcp"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=env,
        )
        self._asked = 0
        client = {"name": name, "version": "1"}
        self.greeting = self.ask(
            "initialize", {"protocolVersion": "2025-06-18", "clientInfo": client}
        )

    def ask(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        assert self._door.stdin is not None
        assert self._door.stdout is not None
        self._asked += 1
        message = {"jsonrpc": "2.0", "id": self._asked, "method": method, "params": params}
        self._door.stdin.write((json.dumps(message) + "\n").encode())
        self._door.stdin.flush()
        answer = json.loads(self._door.stdout.readline())
        assert answer["id"] == self._asked
        result: dict[str, Any] = answer["result"]
        return result

    def tools(self) -> list[str]:
        return [tool["name"] for tool in self.ask("tools/list", {})["tools"]]

    def call(self, tool: str, **arguments: Any) -> tuple[bool, str]:
        """Calls a tool. Returns whether it passed, and the text of the answer."""
        answer = self.ask("tools/call", {"name": tool, "arguments": arguments})
        return not answer["isError"], answer["content"][0]["text"]

    def passes(self, tool: str, **arguments: Any) -> str:
        passed, text = self.call(tool, **arguments)
        assert passed, text
        return text

    def refused(self, tool: str, *says: str, **arguments: Any) -> str:
        passed, text = self.call(tool, **arguments)
        assert not passed, text
        for part in says:
            assert part in text, text
        return text

    def leave(self) -> None:
        assert self._door.stdin is not None
        self._door.stdin.close()
        self._door.wait(timeout=15)


@pytest.fixture
def freecad(ablage: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in for FreeCAD. Returns its state file: what is open there."""
    state = ablage.parent / "freecad.json"
    command = [sys.executable, str(HERE / "fake_freecad.py"), str(state)]
    monkeypatch.setenv("DARKCAD_BRIDGE_SERVER", "\n".join(command))
    return state


@pytest.fixture
def project(ablage: Path, ask: Ask, freecad: Path) -> Path:
    """Project 1 with a rule and an input. Returns its revision folder."""
    assert projects.create("Blech", "Winkel", ask()).rejected is None
    revision = projects.find(1)
    scope = ProjectRules(revision)
    assert rules.add(scope, "Immer Messing.", ask(rules.read(scope)[1])).rejected is None
    folder = layout.revision_dir(ablage, revision)
    files.write(folder / "Inputs" / "platine.step", b"input")
    return folder


@pytest.fixture
def ai(freecad: Path) -> Iterator[Ai]:
    connected = Ai("Claude Code")
    yield connected
    connected.leave()


def kinds() -> list[Kind]:
    return [entry.kind for entry in history.read(projects.find(1))]


def test_the_list_of_tools_comes_at_once_and_without_freecad(ai: Ai, freecad: Path) -> None:
    assert "darkcad_projekt_oeffnen" in ai.greeting["instructions"]
    offered = ai.tools()
    assert {"darkcad_projekte", "darkcad_speichern", "pad_sketch", "execute_python"} <= set(offered)
    # Blocked tools are not offered, and nothing of the checker's.
    assert not {"export_step", "save_document", "run_macro", "darkcad_pruefbericht"} & set(offered)
    ai.refused("pad_sketch", "darkcad_projekt_oeffnen")
    ai.passes("darkcad_projekte")
    assert not freecad.with_suffix(".started").exists(), "FreeCAD was touched"


def test_work_goes_through_the_open_project(ai: Ai, project: Path, freecad: Path) -> None:
    opened = json.loads(ai.passes("darkcad_projekt_oeffnen", nummer=1))
    assert opened["projekt"] == "1_Winkel_Rev1.0"
    assert opened["regeln"]["Projekt"] == ["Immer Messing."]
    assert opened["inputs"] == ["platine.step"]
    model = project / "FreeCAD" / "1_Winkel_Rev1.0.FCStd"
    assert model.is_file(), "the model was not created"

    # DarkCAD sets the document itself; another one is refused.
    passed = json.loads(ai.passes("pad_sketch", sketch_name="Sketch", length=5))
    assert passed["arguments"]["doc_name"] == "_1_Winkel_Rev1_0"
    ai.refused("pad_sketch", "Dokumentnamen weglassen", doc_name="Unbenannt")
    ai.refused("export_step", "CAD Lock", file_path="/tmp/x.step")
    ai.refused("create_gear", "nicht")
    ai.refused("import_step", "Inputs/", file_path="/etc/hosts")
    ai.passes("import_step", file_path=str(project / "Inputs" / "platine.step"))
    ai.refused("darkcad_projekt_oeffnen", "Rolle", nummer=1, rolle="Prüfer")
    ai.refused("darkcad_pruefbericht", "Rolle", ergebnisse=[])

    before = model.read_bytes()
    assert "Gespeichert" in ai.passes("darkcad_speichern")
    assert model.read_bytes() != before
    ai.passes("darkcad_historie", text="Winkel um 5 mm verlängert.")
    written = kinds()
    assert written.count(Kind.CALL) == 2
    assert written.count(Kind.REFUSAL) == 6
    assert written[-1] is Kind.TEXT
    assert json.loads(ai.passes("darkcad_status"))["projekt"] == "1_Winkel_Rev1.0"


def test_python_that_touches_more_than_the_model_stops_the_session(ai: Ai, project: Path) -> None:
    ai.passes("darkcad_projekt_oeffnen", nummer=1)
    harmless = "x = 1 + 1"
    ai.passes("execute_python", code=harmless)
    target = project / "Inputs" / "platine.step"
    harmful = f"open({str(target)!r}, 'w').write('getauscht')"
    ai.refused("execute_python", "Inputs/platine.step", "arbeitet nicht weiter", code=harmful)
    ai.refused("list_objects", "arbeitet nicht weiter")
    entries = history.read(projects.find(1))
    assert [e.text for e in entries if e.kind is Kind.PYTHON] == [harmless, harmful]
    assert any(e.kind is Kind.VIOLATION and "platine.step" in e.text for e in entries)


@pytest.mark.skipif(not protection.SUPPORTED, reason="CAD Lock comes with the Windows version")
def test_a_locked_project_can_only_be_looked_at(
    ai: Ai, project: Path, running_app: str, ask: Ask
) -> None:
    ai.passes("darkcad_projekt_oeffnen", nummer=1)
    ai.passes("darkcad_speichern")
    revision = projects.find(1)
    checked = [RuleResult("Projekt", 1, Result.FULFILLED, "Material am Teil: Messing")]
    release.report(revision, "Prüfer", checked, datetime.now().astimezone())
    seen = release.state(revision).version
    locked = release.lock(revision, running_app, ask(seen), datetime.now().astimezone())
    assert locked.rejected is None, locked.text
    ai.passes("list_objects")
    ai.refused("pad_sketch", "CAD Lock", sketch_name="Sketch")
    ai.refused("execute_python", "CAD Lock", code="x = 1")
    ai.refused("darkcad_speichern", "CAD Lock")
    assert "darkcad_cad_lock" not in ai.tools()
    ai.refused("darkcad_cad_lock", "gibt es nicht")
    protection.unprotect(project)


def test_the_checker_reports_and_gets_no_tool_of_freecad(ai: Ai, project: Path) -> None:
    ai.passes("darkcad_projekt_oeffnen", nummer=1)
    checker = Ai("Claude Prüfer", ticket=sessions.issue_ticket(Ticket(Role.CHECKER)))
    try:
        offered = checker.tools()
        assert "darkcad_pruefbericht" in offered
        assert not {"pad_sketch", "execute_python", "darkcad_speichern"} & set(offered)
        assert json.loads(checker.passes("darkcad_projekt_oeffnen", nummer=1))["rolle"] == "Prüfer"
        checker.refused("pad_sketch", "Prüfer", sketch_name="Sketch")
        checker.refused("darkcad_speichern", "Rolle")
        # With unsaved changes in FreeCAD no report is taken.
        ai.passes("pad_sketch", sketch_name="Sketch")
        result = {"regeln": "Projekt", "nummer": 1, "ergebnis": "erfüllt", "begruendung": "Messing"}
        checker.refused("darkcad_pruefbericht", "ungespeicherte", ergebnisse=[result])
        ai.passes("darkcad_speichern")
        checker.refused("darkcad_pruefbericht", "Wortlaut", ergebnisse=[])
        checker.passes("darkcad_pruefbericht", ergebnisse=[result])
        assert release.state(projects.find(1)).report.value == "valid"
        # The checker measures the saved model, without FreeCAD's window, and changes nothing.
        saved = files.checksum(project / "FreeCAD" / "1_Winkel_Rev1.0.FCStd")
        measured = json.loads(checker.passes("darkcad_messen_wandstaerke"))
        assert measured["modell_sha256"] == saved
        assert measured["gemessen"]["teile"][0]["duennste_wand_mm"] == pytest.approx(0.3)
        checker.refused("darkcad_messen_abstand", "erstes fehlt", zweites="Haube")
        ai.refused("darkcad_messen_teile", "Rolle")
        assert files.checksum(project / "FreeCAD" / "1_Winkel_Rev1.0.FCStd") == saved
        # A second checker at the same revision is one agent too many.
        third = Ai("Noch ein Prüfer", ticket=sessions.issue_ticket(Ticket(Role.CHECKER)))
        third.refused("darkcad_projekt_oeffnen", "höchstens", nummer=1)
        third.leave()
    finally:
        checker.leave()


def test_a_takeover_ends_the_work_of_the_earlier_session(ai: Ai, project: Path, ask: Ask) -> None:
    assert projects.create("Blech", "Halter", ask()).rejected is None
    ai.passes("darkcad_projekt_oeffnen", nummer=1)
    other = Ai("Codex")
    try:
        # Another revision while somebody works: refused, with who works where.
        other.refused("darkcad_projekt_oeffnen", "Claude Code", "1_Winkel_Rev1.0", nummer=2)
        # The same revision: the newcomer takes over, the earlier one has to open again.
        other.passes("darkcad_projekt_oeffnen", nummer=1)
        ai.refused("pad_sketch", "Codex", "darkcad_projekt_oeffnen", sketch_name="Sketch")
        other.passes("pad_sketch", sketch_name="Sketch")
    finally:
        other.leave()
    # The session of the other AI has ended: now the first one may open the other project.
    ai.passes("darkcad_projekt_oeffnen", nummer=2)
    ai.passes("pad_sketch", sketch_name="Sketch")
    assert Kind.CALL in [entry.kind for entry in history.read(projects.find(2))]
