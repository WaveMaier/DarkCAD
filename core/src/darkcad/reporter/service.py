"""The background service: pushes every new state to its parent and ends with it.

The parent (the gateway inside the app) starts this process, reads frames from its standard
output and keeps its standard input open. A closed standard input means the parent is gone.
"""

import os
import threading
import traceback
from typing import BinaryIO

from darkcad.reporter import frames
from darkcad.services.chat_runs import Runner
from darkcad.services.overview import Feed, Shown

# The exit code of a service that ends because one of its threads has failed.
THREAD_FAILED = 1


class _Sender:
    """Sends the hello, then of every picture only the topics whose payload has changed."""

    def __init__(self, out: BinaryIO, generation: int) -> None:
        self._out = out
        self._lock = threading.Lock()
        self._source = frames.source_id()
        self._generation = generation
        self._seq = 0
        self._sent: dict[int, bytes] = {}

    def _write(self, data: bytes) -> None:
        self._out.write(data)
        self._out.flush()

    def send(self, shown: Shown) -> None:
        with self._lock:
            payloads = frames.payloads(shown)
            if not self._sent:
                self._write(frames.hello(self._source, self._generation, sorted(payloads)))
            for topic, payload in sorted(payloads.items()):
                if self._sent.get(topic) == payload:
                    continue
                self._seq += 1
                self._sent[topic] = payload
                frame = frames.state(self._source, self._generation, self._seq, topic, payload)
                self._write(frame)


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
    runner = Runner()
    feed = Feed(on_change=runner.look)
    runner.start()
    feed.start(_Sender(stdout, feed.generation).send)
    try:
        while stdin.read(4096):
            pass
    finally:
        feed.stop()
        runner.stop()
    return 0
