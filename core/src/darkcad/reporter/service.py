"""The background service: pushes every new state to its parent and ends with it.

The parent (the gateway inside the app) starts this process, reads frames from its standard
output and keeps its standard input open. A closed standard input means the parent is gone.
"""

import threading
from typing import BinaryIO

from darkcad.domain.status import CoreStatus
from darkcad.reporter import frames
from darkcad.services.status import CoreStatusFeed
from darkcad.state.appdata import next_generation


class _Sender:
    def __init__(self, out: BinaryIO) -> None:
        self._out = out
        self._lock = threading.Lock()
        self._source = frames.source_id()
        self._generation = next_generation()
        self._seq = 0

    def _write(self, data: bytes) -> None:
        self._out.write(data)
        self._out.flush()

    def hello(self) -> None:
        with self._lock:
            self._write(frames.hello(self._source, self._generation))

    def core_status(self, status: CoreStatus) -> None:
        with self._lock:
            self._seq += 1
            self._write(frames.core_status(self._source, self._generation, self._seq, status))


def run(stdin: BinaryIO, stdout: BinaryIO) -> int:
    """Send the hello and the current state, then every change, until the parent closes stdin."""
    sender = _Sender(stdout)
    sender.hello()
    feed = CoreStatusFeed(sender.core_status)
    feed.start()
    try:
        while stdin.read(4096):
            pass
    finally:
        feed.stop()
    return 0
