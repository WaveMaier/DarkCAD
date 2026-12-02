"""The door as an MCP server on standard input and output: the command `darkcad mcp`.

Every AI starts its own. It answers at once, also while FreeCAD is closed, and it does not end
on an error: whatever goes wrong becomes an answer to the AI.
"""

import json
import os
import sys
import traceback
from importlib.metadata import version
from typing import Any, BinaryIO

from darkcad.services import door
from darkcad.services.door import Door

# The ticket DarkCAD gives to a session it starts itself. It decides the role of the session.
TICKET_ENV = "DARKCAD_MCP_TICKET"
_PROTOCOL = "2025-06-18"
_UNKNOWN_METHOD = -32601
_FAILED = -32603


class _Server:
    def __init__(self) -> None:
        self._door: Door | None = None

    def door(self, who: str = "KI") -> Door:
        """The session of this AI. It begins with the first message that needs it."""
        if self._door is None:
            self._door = door.connect(who, os.environ.get(TICKET_ENV, ""))
        return self._door

    def end(self) -> None:
        if self._door is not None:
            self._door.end()

    def answer(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """The answer to one message; `None` for a notification."""
        method, asked = message.get("method"), message.get("id")
        if asked is None or method is None:
            return None
        try:
            result = self._result(method, message.get("params") or {})
        except LookupError:
            failed = {"code": _UNKNOWN_METHOD, "message": f"Unbekannte Methode: {method}"}
            return {"jsonrpc": "2.0", "id": asked, "error": failed}
        except Exception as error:
            # The server never ends on an error: the AI is told, the details go to the log.
            traceback.print_exc()
            failed = {"code": _FAILED, "message": f"DarkCAD: {error}"}
            return {"jsonrpc": "2.0", "id": asked, "error": failed}
        return {"jsonrpc": "2.0", "id": asked, "result": result}

    def _result(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "initialize":
            client = params.get("clientInfo") or {}
            opened = self.door(str(client.get("name") or "KI"))
            return {
                "protocolVersion": params.get("protocolVersion") or _PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "darkcad", "version": version("darkcad")},
                "instructions": opened.instructions(),
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": self.door().tools()}
        if method == "tools/call":
            return self.door().call(str(params.get("name")), params.get("arguments") or {})
        raise LookupError(method)


def serve(stdin: BinaryIO, stdout: BinaryIO) -> int:
    """Answers the messages of one AI, one JSON document per line, until it is gone."""
    server = _Server()
    try:
        for line in stdin:
            try:
                received = json.loads(line)
            except ValueError:
                continue
            for message in received if isinstance(received, list) else [received]:
                answer = server.answer(message) if isinstance(message, dict) else None
                if answer is not None:
                    stdout.write((json.dumps(answer, ensure_ascii=False) + "\n").encode())
                    stdout.flush()
    finally:
        server.end()
    return 0


def main() -> int:
    return serve(sys.stdin.buffer, sys.stdout.buffer)
