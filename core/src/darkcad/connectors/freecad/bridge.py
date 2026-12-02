"""The server of the bridge as a child process that speaks MCP over its input and output.

The door starts it only when a tool of FreeCAD is needed, and starts it again after it has
ended. An AI gets its list of tools without it, from the list DarkCAD carries.
"""

import json
import os
import queue
import subprocess
import sys
import threading
from collections.abc import Mapping
from typing import IO, Any

from darkcad.connectors.base import ConnectorError

# The stand-in for the bridge server in tests: its command line, one argument per line.
SERVER_ENV = "DARKCAD_BRIDGE_SERVER"
_PROTOCOL = "2025-06-18"
# Seconds the server gets to answer the first greeting, and to answer one call of a tool. A run
# of Python may take long; FreeCAD itself ends it after its own limit.
_GREETING_SECONDS = 60
_CALL_SECONDS = 660
_GONE = "Die Verbindung zu FreeCAD ist abgerissen. Den Aufruf bitte noch einmal versuchen."


def server_command() -> list[str]:
    """How the bridge server is started: DarkCAD's own program with the command `bruecke`."""
    stand_in = os.environ.get(SERVER_ENV)
    if stand_in:
        return stand_in.splitlines()
    if getattr(sys, "frozen", False):
        return [sys.executable, "bruecke"]
    return [sys.executable, "-m", "darkcad", "bruecke"]


class Bridge:
    """One connection to the bridge server. It starts the server when it is first needed."""

    def __init__(self) -> None:
        self._server: subprocess.Popen[bytes] | None = None
        self._answers: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self._next_id = 0

    def call(self, tool: str, arguments: Mapping[str, object]) -> dict[str, Any]:
        """Runs a tool of the server and returns its answer: content, and whether it failed."""
        self._start()
        return self._ask("tools/call", {"name": tool, "arguments": arguments}, _CALL_SECONDS)

    def end(self) -> None:
        """Ends the server. FreeCAD itself keeps running."""
        server, self._server = self._server, None
        if server is not None:
            server.kill()
            server.wait()

    def _start(self) -> None:
        if self._server is not None and self._server.poll() is None:
            return
        self.end()
        try:
            self._server = subprocess.Popen(
                server_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE
            )
        except OSError as error:
            raise ConnectorError(
                f"Der Server der Bridge lässt sich nicht starten: {error}"
            ) from error
        self._answers = queue.Queue()
        assert self._server.stdout is not None
        reader = threading.Thread(
            target=_read, args=(self._server.stdout, self._answers), daemon=True
        )
        reader.start()
        greeting = {
            "protocolVersion": _PROTOCOL,
            "capabilities": {},
            "clientInfo": {"name": "darkcad", "version": "1"},
        }
        try:
            self._ask("initialize", greeting, _GREETING_SECONDS)
        except ConnectorError as down:
            self.end()
            raise ConnectorError(
                "FreeCAD antwortet nicht. Läuft FreeCAD, und ist dort die Robust MCP Bridge "
                f"gestartet? ({down})"
            ) from down
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _ask(self, method: str, params: Mapping[str, object], seconds: float) -> dict[str, Any]:
        self._next_id += 1
        asked = self._next_id
        self._send({"jsonrpc": "2.0", "id": asked, "method": method, "params": params})
        while True:
            try:
                answer = self._answers.get(timeout=seconds)
            except queue.Empty:
                self.end()
                raise ConnectorError(
                    f"FreeCAD hat {seconds:.0f} Sekunden nicht geantwortet."
                ) from None
            if answer is None:
                self.end()
                raise ConnectorError(_GONE)
            if answer.get("id") != asked:
                # A notification or a request of the server: the door has no use for either.
                continue
            if "error" in answer:
                raise ConnectorError(str(answer["error"].get("message", answer["error"])))
            result: dict[str, Any] = answer.get("result") or {}
            return result

    def _send(self, message: Mapping[str, object]) -> None:
        server = self._server
        if server is None or server.stdin is None:
            raise ConnectorError(_GONE)
        try:
            server.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode())
            server.stdin.flush()
        except OSError as error:
            self.end()
            raise ConnectorError(_GONE) from error


def _read(stream: IO[bytes], answers: "queue.Queue[dict[str, Any] | None]") -> None:
    """Hands every message of the server on, and `None` once the server has ended."""
    for line in stream:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict):
            answers.put(message)
    answers.put(None)
