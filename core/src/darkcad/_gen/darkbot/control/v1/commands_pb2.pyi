from darkcad._gen.darkbot.control.v1 import topics_pb2 as _topics_pb2
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class CommandStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    COMMAND_STATUS_UNSPECIFIED: _ClassVar[CommandStatus]
    COMMAND_STATUS_ACCEPTED: _ClassVar[CommandStatus]
    COMMAND_STATUS_REJECTED: _ClassVar[CommandStatus]
    COMMAND_STATUS_NOT_IMPLEMENTED: _ClassVar[CommandStatus]

class CommandRejectReason(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    COMMAND_REJECT_REASON_UNSPECIFIED: _ClassVar[CommandRejectReason]
    COMMAND_REJECT_REASON_IDEMPOTENCY_CONFLICT: _ClassVar[CommandRejectReason]
    COMMAND_REJECT_REASON_VERSION_CONFLICT: _ClassVar[CommandRejectReason]
    COMMAND_REJECT_REASON_GATE_BLOCKED: _ClassVar[CommandRejectReason]
    COMMAND_REJECT_REASON_FORBIDDEN: _ClassVar[CommandRejectReason]
    COMMAND_REJECT_REASON_INVALID_PARAMS: _ClassVar[CommandRejectReason]
    COMMAND_REJECT_REASON_RESOURCE_UNKNOWN: _ClassVar[CommandRejectReason]
    COMMAND_REJECT_REASON_ENGINE_UNAVAILABLE: _ClassVar[CommandRejectReason]

class CommandPhase(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    COMMAND_PHASE_UNSPECIFIED: _ClassVar[CommandPhase]
    COMMAND_PHASE_PENDING: _ClassVar[CommandPhase]
    COMMAND_PHASE_COMPLETED: _ClassVar[CommandPhase]
    COMMAND_PHASE_FAILED: _ClassVar[CommandPhase]
    COMMAND_PHASE_UNKNOWN: _ClassVar[CommandPhase]
    COMMAND_PHASE_PENDING_RECONCILE: _ClassVar[CommandPhase]
COMMAND_STATUS_UNSPECIFIED: CommandStatus
COMMAND_STATUS_ACCEPTED: CommandStatus
COMMAND_STATUS_REJECTED: CommandStatus
COMMAND_STATUS_NOT_IMPLEMENTED: CommandStatus
COMMAND_REJECT_REASON_UNSPECIFIED: CommandRejectReason
COMMAND_REJECT_REASON_IDEMPOTENCY_CONFLICT: CommandRejectReason
COMMAND_REJECT_REASON_VERSION_CONFLICT: CommandRejectReason
COMMAND_REJECT_REASON_GATE_BLOCKED: CommandRejectReason
COMMAND_REJECT_REASON_FORBIDDEN: CommandRejectReason
COMMAND_REJECT_REASON_INVALID_PARAMS: CommandRejectReason
COMMAND_REJECT_REASON_RESOURCE_UNKNOWN: CommandRejectReason
COMMAND_REJECT_REASON_ENGINE_UNAVAILABLE: CommandRejectReason
COMMAND_PHASE_UNSPECIFIED: CommandPhase
COMMAND_PHASE_PENDING: CommandPhase
COMMAND_PHASE_COMPLETED: CommandPhase
COMMAND_PHASE_FAILED: CommandPhase
COMMAND_PHASE_UNKNOWN: CommandPhase
COMMAND_PHASE_PENDING_RECONCILE: CommandPhase

class ExpectedVersion(_message.Message):
    __slots__ = ("content_version",)
    CONTENT_VERSION_FIELD_NUMBER: _ClassVar[int]
    content_version: str
    def __init__(self, content_version: _Optional[str] = ...) -> None: ...

class CommandRequest(_message.Message):
    __slots__ = ("project", "request_id", "action", "resource_id", "expected", "params", "issued_at_unix_ns")
    PROJECT_FIELD_NUMBER: _ClassVar[int]
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    ACTION_FIELD_NUMBER: _ClassVar[int]
    RESOURCE_ID_FIELD_NUMBER: _ClassVar[int]
    EXPECTED_FIELD_NUMBER: _ClassVar[int]
    PARAMS_FIELD_NUMBER: _ClassVar[int]
    ISSUED_AT_UNIX_NS_FIELD_NUMBER: _ClassVar[int]
    project: _topics_pb2.ProjectId
    request_id: str
    action: str
    resource_id: str
    expected: ExpectedVersion
    params: bytes
    issued_at_unix_ns: int
    def __init__(self, project: _Optional[_Union[_topics_pb2.ProjectId, str]] = ..., request_id: _Optional[str] = ..., action: _Optional[str] = ..., resource_id: _Optional[str] = ..., expected: _Optional[_Union[ExpectedVersion, _Mapping]] = ..., params: _Optional[bytes] = ..., issued_at_unix_ns: _Optional[int] = ...) -> None: ...

class CommandResponse(_message.Message):
    __slots__ = ("status", "command_id", "request_id", "reject_reason", "detail", "persisted", "phase")
    STATUS_FIELD_NUMBER: _ClassVar[int]
    COMMAND_ID_FIELD_NUMBER: _ClassVar[int]
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    REJECT_REASON_FIELD_NUMBER: _ClassVar[int]
    DETAIL_FIELD_NUMBER: _ClassVar[int]
    PERSISTED_FIELD_NUMBER: _ClassVar[int]
    PHASE_FIELD_NUMBER: _ClassVar[int]
    status: CommandStatus
    command_id: str
    request_id: str
    reject_reason: CommandRejectReason
    detail: str
    persisted: ExpectedVersion
    phase: CommandPhase
    def __init__(self, status: _Optional[_Union[CommandStatus, str]] = ..., command_id: _Optional[str] = ..., request_id: _Optional[str] = ..., reject_reason: _Optional[_Union[CommandRejectReason, str]] = ..., detail: _Optional[str] = ..., persisted: _Optional[_Union[ExpectedVersion, _Mapping]] = ..., phase: _Optional[_Union[CommandPhase, str]] = ...) -> None: ...

class CommandLookupResponse(_message.Message):
    __slots__ = ("found", "command_id", "phase", "detail")
    FOUND_FIELD_NUMBER: _ClassVar[int]
    COMMAND_ID_FIELD_NUMBER: _ClassVar[int]
    PHASE_FIELD_NUMBER: _ClassVar[int]
    DETAIL_FIELD_NUMBER: _ClassVar[int]
    found: bool
    command_id: str
    phase: CommandPhase
    detail: str
    def __init__(self, found: _Optional[bool] = ..., command_id: _Optional[str] = ..., phase: _Optional[_Union[CommandPhase, str]] = ..., detail: _Optional[str] = ...) -> None: ...
