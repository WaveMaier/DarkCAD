"""Engine frames as the gateway reads them: a 4-byte big-endian length, then one EngineFrame."""

import os
import struct
import time

from darkcad._gen.darkbot.control.v1 import engine_feed_pb2, stream_pb2, topics_pb2
from darkcad._gen.darkcad.v1 import status_pb2
from darkcad._gen.schema import SCHEMA_ID
from darkcad.domain.status import CoreStatus, StorageState

_STORAGE = {
    StorageState.OK: status_pb2.STORAGE_STATE_OK,
    StorageState.MISSING: status_pb2.STORAGE_STATE_MISSING,
    StorageState.UNREADABLE: status_pb2.STORAGE_STATE_UNREADABLE,
}


def source_id() -> str:
    """Identity of this run of the reporter."""
    return f"darkcad-core-{os.getpid()}"


def _framed(frame: engine_feed_pb2.EngineFrame) -> bytes:
    body = frame.SerializeToString()
    return struct.pack(">I", len(body)) + body


def hello(source: str, generation: int) -> bytes:
    """The first frame of a run: who sends, which generation, which topics."""
    return _framed(
        engine_feed_pb2.EngineFrame(
            hello=engine_feed_pb2.EngineHello(
                project=topics_pb2.PROJECT_ID_DARKCAD,
                schema_id=SCHEMA_ID,
                source_id=source,
                generation=generation,
                topics=[topics_pb2.TOPIC_ID_DARKCAD_STATUS],
            )
        )
    )


def core_status(source: str, generation: int, seq: int, status: CoreStatus) -> bytes:
    """One full state of the topic darkcad.status."""
    payload = status_pb2.CoreStatus(
        core_version=status.core_version, storage_state=_STORAGE[status.storage_state]
    )
    return _framed(
        engine_feed_pb2.EngineFrame(
            state=stream_pb2.StateFull(
                topic=topics_pb2.TOPIC_ID_DARKCAD_STATUS,
                generation=generation,
                seq=seq,
                source_timestamp_unix_ns=time.time_ns(),
                quality=stream_pb2.STATE_QUALITY_OK,
                source_id=source,
                payload=payload.SerializeToString(),
            )
        )
    )
