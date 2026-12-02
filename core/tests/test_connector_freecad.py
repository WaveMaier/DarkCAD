"""The connector to FreeCAD: every tool of the server version DarkCAD carries is classified."""

import json
from importlib.metadata import version
from pathlib import Path

from darkcad.connectors.freecad import allowlist
from darkcad.domain.door import ToolClass

LISTING = Path(allowlist.__file__).with_name("tools.json")


def tools() -> list[str]:
    return [tool["name"] for tool in json.loads(LISTING.read_text(encoding="utf-8"))["tools"]]


def test_the_list_is_the_one_of_the_installed_server() -> None:
    listing = json.loads(LISTING.read_text(encoding="utf-8"))
    assert listing["server"] == version("freecad-robust-mcp") == "0.8.0"
    assert len(tools()) == len(set(tools())) == 175


def test_every_tool_of_the_server_is_classified() -> None:
    assert [tool for tool in tools() if allowlist.classify(tool) is None] == []
    # And nothing is classified that the server does not have.
    assert len(tools()) == allowlist.CLASSIFIED


def test_a_tool_of_a_newer_server_is_unknown_until_it_is_classified() -> None:
    assert allowlist.classify("create_gear") is None


def test_the_classes_are_the_ones_of_the_plan() -> None:
    assert allowlist.classify("list_objects") is ToolClass.VIEW
    assert allowlist.classify("get_screenshot") is ToolClass.VIEW
    assert allowlist.classify("pad_sketch") is ToolClass.CHANGE
    assert allowlist.classify("create_hole") is ToolClass.CHANGE
    assert allowlist.classify("import_step") is ToolClass.READ_FILE
    assert allowlist.classify("execute_python") is ToolClass.PYTHON
    blocked = [tool for tool in tools() if allowlist.classify(tool) is ToolClass.BLOCKED]
    # Documents, every export, every macro tool, CAM, table import and export.
    for tool in ("create_document", "open_document", "save_document", "close_document"):
        assert tool in blocked
    assert {tool for tool in tools() if tool.startswith(("export_", "cam_"))} <= set(blocked)
    assert {tool for tool in tools() if "macro" in tool} <= set(blocked)
    assert {"spreadsheet_import_csv", "spreadsheet_export_csv"} <= set(blocked)
    for tool in blocked:
        assert allowlist.why_blocked(tool)
    assert "darkcad_speichern" in allowlist.why_blocked("save_document")
