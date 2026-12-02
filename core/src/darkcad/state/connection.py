"""What the last check of the connection to the CAD program has found, kept in the app data.

The interface shows it until the next check. Writing it is also what tells the background
service that the connection may have changed.
"""

import json

from darkcad.state.appdata import app_data_dir
from darkcad.store import files

_FILE = "connection.json"
# One step of the check: its name, whether it passed, and what it found.
Step = tuple[str, bool, str]


def note(steps: list[Step]) -> None:
    files.write(app_data_dir() / _FILE, json.dumps(steps, ensure_ascii=False).encode())


def last() -> list[Step]:
    """The steps of the last check; none before the first one."""
    kept = files.read(app_data_dir() / _FILE)
    return [(str(n), bool(p), str(t)) for n, p, t in json.loads(kept)] if kept else []
