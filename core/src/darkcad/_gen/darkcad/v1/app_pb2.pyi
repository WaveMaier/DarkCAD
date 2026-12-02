from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Role(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ROLE_UNSPECIFIED: _ClassVar[Role]
    ROLE_CONSTRUCTOR: _ClassVar[Role]
    ROLE_CHECKER: _ClassVar[Role]

class ClientState(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    CLIENT_STATE_UNSPECIFIED: _ClassVar[ClientState]
    CLIENT_STATE_NOT_INSTALLED: _ClassVar[ClientState]
    CLIENT_STATE_MISSING: _ClassVar[ClientState]
    CLIENT_STATE_ENTERED: _ClassVar[ClientState]

class ReportState(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    REPORT_STATE_UNSPECIFIED: _ClassVar[ReportState]
    REPORT_STATE_NONE: _ClassVar[ReportState]
    REPORT_STATE_VALID: _ClassVar[ReportState]
    REPORT_STATE_OUTDATED: _ClassVar[ReportState]

class OutputsState(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    OUTPUTS_STATE_UNSPECIFIED: _ClassVar[OutputsState]
    OUTPUTS_STATE_NONE: _ClassVar[OutputsState]
    OUTPUTS_STATE_CURRENT: _ClassVar[OutputsState]
    OUTPUTS_STATE_OUTDATED: _ClassVar[OutputsState]
    OUTPUTS_STATE_CHANGED: _ClassVar[OutputsState]
ROLE_UNSPECIFIED: Role
ROLE_CONSTRUCTOR: Role
ROLE_CHECKER: Role
CLIENT_STATE_UNSPECIFIED: ClientState
CLIENT_STATE_NOT_INSTALLED: ClientState
CLIENT_STATE_MISSING: ClientState
CLIENT_STATE_ENTERED: ClientState
REPORT_STATE_UNSPECIFIED: ReportState
REPORT_STATE_NONE: ReportState
REPORT_STATE_VALID: ReportState
REPORT_STATE_OUTDATED: ReportState
OUTPUTS_STATE_UNSPECIFIED: OutputsState
OUTPUTS_STATE_NONE: OutputsState
OUTPUTS_STATE_CURRENT: OutputsState
OUTPUTS_STATE_OUTDATED: OutputsState
OUTPUTS_STATE_CHANGED: OutputsState

class ProjectsState(_message.Message):
    __slots__ = ("version", "projects")
    VERSION_FIELD_NUMBER: _ClassVar[int]
    PROJECTS_FIELD_NUMBER: _ClassVar[int]
    version: str
    projects: int
    def __init__(self, version: _Optional[str] = ..., projects: _Optional[int] = ...) -> None: ...

class RulesState(_message.Message):
    __slots__ = ("version",)
    VERSION_FIELD_NUMBER: _ClassVar[int]
    version: str
    def __init__(self, version: _Optional[str] = ...) -> None: ...

class AiSession(_message.Message):
    __slots__ = ("who", "role", "since_unix_s", "last_call_unix_s", "project", "revision")
    WHO_FIELD_NUMBER: _ClassVar[int]
    ROLE_FIELD_NUMBER: _ClassVar[int]
    SINCE_UNIX_S_FIELD_NUMBER: _ClassVar[int]
    LAST_CALL_UNIX_S_FIELD_NUMBER: _ClassVar[int]
    PROJECT_FIELD_NUMBER: _ClassVar[int]
    REVISION_FIELD_NUMBER: _ClassVar[int]
    who: str
    role: Role
    since_unix_s: int
    last_call_unix_s: int
    project: int
    revision: int
    def __init__(self, who: _Optional[str] = ..., role: _Optional[_Union[Role, str]] = ..., since_unix_s: _Optional[int] = ..., last_call_unix_s: _Optional[int] = ..., project: _Optional[int] = ..., revision: _Optional[int] = ...) -> None: ...

class McpPart(_message.Message):
    __slots__ = ("name", "place", "present")
    NAME_FIELD_NUMBER: _ClassVar[int]
    PLACE_FIELD_NUMBER: _ClassVar[int]
    PRESENT_FIELD_NUMBER: _ClassVar[int]
    name: str
    place: str
    present: bool
    def __init__(self, name: _Optional[str] = ..., place: _Optional[str] = ..., present: _Optional[bool] = ...) -> None: ...

class ConnectionStep(_message.Message):
    __slots__ = ("name", "passed", "text")
    NAME_FIELD_NUMBER: _ClassVar[int]
    PASSED_FIELD_NUMBER: _ClassVar[int]
    TEXT_FIELD_NUMBER: _ClassVar[int]
    name: str
    passed: bool
    text: str
    def __init__(self, name: _Optional[str] = ..., passed: _Optional[bool] = ..., text: _Optional[str] = ...) -> None: ...

class ConnectionState(_message.Message):
    __slots__ = ("freecad_connected", "last_check", "sessions", "active_project", "active_revision", "parts", "bridge_address")
    FREECAD_CONNECTED_FIELD_NUMBER: _ClassVar[int]
    LAST_CHECK_FIELD_NUMBER: _ClassVar[int]
    SESSIONS_FIELD_NUMBER: _ClassVar[int]
    ACTIVE_PROJECT_FIELD_NUMBER: _ClassVar[int]
    ACTIVE_REVISION_FIELD_NUMBER: _ClassVar[int]
    PARTS_FIELD_NUMBER: _ClassVar[int]
    BRIDGE_ADDRESS_FIELD_NUMBER: _ClassVar[int]
    freecad_connected: bool
    last_check: _containers.RepeatedCompositeFieldContainer[ConnectionStep]
    sessions: _containers.RepeatedCompositeFieldContainer[AiSession]
    active_project: int
    active_revision: int
    parts: _containers.RepeatedCompositeFieldContainer[McpPart]
    bridge_address: str
    def __init__(self, freecad_connected: _Optional[bool] = ..., last_check: _Optional[_Iterable[_Union[ConnectionStep, _Mapping]]] = ..., sessions: _Optional[_Iterable[_Union[AiSession, _Mapping]]] = ..., active_project: _Optional[int] = ..., active_revision: _Optional[int] = ..., parts: _Optional[_Iterable[_Union[McpPart, _Mapping]]] = ..., bridge_address: _Optional[str] = ...) -> None: ...

class AiClient(_message.Message):
    __slots__ = ("key", "label", "state", "connected_since_unix_s")
    KEY_FIELD_NUMBER: _ClassVar[int]
    LABEL_FIELD_NUMBER: _ClassVar[int]
    STATE_FIELD_NUMBER: _ClassVar[int]
    CONNECTED_SINCE_UNIX_S_FIELD_NUMBER: _ClassVar[int]
    key: str
    label: str
    state: ClientState
    connected_since_unix_s: int
    def __init__(self, key: _Optional[str] = ..., label: _Optional[str] = ..., state: _Optional[_Union[ClientState, str]] = ..., connected_since_unix_s: _Optional[int] = ...) -> None: ...

class ClientsState(_message.Message):
    __slots__ = ("clients",)
    CLIENTS_FIELD_NUMBER: _ClassVar[int]
    clients: _containers.RepeatedCompositeFieldContainer[AiClient]
    def __init__(self, clients: _Optional[_Iterable[_Union[AiClient, _Mapping]]] = ...) -> None: ...

class RevisionRef(_message.Message):
    __slots__ = ("project", "revision")
    PROJECT_FIELD_NUMBER: _ClassVar[int]
    REVISION_FIELD_NUMBER: _ClassVar[int]
    project: int
    revision: int
    def __init__(self, project: _Optional[int] = ..., revision: _Optional[int] = ...) -> None: ...

class RuleScope(_message.Message):
    __slots__ = ("rubrik", "drawings", "project")
    RUBRIK_FIELD_NUMBER: _ClassVar[int]
    DRAWINGS_FIELD_NUMBER: _ClassVar[int]
    PROJECT_FIELD_NUMBER: _ClassVar[int]
    rubrik: str
    drawings: bool
    project: RevisionRef
    def __init__(self, rubrik: _Optional[str] = ..., drawings: _Optional[bool] = ..., project: _Optional[_Union[RevisionRef, _Mapping]] = ...) -> None: ...

class ProjectsQuery(_message.Message):
    __slots__ = ("offset", "limit")
    OFFSET_FIELD_NUMBER: _ClassVar[int]
    LIMIT_FIELD_NUMBER: _ClassVar[int]
    offset: int
    limit: int
    def __init__(self, offset: _Optional[int] = ..., limit: _Optional[int] = ...) -> None: ...

class HistoryQuery(_message.Message):
    __slots__ = ("revision", "offset", "limit")
    REVISION_FIELD_NUMBER: _ClassVar[int]
    OFFSET_FIELD_NUMBER: _ClassVar[int]
    LIMIT_FIELD_NUMBER: _ClassVar[int]
    revision: RevisionRef
    offset: int
    limit: int
    def __init__(self, revision: _Optional[_Union[RevisionRef, _Mapping]] = ..., offset: _Optional[int] = ..., limit: _Optional[int] = ...) -> None: ...

class QueryRequest(_message.Message):
    __slots__ = ("projects", "revision", "history", "rules")
    PROJECTS_FIELD_NUMBER: _ClassVar[int]
    REVISION_FIELD_NUMBER: _ClassVar[int]
    HISTORY_FIELD_NUMBER: _ClassVar[int]
    RULES_FIELD_NUMBER: _ClassVar[int]
    projects: ProjectsQuery
    revision: RevisionRef
    history: HistoryQuery
    rules: RuleScope
    def __init__(self, projects: _Optional[_Union[ProjectsQuery, _Mapping]] = ..., revision: _Optional[_Union[RevisionRef, _Mapping]] = ..., history: _Optional[_Union[HistoryQuery, _Mapping]] = ..., rules: _Optional[_Union[RuleScope, _Mapping]] = ...) -> None: ...

class RevisionRow(_message.Message):
    __slots__ = ("number", "identifier", "locked", "changed_unix_s")
    NUMBER_FIELD_NUMBER: _ClassVar[int]
    IDENTIFIER_FIELD_NUMBER: _ClassVar[int]
    LOCKED_FIELD_NUMBER: _ClassVar[int]
    CHANGED_UNIX_S_FIELD_NUMBER: _ClassVar[int]
    number: int
    identifier: str
    locked: bool
    changed_unix_s: int
    def __init__(self, number: _Optional[int] = ..., identifier: _Optional[str] = ..., locked: _Optional[bool] = ..., changed_unix_s: _Optional[int] = ...) -> None: ...

class ProjectRow(_message.Message):
    __slots__ = ("number", "rubrik", "name", "revisions")
    NUMBER_FIELD_NUMBER: _ClassVar[int]
    RUBRIK_FIELD_NUMBER: _ClassVar[int]
    NAME_FIELD_NUMBER: _ClassVar[int]
    REVISIONS_FIELD_NUMBER: _ClassVar[int]
    number: int
    rubrik: str
    name: str
    revisions: _containers.RepeatedCompositeFieldContainer[RevisionRow]
    def __init__(self, number: _Optional[int] = ..., rubrik: _Optional[str] = ..., name: _Optional[str] = ..., revisions: _Optional[_Iterable[_Union[RevisionRow, _Mapping]]] = ...) -> None: ...

class ProjectList(_message.Message):
    __slots__ = ("projects", "total")
    PROJECTS_FIELD_NUMBER: _ClassVar[int]
    TOTAL_FIELD_NUMBER: _ClassVar[int]
    projects: _containers.RepeatedCompositeFieldContainer[ProjectRow]
    total: int
    def __init__(self, projects: _Optional[_Iterable[_Union[ProjectRow, _Mapping]]] = ..., total: _Optional[int] = ...) -> None: ...

class FileRow(_message.Message):
    __slots__ = ("name", "size")
    NAME_FIELD_NUMBER: _ClassVar[int]
    SIZE_FIELD_NUMBER: _ClassVar[int]
    name: str
    size: int
    def __init__(self, name: _Optional[str] = ..., size: _Optional[int] = ...) -> None: ...

class ReportPoint(_message.Message):
    __slots__ = ("rules", "number", "rule", "result", "reason", "measured")
    RULES_FIELD_NUMBER: _ClassVar[int]
    NUMBER_FIELD_NUMBER: _ClassVar[int]
    RULE_FIELD_NUMBER: _ClassVar[int]
    RESULT_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    MEASURED_FIELD_NUMBER: _ClassVar[int]
    rules: str
    number: int
    rule: str
    result: str
    reason: str
    measured: str
    def __init__(self, rules: _Optional[str] = ..., number: _Optional[int] = ..., rule: _Optional[str] = ..., result: _Optional[str] = ..., reason: _Optional[str] = ..., measured: _Optional[str] = ...) -> None: ...

class RuleList(_message.Message):
    __slots__ = ("rules", "version", "free")
    RULES_FIELD_NUMBER: _ClassVar[int]
    VERSION_FIELD_NUMBER: _ClassVar[int]
    FREE_FIELD_NUMBER: _ClassVar[int]
    rules: _containers.RepeatedScalarFieldContainer[str]
    version: str
    free: bool
    def __init__(self, rules: _Optional[_Iterable[str]] = ..., version: _Optional[str] = ..., free: _Optional[bool] = ...) -> None: ...

class RevisionDetail(_message.Message):
    __slots__ = ("revision", "identifier", "rubrik", "folder", "locked", "version", "report", "outputs_state", "inputs", "model", "outputs", "rules", "open_points", "history_entries")
    REVISION_FIELD_NUMBER: _ClassVar[int]
    IDENTIFIER_FIELD_NUMBER: _ClassVar[int]
    RUBRIK_FIELD_NUMBER: _ClassVar[int]
    FOLDER_FIELD_NUMBER: _ClassVar[int]
    LOCKED_FIELD_NUMBER: _ClassVar[int]
    VERSION_FIELD_NUMBER: _ClassVar[int]
    REPORT_FIELD_NUMBER: _ClassVar[int]
    OUTPUTS_STATE_FIELD_NUMBER: _ClassVar[int]
    INPUTS_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    OUTPUTS_FIELD_NUMBER: _ClassVar[int]
    RULES_FIELD_NUMBER: _ClassVar[int]
    OPEN_POINTS_FIELD_NUMBER: _ClassVar[int]
    HISTORY_ENTRIES_FIELD_NUMBER: _ClassVar[int]
    revision: RevisionRef
    identifier: str
    rubrik: str
    folder: str
    locked: bool
    version: str
    report: ReportState
    outputs_state: OutputsState
    inputs: _containers.RepeatedCompositeFieldContainer[FileRow]
    model: FileRow
    outputs: _containers.RepeatedCompositeFieldContainer[FileRow]
    rules: RuleList
    open_points: _containers.RepeatedCompositeFieldContainer[ReportPoint]
    history_entries: int
    def __init__(self, revision: _Optional[_Union[RevisionRef, _Mapping]] = ..., identifier: _Optional[str] = ..., rubrik: _Optional[str] = ..., folder: _Optional[str] = ..., locked: _Optional[bool] = ..., version: _Optional[str] = ..., report: _Optional[_Union[ReportState, str]] = ..., outputs_state: _Optional[_Union[OutputsState, str]] = ..., inputs: _Optional[_Iterable[_Union[FileRow, _Mapping]]] = ..., model: _Optional[_Union[FileRow, _Mapping]] = ..., outputs: _Optional[_Iterable[_Union[FileRow, _Mapping]]] = ..., rules: _Optional[_Union[RuleList, _Mapping]] = ..., open_points: _Optional[_Iterable[_Union[ReportPoint, _Mapping]]] = ..., history_entries: _Optional[int] = ...) -> None: ...

class HistoryEntry(_message.Message):
    __slots__ = ("who", "time_unix_s", "kind", "text")
    WHO_FIELD_NUMBER: _ClassVar[int]
    TIME_UNIX_S_FIELD_NUMBER: _ClassVar[int]
    KIND_FIELD_NUMBER: _ClassVar[int]
    TEXT_FIELD_NUMBER: _ClassVar[int]
    who: str
    time_unix_s: int
    kind: str
    text: str
    def __init__(self, who: _Optional[str] = ..., time_unix_s: _Optional[int] = ..., kind: _Optional[str] = ..., text: _Optional[str] = ...) -> None: ...

class HistoryPage(_message.Message):
    __slots__ = ("entries", "total")
    ENTRIES_FIELD_NUMBER: _ClassVar[int]
    TOTAL_FIELD_NUMBER: _ClassVar[int]
    entries: _containers.RepeatedCompositeFieldContainer[HistoryEntry]
    total: int
    def __init__(self, entries: _Optional[_Iterable[_Union[HistoryEntry, _Mapping]]] = ..., total: _Optional[int] = ...) -> None: ...

class QueryResponse(_message.Message):
    __slots__ = ("rejected", "projects", "revision", "history", "rules")
    REJECTED_FIELD_NUMBER: _ClassVar[int]
    PROJECTS_FIELD_NUMBER: _ClassVar[int]
    REVISION_FIELD_NUMBER: _ClassVar[int]
    HISTORY_FIELD_NUMBER: _ClassVar[int]
    RULES_FIELD_NUMBER: _ClassVar[int]
    rejected: str
    projects: ProjectList
    revision: RevisionDetail
    history: HistoryPage
    rules: RuleList
    def __init__(self, rejected: _Optional[str] = ..., projects: _Optional[_Union[ProjectList, _Mapping]] = ..., revision: _Optional[_Union[RevisionDetail, _Mapping]] = ..., history: _Optional[_Union[HistoryPage, _Mapping]] = ..., rules: _Optional[_Union[RuleList, _Mapping]] = ...) -> None: ...

class CreateProjectParams(_message.Message):
    __slots__ = ("rubrik", "name")
    RUBRIK_FIELD_NUMBER: _ClassVar[int]
    NAME_FIELD_NUMBER: _ClassVar[int]
    rubrik: str
    name: str
    def __init__(self, rubrik: _Optional[str] = ..., name: _Optional[str] = ...) -> None: ...

class RevisionParams(_message.Message):
    __slots__ = ("revision",)
    REVISION_FIELD_NUMBER: _ClassVar[int]
    revision: RevisionRef
    def __init__(self, revision: _Optional[_Union[RevisionRef, _Mapping]] = ...) -> None: ...

class RuleParams(_message.Message):
    __slots__ = ("scope", "number", "text")
    SCOPE_FIELD_NUMBER: _ClassVar[int]
    NUMBER_FIELD_NUMBER: _ClassVar[int]
    TEXT_FIELD_NUMBER: _ClassVar[int]
    scope: RuleScope
    number: int
    text: str
    def __init__(self, scope: _Optional[_Union[RuleScope, _Mapping]] = ..., number: _Optional[int] = ..., text: _Optional[str] = ...) -> None: ...

class UnlockParams(_message.Message):
    __slots__ = ("revision", "user", "password")
    REVISION_FIELD_NUMBER: _ClassVar[int]
    USER_FIELD_NUMBER: _ClassVar[int]
    PASSWORD_FIELD_NUMBER: _ClassVar[int]
    revision: RevisionRef
    user: str
    password: str
    def __init__(self, revision: _Optional[_Union[RevisionRef, _Mapping]] = ..., user: _Optional[str] = ..., password: _Optional[str] = ...) -> None: ...

class ClientParams(_message.Message):
    __slots__ = ("key",)
    KEY_FIELD_NUMBER: _ClassVar[int]
    key: str
    def __init__(self, key: _Optional[str] = ...) -> None: ...
