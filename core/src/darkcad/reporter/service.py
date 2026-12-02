"""The background service: pushes every new state to its parent and ends with it.

The parent (the gateway inside the app) starts this process, reads frames from its standard
output and keeps its standard input open. A closed standard input means the parent is gone.
"""

import os
import threading
import traceback
from typing import BinaryIO

from darkcad.domain.status import CoreStatus
from darkcad.reporter import frames
from darkcad.services.status import CoreStatusFeed

# The exit code of a service that ends because one of its threads has failed.
THREAD_FAILED = 1


class _Sender:
    def __init__(self, out: BinaryIO, generation: int) -> None:
        self._out = out
        self._lock = threading.Lock()
        self._source = frames.source_id()
        self._generation = generation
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


def _end_the_service(failure: threading.ExceptHookArgs) -> None:
    """A thread has failed: the service ends at once, visibly.

    Otherwise it would stay there, look healthy and report nothing any more. So the parent sees
    it end, starts it again and, if that keeps happening, tells the user why.
    """
    traceback.print_exception(failure.exc_type, failure.exc_value, failure.exc_traceback)
    os._exit(THREAD_FAILED)


def run(stdin: BinaryIO, stdout: BinaryIO) -> int:
    """Send the hello and the current state, then every change, until the parent closes stdin."""
    threading.excepthook = _end_the_service
    feed = CoreStatusFeed()
    sender = _Sender(stdout, feed.generation)
    sender.hello()
    feed.start(sender.core_status)
    try:
        while stdin.read(4096):
            pass
    finally:
        feed.stop()
    return 0
