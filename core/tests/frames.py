"""Test help: read engine frames from a running `darkcad dienst`."""

import os
import queue
import struct
import subprocess
import sys
import threading
from pathlib import Path
from typing import IO

from darkcad._gen.darkbot.control.v1 import engine_feed_pb2, stream_pb2


class Service:
    """A `darkcad dienst` process whose frames a test reads one by one."""

    def __init__(self, app_data: Path, storage: Path) -> None:
        env = {**os.environ, "DARKCAD_APP_DATA": str(app_data), "DARKCAD_ABLAGE": str(storage)}
        self.process = subprocess.Popen(
            [sys.executable, "-m", "darkcad", "dienst"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=env,
        )
        self._frames: queue.Queue[engine_feed_pb2.EngineFrame] = queue.Queue()
        assert self.process.stdout is not None
        threading.Thread(target=self._read, args=(self.process.stdout,), daemon=True).start()

    def _read(self, stream: IO[bytes]) -> None:
        while prefix := stream.read(4):
            (length,) = struct.unpack(">I", prefix)
            frame = engine_feed_pb2.EngineFrame()
            frame.ParseFromString(stream.read(length))
            self._frames.put(frame)

    def next_frame(self, timeout: float = 15.0) -> engine_feed_pb2.EngineFrame:
        return self._frames.get(timeout=timeout)

    def started(self) -> engine_feed_pb2.EngineFrame:
        """Reads the hello and the first state of every topic; returns the hello."""
        hello = self.next_frame()
        for _ in hello.hello.topics:
            self.next_frame()
        # Right after its start the service reads the sign-in of the AI window and reports it.
        while not self.silent_for(1.0):
            pass
        return hello

    def next_state(self, topic: int) -> stream_pb2.StateFull:
        """The next state of one topic; states of other topics on the way are passed over."""
        while True:
            state = self.next_frame().state
            if state.topic == topic:
                return state

    def silent_for(self, seconds: float) -> bool:
        try:
            self._frames.get(timeout=seconds)
        except queue.Empty:
            return True
        return False

    def close_stdin_and_wait(self, timeout: float = 15.0) -> int:
        assert self.process.stdin is not None
        self.process.stdin.close()
        return self.process.wait(timeout=timeout)

    def kill(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
