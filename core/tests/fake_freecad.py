"""Test helper, not part of the product: stands in for the bridge server and FreeCAD.

    python fake_freecad.py <state file>

It speaks MCP over standard input and output like the real server. What is "open in FreeCAD"
lives in the state file, so it outlasts this process the way FreeCAD outlasts the bridge server.
`execute_python` really runs the code it is given, so a test can let "the AI" touch files.
"""

import json
import re
import sys
from pathlib import Path
from typing import Any

STATE = Path(sys.argv[1])
LOOKS_ONLY = ("list_", "get_", "inspect_", "validate_", "fit_", "zoom_", "set_view")


def load() -> dict[str, dict[str, Any]]:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def keep(documents: dict[str, dict[str, Any]]) -> None:
    STATE.write_text(json.dumps(documents))


def run(tool: str, arguments: dict[str, Any]) -> Any:
    documents = load()
    name = str(arguments.get("doc_name"))
    if tool == "list_documents":
        return [
            {"name": n, "label": n, "path": d["path"], "is_modified": d["modified"]}
            for n, d in documents.items()
        ]
    if tool == "open_document":
        name = "_" + re.sub(r"[^A-Za-z0-9_]", "_", Path(arguments["path"]).stem)
        documents[name] = {"path": arguments["path"], "modified": False}
    elif tool == "create_document":
        name = "_" + re.sub(r"[^A-Za-z0-9_]", "_", arguments["name"])
        documents[name] = {"path": None, "modified": True}
    elif tool == "save_document":
        path = arguments.get("path") or documents[name]["path"]
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with Path(path).open("ab") as model:
            model.write(b"saved ")
        documents[name] = {"path": path, "modified": False}
    elif tool == "close_document":
        del documents[name]
    elif tool == "execute_python":
        exec(arguments["code"], {"documents": documents})
        for document in documents.values():
            document["modified"] = True
    elif not tool.startswith(LOOKS_ONLY):
        documents[name]["modified"] = True
    keep(documents)
    return {"name": name, "tool": tool, "arguments": arguments}


def main() -> None:
    STATE.with_suffix(".started").write_text("x")
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        if message["method"] == "initialize":
            result: dict[str, Any] = {"protocolVersion": "2025-06-18", "capabilities": {}}
        else:
            params = message["params"]
            try:
                value = run(params["name"], params.get("arguments") or {})
                text = json.dumps(value)
                result = {"content": [{"type": "text", "text": text}], "isError": False}
                result["structuredContent"] = {"result": value}
            except Exception as error:
                failed = f"{type(error).__name__}: {error}"
                result = {"content": [{"type": "text", "text": failed}], "isError": True}
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)


if __name__ == "__main__":
    main()
