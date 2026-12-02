"""The storage folder (Ablage): whether it is reachable, and a watch on that."""

import os
import threading
from collections.abc import Callable, Iterable
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from darkcad.domain.status import StorageState


def storage_state(root: Path | None) -> StorageState:
    """Tell whether the storage folder is there and readable."""
    if root is None:
        return StorageState.MISSING
    try:
        with os.scandir(root):
            return StorageState.OK
    except FileNotFoundError:
        return StorageState.MISSING
    except OSError:
        # There, but not to be read: no rights on it or on a folder above it, or no folder.
        return StorageState.UNREADABLE


class _Notify(FileSystemEventHandler):
    def __init__(self, signal: threading.Event) -> None:
        self._signal = signal

    def on_any_event(self, _event: FileSystemEvent) -> None:
        self._signal.set()


class _NotifyOutside(FileSystemEventHandler):
    """Signals every event that is not inside one of the folders to leave out."""

    def __init__(self, signal: threading.Event, leave_out: tuple[str, ...]) -> None:
        self._signal = signal
        self._leave_out = leave_out

    def on_any_event(self, event: FileSystemEvent) -> None:
        if not os.fsdecode(event.src_path).startswith(self._leave_out):
            self._signal.set()


class ChangeWatch:
    """Calls back after something below one of its folders has changed.

    Changes that follow each other closely are reported once: a command writes several files,
    and one look at the result is enough. Nothing is asked for on a timer.
    """

    # Seconds without a further change after which a change is reported, and the longest time
    # a row of changes is waited out.
    _QUIET, _LONGEST = 0.15, 2.0

    def __init__(self, on_change: Callable[[], None]) -> None:
        self._on_change = on_change
        self._observer = Observer()
        self._signal = threading.Event()
        self._stopping = False
        self._worker = threading.Thread(target=self._work, daemon=True)

    def start(self) -> None:
        self._observer.start()
        self._worker.start()

    def stop(self) -> None:
        """Stops watching and returns when no callback runs any more."""
        self._stopping = True
        self._signal.set()
        self._worker.join()
        self._observer.stop()
        self._observer.join()

    def watch(self, folders: Iterable[Path], leave_out: Iterable[Path] = ()) -> None:
        """Watches these folders with all below them, instead of what was watched before.

        A folder that does not exist is skipped: whoever sees it appear calls this again.
        """
        self._observer.unschedule_all()
        skipped = tuple(f"{folder}{os.sep}" for folder in leave_out)
        for folder in folders:
            if not os.path.isdir(folder):  # noqa: PTH112
                continue
            try:
                handler = _NotifyOutside(self._signal, skipped)
                self._observer.schedule(handler, str(folder), recursive=True)
            except OSError:
                continue

    def _work(self) -> None:
        while True:
            self._signal.wait()
            waited = 0.0
            while waited < self._LONGEST:
                self._signal.clear()
                if not self._signal.wait(self._QUIET):
                    break
                waited += self._QUIET
            if self._stopping:
                return
            self._on_change()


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
        self._signal = threading.Event()
        self._stopping = False
        self._worker = threading.Thread(target=self._work, daemon=True)

    def start(self) -> None:
        """Starts watching. From here on every change calls back."""
        self._observer.start()
        self._retarget()
        self._worker.start()

    def stop(self) -> None:
        """Stops watching and returns when no callback runs any more."""
        self._stopping = True
        self._signal.set()
        self._worker.join()
        self._observer.stop()
        self._observer.join()

    def _retarget(self) -> None:
        # The watch is set anew every time, also on the same folder: a folder that was removed
        # and created again has the same path, but the old watch on it has ended.
        self._observer.unschedule_all()
        above = self._root.parent
        for folder in (above, *above.parents):
            # os.path.isdir, unlike Path.is_dir, says no instead of raising where rights are
            # missing.
            if not os.path.isdir(folder):  # noqa: PTH112
                continue
            try:
                self._observer.schedule(_Notify(self._signal), str(folder), recursive=False)
            except OSError:
                # Removed this very moment, or not to be read. The folder above reports when
                # it comes back.
                continue
            return
        raise OSError(f"no folder above {self._root} can be watched")

    def _work(self) -> None:
        while True:
            self._signal.wait()
            self._signal.clear()
            if self._stopping:
                return
            self._retarget()
            self._on_event()
