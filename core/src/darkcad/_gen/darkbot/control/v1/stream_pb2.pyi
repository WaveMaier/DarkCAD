from darkcad._gen.darkbot.control.v1 import topics_pb2 as _topics_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class WelcomeStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    WELCOME_STATUS_UNSPECIFIED: _ClassVar[WelcomeStatus]
    WELCOME_STATUS_ACCEPTED: _ClassVar[WelcomeStatus]
    WELCOME_STATUS_REJECTED_MAJOR: _ClassVar[WelcomeStatus]
    WELCOME_STATUS_REJECTED_SCHEMA: _ClassVar[WelcomeStatus]
    WELCOME_STATUS_REJECTED_AUTH: _ClassVar[WelcomeStatus]

class StartPolicy(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    START_POLICY_UNSPECIFIED: _ClassVar[StartPolicy]
    START_POLICY_LIVE_FROM_BOUNDARY: _ClassVar[StartPolicy]
    START_POLICY_CATCHUP_FROM_AUTHORIZED_START: _ClassVar[StartPolicy]

class AckStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ACK_STATUS_UNSPECIFIED: _ClassVar[AckStatus]
    ACK_STATUS_ACCEPTED: _ClassVar[AckStatus]
    ACK_STATUS_REJECTED: _ClassVar[AckStatus]
    ACK_STATUS_RESET_REQUIRED: _ClassVar[AckStatus]

class AckReason(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ACK_REASON_UNSPECIFIED: _ClassVar[AckReason]
    ACK_REASON_UNKNOWN_TOPIC: _ClassVar[AckReason]
    ACK_REASON_FORBIDDEN_TOPIC: _ClassVar[AckReason]
    ACK_REASON_TOPIC_UNAVAILABLE: _ClassVar[AckReason]
    ACK_REASON_INVALID_CURSOR_FOR_STATE: _ClassVar[AckReason]
    ACK_REASON_MISSING_START_POLICY: _ClassVar[AckReason]
    ACK_REASON_EPOCH_UNKNOWN: _ClassVar[AckReason]
    ACK_REASON_CURSOR_BEFORE_RETENTION: _ClassVar[AckReason]
    ACK_REASON_JOURNAL_ROLLOVER: _ClassVar[AckReason]
    ACK_REASON_ALREADY_SUBSCRIBED: _ClassVar[AckReason]
    ACK_REASON_NOT_SUBSCRIBED: _ClassVar[AckReason]

class StateQuality(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    STATE_QUALITY_UNSPECIFIED: _ClassVar[StateQuality]
    STATE_QUALITY_OK: _ClassVar[StateQuality]
    STATE_QUALITY_STALE: _ClassVar[StateQuality]
    STATE_QUALITY_SOURCE_DETACHED: _ClassVar[StateQuality]
    STATE_QUALITY_NOT_CONNECTED: _ClassVar[StateQuality]
    STATE_QUALITY_UNKNOWN: _ClassVar[StateQuality]

class CatchupQuality(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    CATCHUP_QUALITY_UNSPECIFIED: _ClassVar[CatchupQuality]
    CATCHUP_QUALITY_COMPLETE: _ClassVar[CatchupQuality]
    CATCHUP_QUALITY_INCOMPLETE: _ClassVar[CatchupQuality]

class CatchupReason(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    CATCHUP_REASON_UNSPECIFIED: _ClassVar[CatchupReason]
    CATCHUP_REASON_NONE: _ClassVar[CatchupReason]
    CATCHUP_REASON_SOURCE_INCOMPLETE: _ClassVar[CatchupReason]
    CATCHUP_REASON_CATCHUP_LIMIT: _ClassVar[CatchupReason]
    CATCHUP_REASON_EPOCH_ROLLOVER: _ClassVar[CatchupReason]
    CATCHUP_REASON_PRUNED: _ClassVar[CatchupReason]
    CATCHUP_REASON_UPSTREAM_DETACHED: _ClassVar[CatchupReason]
    CATCHUP_REASON_BUFFER_OVERFLOW: _ClassVar[CatchupReason]

class EvidenceScope(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    EVIDENCE_SCOPE_UNSPECIFIED: _ClassVar[EvidenceScope]
    EVIDENCE_SCOPE_LIVE_ONLY: _ClassVar[EvidenceScope]
    EVIDENCE_SCOPE_ARCHIVE: _ClassVar[EvidenceScope]
    EVIDENCE_SCOPE_ARCHIVE_PARTIAL: _ClassVar[EvidenceScope]

class ErrorCode(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ERROR_CODE_UNSPECIFIED: _ClassVar[ErrorCode]
    ERROR_CODE_PROTOCOL_VIOLATION: _ClassVar[ErrorCode]
    ERROR_CODE_AUTH_REQUIRED: _ClassVar[ErrorCode]
    ERROR_CODE_SESSION_EXPIRED: _ClassVar[ErrorCode]
    ERROR_CODE_INTERNAL: _ClassVar[ErrorCode]
    ERROR_CODE_SCHEMA_INVALID: _ClassVar[ErrorCode]
    ERROR_CODE_FRAME_TOO_LARGE: _ClassVar[ErrorCode]
    ERROR_CODE_TOPIC_UNAVAILABLE: _ClassVar[ErrorCode]
    ERROR_CODE_EVENT_OVERFLOW: _ClassVar[ErrorCode]
    ERROR_CODE_CATCHUP_LIMIT: _ClassVar[ErrorCode]
    ERROR_CODE_SOURCE_INCOMPLETE: _ClassVar[ErrorCode]
    ERROR_CODE_SOURCE_DETACHED: _ClassVar[ErrorCode]
WELCOME_STATUS_UNSPECIFIED: WelcomeStatus
WELCOME_STATUS_ACCEPTED: WelcomeStatus
WELCOME_STATUS_REJECTED_MAJOR: WelcomeStatus
WELCOME_STATUS_REJECTED_SCHEMA: WelcomeStatus
WELCOME_STATUS_REJECTED_AUTH: WelcomeStatus
START_POLICY_UNSPECIFIED: StartPolicy
START_POLICY_LIVE_FROM_BOUNDARY: StartPolicy
START_POLICY_CATCHUP_FROM_AUTHORIZED_START: StartPolicy
ACK_STATUS_UNSPECIFIED: AckStatus
ACK_STATUS_ACCEPTED: AckStatus
ACK_STATUS_REJECTED: AckStatus
ACK_STATUS_RESET_REQUIRED: AckStatus
ACK_REASON_UNSPECIFIED: AckReason
ACK_REASON_UNKNOWN_TOPIC: AckReason
ACK_REASON_FORBIDDEN_TOPIC: AckReason
ACK_REASON_TOPIC_UNAVAILABLE: AckReason
ACK_REASON_INVALID_CURSOR_FOR_STATE: AckReason
ACK_REASON_MISSING_START_POLICY: AckReason
ACK_REASON_EPOCH_UNKNOWN: AckReason
ACK_REASON_CURSOR_BEFORE_RETENTION: AckReason
ACK_REASON_JOURNAL_ROLLOVER: AckReason
ACK_REASON_ALREADY_SUBSCRIBED: AckReason
ACK_REASON_NOT_SUBSCRIBED: AckReason
STATE_QUALITY_UNSPECIFIED: StateQuality
STATE_QUALITY_OK: StateQuality
STATE_QUALITY_STALE: StateQuality
STATE_QUALITY_SOURCE_DETACHED: StateQuality
STATE_QUALITY_NOT_CONNECTED: StateQuality
STATE_QUALITY_UNKNOWN: StateQuality
CATCHUP_QUALITY_UNSPECIFIED: CatchupQuality
CATCHUP_QUALITY_COMPLETE: CatchupQuality
CATCHUP_QUALITY_INCOMPLETE: CatchupQuality
CATCHUP_REASON_UNSPECIFIED: CatchupReason
CATCHUP_REASON_NONE: CatchupReason
CATCHUP_REASON_SOURCE_INCOMPLETE: CatchupReason
CATCHUP_REASON_CATCHUP_LIMIT: CatchupReason
CATCHUP_REASON_EPOCH_ROLLOVER: CatchupReason
CATCHUP_REASON_PRUNED: CatchupReason
CATCHUP_REASON_UPSTREAM_DETACHED: CatchupReason
CATCHUP_REASON_BUFFER_OVERFLOW: CatchupReason
EVIDENCE_SCOPE_UNSPECIFIED: EvidenceScope
EVIDENCE_SCOPE_LIVE_ONLY: EvidenceScope
EVIDENCE_SCOPE_ARCHIVE: EvidenceScope
EVIDENCE_SCOPE_ARCHIVE_PARTIAL: EvidenceScope
ERROR_CODE_UNSPECIFIED: ErrorCode
ERROR_CODE_PROTOCOL_VIOLATION: ErrorCode
ERROR_CODE_AUTH_REQUIRED: ErrorCode
ERROR_CODE_SESSION_EXPIRED: ErrorCode
ERROR_CODE_INTERNAL: ErrorCode
ERROR_CODE_SCHEMA_INVALID: ErrorCode
ERROR_CODE_FRAME_TOO_LARGE: ErrorCode
ERROR_CODE_TOPIC_UNAVAILABLE: ErrorCode
ERROR_CODE_EVENT_OVERFLOW: ErrorCode
ERROR_CODE_CATCHUP_LIMIT: ErrorCode
ERROR_CODE_SOURCE_INCOMPLETE: ErrorCode
ERROR_CODE_SOURCE_DETACHED: ErrorCode

class ClientCapabilities(_message.Message):
    __slots__ = ("max_state_full_bytes", "accepts_state_part")
    MAX_STATE_FULL_BYTES_FIELD_NUMBER: _ClassVar[int]
    ACCEPTS_STATE_PART_FIELD_NUMBER: _ClassVar[int]
    max_state_full_bytes: int
    accepts_state_part: bool
    def __init__(self, max_state_full_bytes: _Optional[int] = ..., accepts_state_part: _Optional[bool] = ...) -> None: ...

class Hello(_message.Message):
    __slots__ = ("protocol_major", "protocol_minor", "schema_id", "capabilities")
    PROTOCOL_MAJOR_FIELD_NUMBER: _ClassVar[int]
    PROTOCOL_MINOR_FIELD_NUMBER: _ClassVar[int]
    SCHEMA_ID_FIELD_NUMBER: _ClassVar[int]
    CAPABILITIES_FIELD_NUMBER: _ClassVar[int]
    protocol_major: int
    protocol_minor: int
    schema_id: str
    capabilities: ClientCapabilities
    def __init__(self, protocol_major: _Optional[int] = ..., protocol_minor: _Optional[int] = ..., schema_id: _Optional[str] = ..., capabilities: _Optional[_Union[ClientCapabilities, _Mapping]] = ...) -> None: ...

class ServerLimits(_message.Message):
    __slots__ = ("max_state_full_bytes", "heartbeat_interval_ms", "stale_after_missed_heartbeats", "unsubscribe_grace_ms", "max_catchup_retries")
    MAX_STATE_FULL_BYTES_FIELD_NUMBER: _ClassVar[int]
    HEARTBEAT_INTERVAL_MS_FIELD_NUMBER: _ClassVar[int]
    STALE_AFTER_MISSED_HEARTBEATS_FIELD_NUMBER: _ClassVar[int]
    UNSUBSCRIBE_GRACE_MS_FIELD_NUMBER: _ClassVar[int]
    MAX_CATCHUP_RETRIES_FIELD_NUMBER: _ClassVar[int]
    max_state_full_bytes: int
    heartbeat_interval_ms: int
    stale_after_missed_heartbeats: int
    unsubscribe_grace_ms: int
    max_catchup_retries: int
    def __init__(self, max_state_full_bytes: _Optional[int] = ..., heartbeat_interval_ms: _Optional[int] = ..., stale_after_missed_heartbeats: _Optional[int] = ..., unsubscribe_grace_ms: _Optional[int] = ..., max_catchup_retries: _Optional[int] = ...) -> None: ...

class Welcome(_message.Message):
    __slots__ = ("status", "protocol_major", "protocol_minor", "schema_id", "connection_id", "server_time_unix_ns", "limits", "topics", "reject_reason")
    STATUS_FIELD_NUMBER: _ClassVar[int]
    PROTOCOL_MAJOR_FIELD_NUMBER: _ClassVar[int]
    PROTOCOL_MINOR_FIELD_NUMBER: _ClassVar[int]
    SCHEMA_ID_FIELD_NUMBER: _ClassVar[int]
    CONNECTION_ID_FIELD_NUMBER: _ClassVar[int]
    SERVER_TIME_UNIX_NS_FIELD_NUMBER: _ClassVar[int]
    LIMITS_FIELD_NUMBER: _ClassVar[int]
    TOPICS_FIELD_NUMBER: _ClassVar[int]
    REJECT_REASON_FIELD_NUMBER: _ClassVar[int]
    status: WelcomeStatus
    protocol_major: int
    protocol_minor: int
    schema_id: str
    connection_id: str
    server_time_unix_ns: int
    limits: ServerLimits
    topics: _containers.RepeatedCompositeFieldContainer[_topics_pb2.TopicDescriptor]
    reject_reason: str
    def __init__(self, status: _Optional[_Union[WelcomeStatus, str]] = ..., protocol_major: _Optional[int] = ..., protocol_minor: _Optional[int] = ..., schema_id: _Optional[str] = ..., connection_id: _Optional[str] = ..., server_time_unix_ns: _Optional[int] = ..., limits: _Optional[_Union[ServerLimits, _Mapping]] = ..., topics: _Optional[_Iterable[_Union[_topics_pb2.TopicDescriptor, _Mapping]]] = ..., reject_reason: _Optional[str] = ...) -> None: ...

class EventCursor(_message.Message):
    __slots__ = ("journal_epoch", "durable_cursor")
    JOURNAL_EPOCH_FIELD_NUMBER: _ClassVar[int]
    DURABLE_CURSOR_FIELD_NUMBER: _ClassVar[int]
    journal_epoch: str
    durable_cursor: int
    def __init__(self, journal_epoch: _Optional[str] = ..., durable_cursor: _Optional[int] = ...) -> None: ...

class Subscribe(_message.Message):
    __slots__ = ("request_id", "topic", "cursor", "start_policy")
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    CURSOR_FIELD_NUMBER: _ClassVar[int]
    START_POLICY_FIELD_NUMBER: _ClassVar[int]
    request_id: int
    topic: _topics_pb2.TopicId
    cursor: EventCursor
    start_policy: StartPolicy
    def __init__(self, request_id: _Optional[int] = ..., topic: _Optional[_Union[_topics_pb2.TopicId, str]] = ..., cursor: _Optional[_Union[EventCursor, _Mapping]] = ..., start_policy: _Optional[_Union[StartPolicy, str]] = ...) -> None: ...

class Unsubscribe(_message.Message):
    __slots__ = ("request_id", "topic")
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    request_id: int
    topic: _topics_pb2.TopicId
    def __init__(self, request_id: _Optional[int] = ..., topic: _Optional[_Union[_topics_pb2.TopicId, str]] = ...) -> None: ...

class Pong(_message.Message):
    __slots__ = ("heartbeat_id",)
    HEARTBEAT_ID_FIELD_NUMBER: _ClassVar[int]
    heartbeat_id: int
    def __init__(self, heartbeat_id: _Optional[int] = ...) -> None: ...

class ControlAck(_message.Message):
    __slots__ = ("request_id", "topic", "status", "reason", "detail")
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    STATUS_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    DETAIL_FIELD_NUMBER: _ClassVar[int]
    request_id: int
    topic: _topics_pb2.TopicId
    status: AckStatus
    reason: AckReason
    detail: str
    def __init__(self, request_id: _Optional[int] = ..., topic: _Optional[_Union[_topics_pb2.TopicId, str]] = ..., status: _Optional[_Union[AckStatus, str]] = ..., reason: _Optional[_Union[AckReason, str]] = ..., detail: _Optional[str] = ...) -> None: ...

class StateFull(_message.Message):
    __slots__ = ("topic", "generation", "seq", "source_timestamp_unix_ns", "quality", "source_id", "payload")
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    GENERATION_FIELD_NUMBER: _ClassVar[int]
    SEQ_FIELD_NUMBER: _ClassVar[int]
    SOURCE_TIMESTAMP_UNIX_NS_FIELD_NUMBER: _ClassVar[int]
    QUALITY_FIELD_NUMBER: _ClassVar[int]
    SOURCE_ID_FIELD_NUMBER: _ClassVar[int]
    PAYLOAD_FIELD_NUMBER: _ClassVar[int]
    topic: _topics_pb2.TopicId
    generation: int
    seq: int
    source_timestamp_unix_ns: int
    quality: StateQuality
    source_id: str
    payload: bytes
    def __init__(self, topic: _Optional[_Union[_topics_pb2.TopicId, str]] = ..., generation: _Optional[int] = ..., seq: _Optional[int] = ..., source_timestamp_unix_ns: _Optional[int] = ..., quality: _Optional[_Union[StateQuality, str]] = ..., source_id: _Optional[str] = ..., payload: _Optional[bytes] = ...) -> None: ...

class Event(_message.Message):
    __slots__ = ("topic", "cursor", "event_id", "source_id", "committed_at_unix_ns", "evidence_ref", "payload")
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    CURSOR_FIELD_NUMBER: _ClassVar[int]
    EVENT_ID_FIELD_NUMBER: _ClassVar[int]
    SOURCE_ID_FIELD_NUMBER: _ClassVar[int]
    COMMITTED_AT_UNIX_NS_FIELD_NUMBER: _ClassVar[int]
    EVIDENCE_REF_FIELD_NUMBER: _ClassVar[int]
    PAYLOAD_FIELD_NUMBER: _ClassVar[int]
    topic: _topics_pb2.TopicId
    cursor: EventCursor
    event_id: str
    source_id: str
    committed_at_unix_ns: int
    evidence_ref: str
    payload: bytes
    def __init__(self, topic: _Optional[_Union[_topics_pb2.TopicId, str]] = ..., cursor: _Optional[_Union[EventCursor, _Mapping]] = ..., event_id: _Optional[str] = ..., source_id: _Optional[str] = ..., committed_at_unix_ns: _Optional[int] = ..., evidence_ref: _Optional[str] = ..., payload: _Optional[bytes] = ...) -> None: ...

class CatchupComplete(_message.Message):
    __slots__ = ("topic", "through", "quality", "reason", "evidence_scope", "last_proven")
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    THROUGH_FIELD_NUMBER: _ClassVar[int]
    QUALITY_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    EVIDENCE_SCOPE_FIELD_NUMBER: _ClassVar[int]
    LAST_PROVEN_FIELD_NUMBER: _ClassVar[int]
    topic: _topics_pb2.TopicId
    through: EventCursor
    quality: CatchupQuality
    reason: CatchupReason
    evidence_scope: EvidenceScope
    last_proven: EventCursor
    def __init__(self, topic: _Optional[_Union[_topics_pb2.TopicId, str]] = ..., through: _Optional[_Union[EventCursor, _Mapping]] = ..., quality: _Optional[_Union[CatchupQuality, str]] = ..., reason: _Optional[_Union[CatchupReason, str]] = ..., evidence_scope: _Optional[_Union[EvidenceScope, str]] = ..., last_proven: _Optional[_Union[EventCursor, _Mapping]] = ...) -> None: ...

class StateWatermark(_message.Message):
    __slots__ = ("topic", "generation", "highest_seq_sent")
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    GENERATION_FIELD_NUMBER: _ClassVar[int]
    HIGHEST_SEQ_SENT_FIELD_NUMBER: _ClassVar[int]
    topic: _topics_pb2.TopicId
    generation: int
    highest_seq_sent: int
    def __init__(self, topic: _Optional[_Union[_topics_pb2.TopicId, str]] = ..., generation: _Optional[int] = ..., highest_seq_sent: _Optional[int] = ...) -> None: ...

class Heartbeat(_message.Message):
    __slots__ = ("heartbeat_id", "server_time_unix_ns", "state_watermarks")
    HEARTBEAT_ID_FIELD_NUMBER: _ClassVar[int]
    SERVER_TIME_UNIX_NS_FIELD_NUMBER: _ClassVar[int]
    STATE_WATERMARKS_FIELD_NUMBER: _ClassVar[int]
    heartbeat_id: int
    server_time_unix_ns: int
    state_watermarks: _containers.RepeatedCompositeFieldContainer[StateWatermark]
    def __init__(self, heartbeat_id: _Optional[int] = ..., server_time_unix_ns: _Optional[int] = ..., state_watermarks: _Optional[_Iterable[_Union[StateWatermark, _Mapping]]] = ...) -> None: ...

class Error(_message.Message):
    __slots__ = ("topic", "request_id", "code", "retryable", "message")
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    CODE_FIELD_NUMBER: _ClassVar[int]
    RETRYABLE_FIELD_NUMBER: _ClassVar[int]
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    topic: _topics_pb2.TopicId
    request_id: int
    code: ErrorCode
    retryable: bool
    message: str
    def __init__(self, topic: _Optional[_Union[_topics_pb2.TopicId, str]] = ..., request_id: _Optional[int] = ..., code: _Optional[_Union[ErrorCode, str]] = ..., retryable: _Optional[bool] = ..., message: _Optional[str] = ...) -> None: ...

class ClientMessage(_message.Message):
    __slots__ = ("hello", "subscribe", "unsubscribe", "pong")
    HELLO_FIELD_NUMBER: _ClassVar[int]
    SUBSCRIBE_FIELD_NUMBER: _ClassVar[int]
    UNSUBSCRIBE_FIELD_NUMBER: _ClassVar[int]
    PONG_FIELD_NUMBER: _ClassVar[int]
    hello: Hello
    subscribe: Subscribe
    unsubscribe: Unsubscribe
    pong: Pong
    def __init__(self, hello: _Optional[_Union[Hello, _Mapping]] = ..., subscribe: _Optional[_Union[Subscribe, _Mapping]] = ..., unsubscribe: _Optional[_Union[Unsubscribe, _Mapping]] = ..., pong: _Optional[_Union[Pong, _Mapping]] = ...) -> None: ...

class ServerMessage(_message.Message):
    __slots__ = ("welcome", "control_ack", "state_full", "event", "catchup_complete", "heartbeat", "error")
    WELCOME_FIELD_NUMBER: _ClassVar[int]
    CONTROL_ACK_FIELD_NUMBER: _ClassVar[int]
    STATE_FULL_FIELD_NUMBER: _ClassVar[int]
    EVENT_FIELD_NUMBER: _ClassVar[int]
    CATCHUP_COMPLETE_FIELD_NUMBER: _ClassVar[int]
    HEARTBEAT_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    welcome: Welcome
    control_ack: ControlAck
    state_full: StateFull
    event: Event
    catchup_complete: CatchupComplete
    heartbeat: Heartbeat
    error: Error
    def __init__(self, welcome: _Optional[_Union[Welcome, _Mapping]] = ..., control_ack: _Optional[_Union[ControlAck, _Mapping]] = ..., state_full: _Optional[_Union[StateFull, _Mapping]] = ..., event: _Optional[_Union[Event, _Mapping]] = ..., catchup_complete: _Optional[_Union[CatchupComplete, _Mapping]] = ..., heartbeat: _Optional[_Union[Heartbeat, _Mapping]] = ..., error: _Optional[_Union[Error, _Mapping]] = ...) -> None: ...
