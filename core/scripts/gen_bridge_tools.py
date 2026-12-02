"""Writes the list of tools of the bridge server DarkCAD carries.

    uv run python scripts/gen_bridge_tools.py           write the list
    uv run python scripts/gen_bridge_tools.py --check   fail if the list is not up to date

The door offers these tools without asking FreeCAD, so an AI gets its list at once, also while
FreeCAD is closed. The list is taken from the installed server itself: its tools are registered
on a server object of our own, which needs no FreeCAD.
"""

import asyncio
import json
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

from freecad_mcp.tools import register_all_tools
from mcp.server import MCPServer

TARGET = Path(__file__).resolve().parent.parent / "src/darkcad/connectors/freecad/tools.json"


async def _no_freecad() -> Any:
    raise RuntimeError("the listing needs no FreeCAD")


async def _tools() -> list[dict[str, Any]]:
    server = MCPServer(name="listing")
    # With the tools that run code: the door classifies them itself.
    register_all_tools(server, _no_freecad, allow_unsafe_code=True)
    return [
        {"name": tool.name, "description": tool.description, "inputSchema": tool.input_schema}
        for tool in await server.list_tools()
    ]


def main() -> int:
    listing = {"server": version("freecad-robust-mcp"), "tools": asyncio.run(_tools())}
    content = json.dumps(listing, ensure_ascii=False, indent=1) + "\n"
    if "--check" not in sys.argv:
        TARGET.write_text(content, encoding="utf-8", newline="\n")
        return 0
    if TARGET.read_text(encoding="utf-8") != content:
        print("tools.json is not up to date: run scripts/gen_bridge_tools.py", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
