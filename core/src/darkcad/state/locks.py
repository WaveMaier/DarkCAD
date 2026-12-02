"""File locks of the operating system: one writer at a time, across every process of DarkCAD.

A lock is free the moment its holder ends, however it ends. Waiting for a lock is limited: who
does not get it in time is refused and told who is writing.
"""

import os
import re
import sys
import time
from collections.abc import Iterable, Iterator
from contextlib import ExitStack, contextmanager

from darkcad.domain.project import Revision
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules, Scope
from darkcad.state.appdata import app_data_dir
from darkcad.store import files

_FOLDER = "locks"
_REVISION = re.compile(r"^revision-([0-9]+)-([0-9]+)$")
# The lock every creation of a project or revision holds: so two never get the same number.
CREATION = "create"
# How long a command waits for a lock, and how long between two tries, in seconds.
WAIT = 10.0
_RETRY = 0.02

if sys.platform == "win32":
    import msvcrt

    def _try(handle: int) -> bool:
        try:
            msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True
else:
    import fcntl

    def _try(handle: int) -> bool:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True


def revision(revision: Revision) -> str:
    """The name of the lock every writer of a revision holds."""
    return f"revision-{revision.project.number}-{revision.number}"


def revision_of(name: str) -> tuple[int, int] | None:
    """The numbers of project and revision a lock name stands for, if it names a revision."""
    match = _REVISION.match(name)
    return (int(match[1]), int(match[2])) if match else None


def rules(scope: Scope) -> str:
    """The name of the lock every writer of a rule file holds."""
    match scope:
        case RubrikRules(rubrik):
            return f"rules-{rubrik.name}"
        case DrawingRules():
            return "rules-DRAWINGS"
        case ProjectRules(of_revision):
            # The rules of a project are a part of its revision.
            return revision(of_revision)


@contextmanager
def _one(name: str, holder: str) -> Iterator[None]:
    folder = app_data_dir() / _FOLDER
    files.make_folders(app_data_dir(), (_FOLDER,))
    told = folder / f"{name}.holder"
    handle = os.open(folder / f"{name}.lock", os.O_RDWR | os.O_CREAT)
    try:
        waited_since = time.monotonic()
        while not _try(handle):
            if time.monotonic() - waited_since > WAIT:
                writing = (files.read(told) or b"ein anderer Vorgang").decode()
                raise Rejection(
                    Code.BUSY, f"Gerade schreibt {writing}. Bitte gleich noch einmal versuchen."
                )
            time.sleep(_RETRY)
        files.write(told, holder.encode())
        yield
    finally:
        # Closing the file gives the lock back, as the end of the process would.
        os.close(handle)


@contextmanager
def held(names: Iterable[str], holder: str) -> Iterator[None]:
    """Holds the locks of these names for the block.

    Several locks are always taken in the same order, so two commands never wait for each other.
    `holder` says in plain text who writes; a command that waits too long is told so.
    """
    with ExitStack() as stack:
        for name in sorted(set(names)):
            stack.enter_context(_one(name, holder))
        yield
