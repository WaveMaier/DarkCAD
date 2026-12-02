"""The one place that writes files.

A file is written whole under another name and then moved into place. So a file is old or new,
never half, whenever a process is ended. The same holds for a folder that is built first and
then moved into place.
"""

import hashlib
import os
import shutil
import stat
import sys
import time
from pathlib import Path

# The name of everything that is not finished yet starts like this. Readers skip it.
UNFINISHED = ".darkcad-"
_CHUNK = 1024 * 1024
# Under Windows: how often a file is tried to be put in place, and the pause between two tries.
_PUT_TRIES = 100
_PUT_PAUSE = 0.01


def is_unfinished(path: Path) -> bool:
    return path.name.startswith(UNFINISHED)


def unfinished(path: Path) -> Path:
    """Where a file or folder is built before it is moved to `path`."""
    return path.with_name(f"{UNFINISHED}{path.name}.{os.getpid()}")


def write(path: Path, content: bytes) -> None:
    """Puts a file with this content at `path`, in one step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = unfinished(path)
    with scratch.open("wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    _put(scratch, path)
    # What an ended writer of this file has left behind. Only one process writes a file at a
    # time, so nothing found here is still in use.
    for left in path.parent.glob(f"{UNFINISHED}{path.name}.*"):
        left.unlink()


def _put(scratch: Path, path: Path) -> None:
    """Moves the written file to its place.

    Windows refuses that for the moment in which somebody else reads the old file. Reading
    needs no lock, so that moment comes; it is waited out, for a limited time.
    """
    tries = _PUT_TRIES if sys.platform == "win32" else 1
    for _ in range(tries - 1):
        try:
            scratch.replace(path)
        except PermissionError:
            time.sleep(_PUT_PAUSE)
        else:
            return
    scratch.replace(path)


def read(path: Path) -> bytes | None:
    """The content of a file, or `None` if there is none."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def remove(path: Path) -> None:
    """Removes a file. A file that is not there is removed already."""
    path.unlink(missing_ok=True)


def checksum(path: Path) -> str:
    """The SHA-256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def checksum_of(content: bytes) -> str:
    """The SHA-256 of content that is not a file yet."""
    return hashlib.sha256(content).hexdigest()


def checksums(folder: Path) -> dict[str, str]:
    """The SHA-256 of every finished file below a folder, by its path from that folder."""
    found = {}
    for path in sorted(folder.rglob("*")) if folder.is_dir() else []:
        relative = path.relative_to(folder)
        if path.is_file() and not any(part.startswith(UNFINISHED) for part in relative.parts):
            found[relative.as_posix()] = checksum(path)
    return found


def sizes(folder: Path) -> dict[str, int]:
    """The size in bytes of every finished file directly in a folder, by its name."""
    found = {}
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        if path.is_file() and not path.is_symlink() and not is_unfinished(path):
            found[path.name] = path.stat().st_size
    return found


def imprint(folder: Path, leave_out: tuple[Path, ...] = ()) -> dict[str, tuple[int, int, int]]:
    """Size, change time and rights of everything below a folder, by its path from there.

    Enough to see afterwards that something was added, removed or changed, without reading it.
    What lies in one of the folders to leave out is not looked at.
    """
    found = {}
    for path in folder.rglob("*") if folder.is_dir() else []:
        if any(skipped == path or skipped in path.parents for skipped in leave_out):
            continue
        try:
            seen = path.lstat()
        except OSError:
            continue
        size = seen.st_size if stat.S_ISREG(seen.st_mode) else 0
        found[path.relative_to(folder).as_posix()] = (size, seen.st_mtime_ns, seen.st_mode)
    return found


def make_folders(parent: Path, names: tuple[str, ...]) -> None:
    for name in names:
        (parent / name).mkdir(parents=True, exist_ok=True)


def copy(source: Path, target: Path) -> None:
    """Copies a file with its content only: the copy is writable, whatever the source is."""
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def copy_folder(source: Path, target: Path) -> None:
    """Copies a folder with all that is in it. Links inside it stay links."""
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, target, symlinks=True)


def move_into_place(built: Path, place: Path) -> None:
    """Moves a finished folder to its place, in one step. The place must not exist yet."""
    built.rename(place)


def remove_folder(folder: Path) -> None:
    """Removes a folder with all that is in it. A folder that is not there is removed already."""
    if folder.is_dir():
        shutil.rmtree(folder)


def remove_unfinished(folder: Path) -> None:
    """Removes what an ended process has left unfinished in a folder."""
    for left in folder.glob(f"{UNFINISHED}*") if folder.is_dir() else []:
        if left.is_dir():
            shutil.rmtree(left)
        else:
            left.unlink()


def set_writable(path: Path, writable: bool) -> None:
    """Takes the right to write from everybody, or gives it back to the owner."""
    mode = stat.S_IMODE(path.stat().st_mode)
    everybody = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH
    path.chmod((mode | stat.S_IWUSR) if writable else (mode & ~everybody))


def is_writable(path: Path) -> bool:
    """Whether anybody has the right to write, by the rights the file or folder carries."""
    return bool(stat.S_IMODE(path.stat().st_mode) & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
