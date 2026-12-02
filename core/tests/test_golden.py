"""The golden bytes of the contract read the same in every language. This is Python's side."""

import json
from pathlib import Path
from typing import Any

from darkcad._gen.darkbot.control.v1 import commands_pb2, engine_feed_pb2
from darkcad._gen.darkcad.v1 import status_pb2

GOLDEN = Path(__file__).resolve().parent.parent.parent / "protocol" / "golden" / "golden.json"


def _spec(name: str) -> Any:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))[name]


def test_engine_hello() -> None:
    want = _spec("engine_hello")
    frame = engine_feed_pb2.EngineFrame()
    frame.ParseFromString(bytes.fromhex(want["bytes_hex"]))
    assert frame.WhichOneof("msg") == "hello"
    assert frame.hello.project == want["project"]
    assert frame.hello.schema_id == want["schema_id"]
    assert frame.hello.source_id == want["source_id"]
    assert frame.hello.generation == int(want["generation"])
    assert list(frame.hello.topics) == want["topics"]


def test_core_status() -> None:
    want = _spec("core_status")
    status = status_pb2.CoreStatus()
    status.ParseFromString(bytes.fromhex(want["bytes_hex"]))
    assert status.core_version == want["core_version"]
    assert status.storage_state == want["storage_state"]


def test_state_full() -> None:
    want = _spec("state_full")
    frame = engine_feed_pb2.EngineFrame()
    frame.ParseFromString(bytes.fromhex(want["bytes_hex"]))
    assert frame.WhichOneof("msg") == "state"
    assert frame.state.topic == want["topic"]
    assert frame.state.generation == int(want["generation"])
    assert frame.state.seq == int(want["seq"])
    assert frame.state.source_timestamp_unix_ns == int(want["source_timestamp_unix_ns"])
    assert frame.state.quality == want["quality"]
    assert frame.state.source_id == want["source_id"]
    assert frame.state.payload.hex() == _spec(want["payload"])["bytes_hex"]


def test_command_request() -> None:
    want = _spec("command_request")
    request = commands_pb2.CommandRequest()
    request.ParseFromString(bytes.fromhex(want["bytes_hex"]))
    assert request.project == want["project"]
    assert request.request_id == want["request_id"]
    assert request.action == want["action"]
    assert request.resource_id == want["resource_id"]
    assert request.expected.content_version == want["expected_content_version"]
    assert request.params.hex() == want["params_hex"]
    assert request.issued_at_unix_ns == int(want["issued_at_unix_ns"])
