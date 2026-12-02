"""Receipts in the app data: what makes a command run once, whatever is repeated or interrupted.

Before a command is executed, a note is kept: its fingerprint and the result it plans. After
it, the receipt is kept. Both stand in one file per request id.
"""

import json
import time
from dataclasses import asdict, dataclass

from darkcad.domain.command import Receipt
from darkcad.domain.rejection import Code
from darkcad.state.appdata import app_data_dir
from darkcad.store import files

_FOLDER = "receipts"
# Nobody asks for the receipt of a command that old any more.
_KEPT_SECONDS = 30 * 24 * 3600


@dataclass(frozen=True)
class Kept:
    """What is known about a request id: the note, and the receipt once there is one."""

    fingerprint: str
    planned: str
    receipt: Receipt | None


def find(request_id: str) -> Kept | None:
    content = files.read(app_data_dir() / _FOLDER / f"{request_id}.json")
    if content is None:
        return None
    kept = json.loads(content)
    receipt = kept["receipt"]
    if receipt is not None:
        code = receipt.pop("rejected")
        receipt = Receipt(**receipt, rejected=Code(code) if code is not None else None)
    return Kept(kept["fingerprint"], kept["planned"], receipt)


def note(request_id: str, fingerprint: str, planned: str) -> None:
    """Keeps the note of a command that is about to be executed."""
    _write(request_id, {"fingerprint": fingerprint, "planned": planned, "receipt": None})


def keep(request_id: str, fingerprint: str, receipt: Receipt) -> None:
    """Keeps the receipt of a command."""
    answer = asdict(receipt) | {"rejected": receipt.rejected.value if receipt.rejected else None}
    _write(request_id, {"fingerprint": fingerprint, "planned": receipt.result, "receipt": answer})


def _write(request_id: str, kept: dict[str, object]) -> None:
    files.write(app_data_dir() / _FOLDER / f"{request_id}.json", json.dumps(kept).encode())


def prune() -> None:
    """Removes the receipts nobody asks for any more."""
    folder = app_data_dir() / _FOLDER
    oldest = time.time() - _KEPT_SECONDS
    for kept in folder.glob("*.json") if folder.is_dir() else []:
        if kept.stat().st_mtime < oldest:
            files.remove(kept)
