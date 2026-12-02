"""The state of the core, and a subscription to its changes."""

import threading
from collections.abc import Callable
from importlib.metadata import version

from darkcad.domain.status import CoreStatus
from darkcad.state.appdata import next_generation, storage_root
from darkcad.store.ablage import StorageWatch, storage_state


class CoreStatusFeed:
    """Hands every new state of the core to a listener: once at start, then only on change."""

    def __init__(self) -> None:
        # Read once: the watch and the state always speak of the same folder.
        self._root = storage_root()
        self._version = version("darkcad")
        # Higher with every start, so a receiver tells a restarted feed from an old one.
        self.generation = next_generation()
        self._listener: Callable[[CoreStatus], None] | None = None
        self._lock = threading.Lock()
        self._last: CoreStatus | None = None
        self._watch = StorageWatch(self._root, self._publish) if self._root is not None else None

    def start(self, listener: Callable[[CoreStatus], None]) -> None:
        """Hands the current state to the listener and from then on every new one."""
        self._listener = listener
        # The watch is set up before the first read, so a change between the two is not lost.
        if self._watch is not None:
            self._watch.start()
        self._publish()

    def stop(self) -> None:
        """Ends the feed. The listener is not called any more after this returns."""
        if self._watch is not None:
            self._watch.stop()

    def _publish(self) -> None:
        with self._lock:
            status = CoreStatus(self._version, storage_state(self._root))
            if status == self._last or self._listener is None:
                return
            self._last = status
            self._listener(status)
