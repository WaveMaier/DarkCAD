"""Engine frames as the gateway reads them: a 4-byte big-endian length, then one EngineFrame.

Here the picture of the core becomes the payloads of the topics. A payload that is too large
for a topic is reported as too large, never cut.
"""

import os
import struct
import time
from datetime import datetime

from darkcad._gen.darkbot.control.v1 import engine_feed_pb2, stream_pb2, topics_pb2
from darkcad._gen.darkcad.v1 import app_pb2, status_pb2
from darkcad._gen.schema import SCHEMA_ID
from darkcad.agents.claude_code import LoginState
from darkcad.domain.door import Role
from darkcad.domain.status import StorageState
from darkcad.services import clients
from darkcad.services.overview import Shown

# The largest payload of a STATE topic (ServerLimits.max_state_full_bytes).
MAX_STATE_BYTES = 262144

_STORAGE = {
    StorageState.OK: status_pb2.STORAGE_STATE_OK,
    StorageState.MISSING: status_pb2.STORAGE_STATE_MISSING,
    StorageState.UNREADABLE: status_pb2.STORAGE_STATE_UNREADABLE,
}
ROLES = {Role.CONSTRUCTOR: app_pb2.ROLE_CONSTRUCTOR, Role.CHECKER: app_pb2.ROLE_CHECKER}
_CLIENTS = {
    clients.State.NOT_INSTALLED: app_pb2.CLIENT_STATE_NOT_INSTALLED,
    clients.State.MISSING: app_pb2.CLIENT_STATE_MISSING,
    clients.State.ENTERED: app_pb2.CLIENT_STATE_ENTERED,
}


_LOGIN = {
    LoginState.SIGNED_IN.value: app_pb2.AI_LOGIN_STATE_SIGNED_IN,
    LoginState.NOT_SIGNED_IN.value: app_pb2.AI_LOGIN_STATE_NOT_SIGNED_IN,
    LoginState.NOT_SUBSCRIPTION.value: app_pb2.AI_LOGIN_STATE_NOT_SUBSCRIPTION,
    LoginState.NOT_INSTALLED.value: app_pb2.AI_LOGIN_STATE_NOT_INSTALLED,
    LoginState.UNKNOWN.value: app_pb2.AI_LOGIN_STATE_UNKNOWN,
}


def source_id() -> str:
    """Identity of this run of the reporter."""
    return f"darkcad-core-{os.getpid()}"


def _framed(frame: engine_feed_pb2.EngineFrame) -> bytes:
    body = frame.SerializeToString()
    return struct.pack(">I", len(body)) + body


def _seconds(moment: datetime | None) -> int:
    return int(moment.timestamp()) if moment is not None else 0


def payloads(shown: Shown) -> dict[int, bytes]:
    """The payload of every topic for one picture of the core, by the number of the topic."""
    link = shown.connection
    active_project, active_revision = link.active or (0, 0)
    connection = app_pb2.ConnectionState(
        freecad_connected=link.freecad_connected,
        last_check=[
            app_pb2.ConnectionStep(name=name, passed=passed, text=text)
            for name, passed, text in link.last_check
        ],
        sessions=[
            app_pb2.AiSession(
                who=session.who,
                role=ROLES[session.role],
                since_unix_s=_seconds(session.since),
                last_call_unix_s=_seconds(session.last_call),
                project=session.project or 0,
                revision=session.revision or 0,
            )
            for session in link.sessions
        ],
        active_project=active_project,
        active_revision=active_revision,
        parts=[
            app_pb2.McpPart(name=part.name, place=part.place, present=part.present)
            for part in link.parts
        ],
        bridge_address=link.bridge_address,
    )
    listed = app_pb2.ClientsState(
        clients=[
            app_pb2.AiClient(
                key=row.key,
                label=row.label,
                state=_CLIENTS[row.state],
                connected_since_unix_s=_seconds(row.connected_since),
            )
            for row in shown.clients
        ]
    )
    messages = {
        topics_pb2.TOPIC_ID_DARKCAD_STATUS: status_pb2.CoreStatus(
            core_version=shown.status.core_version,
            storage_state=_STORAGE[shown.status.storage_state],
        ),
        topics_pb2.TOPIC_ID_DARKCAD_PROJECTS: app_pb2.ProjectsState(
            version=shown.projects.version, projects=shown.projects.count
        ),
        topics_pb2.TOPIC_ID_DARKCAD_RULES: app_pb2.RulesState(version=shown.rules),
        topics_pb2.TOPIC_ID_DARKCAD_CONNECTION: connection,
        topics_pb2.TOPIC_ID_DARKCAD_CLIENTS: listed,
        topics_pb2.TOPIC_ID_DARKCAD_AI: app_pb2.AiState(
            login=_LOGIN[shown.ai.login],
            login_detail=shown.ai.login_detail,
            program_version=shown.ai.program_version,
            runs=[
                app_pb2.AiRun(chat_id=chat_id, since_unix_s=_seconds(since))
                for chat_id, since in shown.ai.runs
            ],
            chats_version=shown.ai.chats_version,
        ),
    }
    return {int(topic): message.SerializeToString() for topic, message in messages.items()}


def hello(source: str, generation: int, topics: list[int]) -> bytes:
    """The first frame of a run: who sends, which generation, which topics."""
    return _framed(
        engine_feed_pb2.EngineFrame(
            hello=engine_feed_pb2.EngineHello(
                project=topics_pb2.PROJECT_ID_DARKCAD,
                schema_id=SCHEMA_ID,
                source_id=source,
                generation=generation,
                topics=topics,  # type: ignore[arg-type]
            )
        )
    )


def state(source: str, generation: int, seq: int, topic: int, payload: bytes) -> bytes:
    """One full state of a topic, or the report that it is too large to be sent."""
    identity = {
        "topic": topic,
        "generation": generation,
        "seq": seq,
        "source_timestamp_unix_ns": time.time_ns(),
        "source_id": source,
    }
    if len(payload) > MAX_STATE_BYTES:
        too_large = engine_feed_pb2.StateTooLarge(payload_bytes=len(payload), **identity)  # type: ignore[arg-type]
        return _framed(engine_feed_pb2.EngineFrame(state_too_large=too_large))
    full = stream_pb2.StateFull(quality=stream_pb2.STATE_QUALITY_OK, payload=payload, **identity)  # type: ignore[arg-type]
    return _framed(engine_feed_pb2.EngineFrame(state=full))
