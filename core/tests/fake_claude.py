"""Stands in for Claude Code in the tests: answers `auth status` and runs "one message".

It writes down how it was called (arguments, environment, input) beside itself, so a test can
see that every lock holds. A file `signed-out` beside it makes it say that nobody is signed in.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(sys.argv[0]).resolve().parent


def main() -> int:
    args = sys.argv[1:]
    if args[:2] == ["auth", "status"]:
        signed_in = not (HERE / "signed-out").exists()
        print(json.dumps({"loggedIn": signed_in, "authMethod": "claude.ai"}))
        return 0 if signed_in else 1
    message = sys.stdin.read()
    seen = {"args": args, "env": dict(os.environ), "input": message, "cwd": str(Path.cwd())}
    (HERE / "seen.json").write_text(json.dumps(seen), encoding="utf-8")
    servers = [{"name": "darkcad", "status": "connected"}]
    lines = [
        {"type": "system", "subtype": "init", "mcp_servers": servers},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Gebaut."}]}},
        {"type": "user", "message": {"content": []}},
        {"type": "result", "subtype": "success", "is_error": False, "num_turns": 3},
    ]
    for line in lines:
        print(json.dumps(line), flush=True)
    return 0


sys.exit(main())
