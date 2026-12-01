"""The storage folder (Ablage): whether it is reachable, and a watch on that."""

import os
import threading
from collections.abc import Callable
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from darkcad.domain.status import StorageState


def storage_state(root: Path | None) -> StorageState:
    """Tell whether the storage folder is there and readable."""
    if root is None or not root.exists():
        return StorageState.MISSING
    try:
        with os.scandir(root):
            return StorageState.OK
    except OSError:
        return StorageState.UNREADABLE


def _nearest_existing(path: Path) -> Path:
    for candidate in (path, *path.parents):
        if candidate.is_dir():
            return candidate
    return Path(path.anchor)


class _Notify(FileSystemEventHandler):
    def __init__(self, signal: threading.Event) -> None:
        self._signal = signal

    def on_any_event(self, event: FileSystemEvent) -> None:  # noqa: ARG002
        self._signal.set()


class StorageWatch:
    """Calls back whenever the storage folder appears, disappears or changes its access rights.

    The watch sits on the folder that holds the storage folder, because every system reports
    creation, removal and changed rights of an entry there. If that folder does not exist yet,
    the watch sits on the nearest existing folder above it and moves down as folders appear.
    Moving the watch and calling back happen on a thread of their own, never inside the
    callback of the file system observer.
    """

    def __init__(self, root: Path, on_event: Callable[[], None]) -> None:
        self._root = root
        self._on_event = on_event
        self._observer = Observer()
        self._watched: Path | None = None
        self._signal = threading.Event()
        self._stopping = False
        self._worker = threading.Thread(target=self._work, daemon=True)

    def start(self) -> None:
        self._observer.start()
        self._retarget()
        self._worker.start()

    def stop(self) -> None:
        self._stopping = True
        self._signal.set()
        self._worker.join()
        self._observer.stop()
        self._observer.join()

    def _retarget(self) -> None:
        target = _nearest_existing(self._root.parent)
        if target == self._watched:
            return
        self._observer.unschedule_all()
        self._observer.schedule(_Notify(self._signal), str(target), recursive=False)
        self._watched = target

    def _work(self) -> None:
        while True:
            self._signal.wait()
            self._signal.clear()
            if self._stopping:
                return
            self._retarget()
            self._on_event()
