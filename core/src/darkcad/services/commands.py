"""Running a command: under its locks, against the version it expects, once, with a receipt.

Every change of the storage goes through `run`. It is what makes a repeated or interrupted
command harmless (plan, section 4.5).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from darkcad.domain import command
from darkcad.domain.command import Receipt, Request
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.status import StorageState
from darkcad.state import locks, receipts
from darkcad.state.appdata import storage_root
from darkcad.store.ablage import storage_state


def root() -> Path:
    """The storage folder, or the rejection if it cannot be reached."""
    folder = storage_root()
    if folder is None or storage_state(folder) is not StorageState.OK:
        where = folder if folder is not None else "kein Ort eingetragen"
        raise Rejection(Code.STORAGE_UNAVAILABLE, f"Die Ablage ist nicht erreichbar ({where}).")
    return folder


@dataclass(frozen=True)
class Change:
    """What one command does, in the pieces `run` needs."""

    # Action and target name the command, in its fingerprint and to somebody who waits for it.
    action: str
    target: str
    locks: tuple[str, ...]
    # The version of the target as it is now.
    current: Callable[[], str]
    # Checks the command and says what it will make: the new version of the target or the name
    # of what is new. Raises the rejection if the command cannot be done.
    plan: Callable[[], str]
    # Makes what was planned.
    apply: Callable[[str], None]
    # Whether what was planned is there.
    is_done: Callable[[str], bool]
    # The plain text of the receipt for what was made.
    describe: Callable[[str], str]
    # Every detail of the command that is not action, target or expected version.
    details: Mapping[str, str] = field(default_factory=dict)
    # Runs first under the locks: brings an interrupted operation on the target to its end.
    prepare: Callable[[], None] = lambda: None


def run(asked: Request, change: Change) -> Receipt:
    """Runs a command once and returns its receipt.

    A command that is refused gets a receipt as well, with the code of the rejection. Only two
    rejections are raised instead: a lock that stays taken, because the same request may be
    tried again, and a request id that belongs to another command.
    """
    request, expected = command.request_id(asked.id), asked.expected
    fingerprint = command.fingerprint(change.action, change.target, expected or "", change.details)
    needed = (*change.locks, locks.STORAGE)
    with locks.held(needed, holder=f"„{change.action}“ an {change.target}"):
        change.prepare()
        kept = receipts.find(request)
        if kept is not None and kept.fingerprint != fingerprint:
            raise Rejection(
                Code.REQUEST_REUSED,
                "Diese Anfrage-ID gehört zu einem anderen Befehl. Nichts wurde ausgeführt.",
            )
        if kept is not None and kept.receipt is not None:
            return kept.receipt
        try:
            # A note without a receipt: the command was interrupted. What stands in the storage
            # decides whether it was executed.
            planned = kept.planned if kept is not None else None
            if planned is None or not change.is_done(planned):
                planned = _execute(request, fingerprint, expected, change)
            receipt = Receipt(request, planned, change.describe(planned))
        except Rejection as rejection:
            receipt = Receipt(request, "", rejection.text, rejection.code)
        receipts.keep(request, fingerprint, receipt)
        return receipt


def _execute(request: str, fingerprint: str, expected: str | None, change: Change) -> str:
    if expected is not None and change.current() != expected:
        raise Rejection(
            Code.VERSION_CONFLICT,
            f"{change.target} wurde inzwischen geändert. Bitte den neuen Stand ansehen und den "
            "Befehl neu auslösen.",
        )
    planned = change.plan()
    receipts.note(request, fingerprint, planned)
    change.apply(planned)
    return planned
