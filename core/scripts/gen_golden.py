"""Write the golden byte files of the contract from protocol/golden/golden.json.

  uv run python scripts/gen_golden.py

Every language reads these files in its tests and must find the values of golden.json in them.
"""

import json
from pathlib import Path

from darkcad._gen.darkbot.control.v1 import commands_pb2, engine_feed_pb2, stream_pb2
from darkcad._gen.darkcad.v1 import status_pb2

GOLDEN = Path(__file__).resolve().parent.parent.parent / "protocol" / "golden"


def main() -> None:
    spec = json.loads((GOLDEN / "golden.json").read_text(encoding="utf-8"))

    hello = spec["engine_hello.bin"]["hello"]
    (GOLDEN / "engine_hello.bin").write_bytes(
        engine_feed_pb2.EngineFrame(hello=engine_feed_pb2.EngineHello(**hello)).SerializeToString()
    )

    state = dict(spec["state_full_core_status.bin"]["state"])
    payload = dict(state.pop("payload"))
    payload.pop("message")
    state["payload"] = status_pb2.CoreStatus(**payload).SerializeToString()
    (GOLDEN / "state_full_core_status.bin").write_bytes(
        engine_feed_pb2.EngineFrame(state=stream_pb2.StateFull(**state)).SerializeToString()
    )

    command = spec["command_request.bin"]
    (GOLDEN / "command_request.bin").write_bytes(
        commands_pb2.CommandRequest(
            project=command["project"],
            request_id=command["request_id"],
            action=command["action"],
            resource_id=command["resource_id"],
            expected=commands_pb2.ExpectedVersion(
                content_version=command["expected_content_version"]
            ),
            params=bytes.fromhex(command["params_hex"]),
            issued_at_unix_ns=command["issued_at_unix_ns"],
        ).SerializeToString()
    )


if __name__ == "__main__":
    main()
