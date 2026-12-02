"""Write protection of a revision. The protection itself is the state "locked": no file says so.

This is the one place that knows how the system takes the right to write. Under Windows that
needs access rights instead of file modes; it is filled in with the Windows version (plan 4.8).
"""

import os
from pathlib import Path

from darkcad.store import files, layout

SUPPORTED = os.name == "posix"


def _inside(top: Path) -> list[Path]:
    # A link is left alone: its rights are those of something outside the revision.
    return [path for path in sorted(top.rglob("*")) if not path.is_symlink()]


def protect(revision_dir: Path) -> None:
    """Takes the right to write from everything CAD Lock protects.

    The four folders themselves come last: as long as one of them is writable, the revision
    does not count as locked.
    """
    tops = [revision_dir / name for name in layout.PROTECTED]
    for top in tops:
        for path in reversed(_inside(top)):
            files.set_writable(path, False)
    for top in tops:
        files.set_writable(top, False)


def unprotect(revision_dir: Path) -> None:
    """Gives the right to write back. The four folders come first, for the same reason."""
    tops = [revision_dir / name for name in layout.PROTECTED]
    for top in tops:
        files.set_writable(top, True)
    for top in tops:
        for path in _inside(top):
            files.set_writable(path, True)


def is_protected(revision_dir: Path) -> bool:
    """Whether the revision is locked: none of its four protected folders is writable."""
    return all(not files.is_writable(revision_dir / name) for name in layout.PROTECTED)
