"""The state of the core, and a subscription to its changes."""

import threading
from collections.abc import Callable
from importlib.metadata import version

from darkcad.domain.status import CoreStatus
from darkcad.state.appdata import storage_root
from darkcad.store.ablage import StorageWatch, storage_state


def read_core_status() -> CoreStatus:
    """Read the current state of the core."""
    return CoreStatus(core_version=version("darkcad"), storage_state=storage_state(storage_root()))


class CoreStatusFeed:
    """Hands every new state of the core to a listener: once at start, then only on change."""

    def __init__(self, listener: Callable[[CoreStatus], None]) -> None:
        self._listener = listener
        self._lock = threading.Lock()
        self._last: CoreStatus | None = None
        root = storage_root()
        self._watch = StorageWatch(root, self._publish) if root is not None else None

    def start(self) -> None:
        # The watch runs before the first read, so no change between the two goes unseen.
        if self._watch is not None:
            self._watch.start()
        self._publish()

    def stop(self) -> None:
        if self._watch is not None:
            self._watch.stop()

    def _publish(self) -> None:
        with self._lock:
            status = read_core_status()
            if status == self._last:
                return
            self._last = status
            self._listener(status)
