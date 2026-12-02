"""Fill in the golden bytes of the contract in protocol/golden/golden.json.

  uv run python scripts/gen_golden.py

golden.json names fixed values per message and holds the encoded message as hex in bytes_hex.
Every language decodes those bytes in its tests and must find the named values. 64-bit values
stand as strings, because JSON numbers lose precision in JavaScript.
"""

import json
from pathlib import Path

from darkcad._gen.darkbot.control.v1 import commands_pb2, engine_feed_pb2, stream_pb2
from darkcad._gen.darkcad.v1 import status_pb2

GOLDEN = Path(__file__).resolve().parent.parent.parent / "protocol" / "golden" / "golden.json"


def main() -> None:
    spec = json.loads(GOLDEN.read_text(encoding="utf-8"))

    hello = spec["engine_hello"]
    hello["bytes_hex"] = (
        engine_feed_pb2.EngineFrame(
            hello=engine_feed_pb2.EngineHello(
                project=hello["project"],
                schema_id=hello["schema_id"],
                source_id=hello["source_id"],
                generation=int(hello["generation"]),
                topics=hello["topics"],
            )
        )
        .SerializeToString()
        .hex()
    )

    status = spec["core_status"]
    payload = status_pb2.CoreStatus(
        core_version=status["core_version"], storage_state=status["storage_state"]
    ).SerializeToString()
    status["bytes_hex"] = payload.hex()

    state = spec["state_full"]
    state["bytes_hex"] = (
        engine_feed_pb2.EngineFrame(
            state=stream_pb2.StateFull(
                topic=state["topic"],
                generation=int(state["generation"]),
                seq=int(state["seq"]),
                source_timestamp_unix_ns=int(state["source_timestamp_unix_ns"]),
                quality=state["quality"],
                source_id=state["source_id"],
                payload=payload,
            )
        )
        .SerializeToString()
        .hex()
    )

    command = spec["command_request"]
    command["bytes_hex"] = (
        commands_pb2.CommandRequest(
            project=command["project"],
            request_id=command["request_id"],
            action=command["action"],
            resource_id=command["resource_id"],
            expected=commands_pb2.ExpectedVersion(
                content_version=command["expected_content_version"]
            ),
            params=bytes.fromhex(command["params_hex"]),
            issued_at_unix_ns=int(command["issued_at_unix_ns"]),
        )
        .SerializeToString()
        .hex()
    )

    text = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
    GOLDEN.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
