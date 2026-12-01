from darkcad._gen.darkbot.control.v1 import stream_pb2 as _stream_pb2
from darkcad._gen.darkbot.control.v1 import topics_pb2 as _topics_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class EngineHello(_message.Message):
    __slots__ = ("project", "schema_id", "source_id", "generation", "topics")
    PROJECT_FIELD_NUMBER: _ClassVar[int]
    SCHEMA_ID_FIELD_NUMBER: _ClassVar[int]
    SOURCE_ID_FIELD_NUMBER: _ClassVar[int]
    GENERATION_FIELD_NUMBER: _ClassVar[int]
    TOPICS_FIELD_NUMBER: _ClassVar[int]
    project: _topics_pb2.ProjectId
    schema_id: str
    source_id: str
    generation: int
    topics: _containers.RepeatedScalarFieldContainer[_topics_pb2.TopicId]
    def __init__(self, project: _Optional[_Union[_topics_pb2.ProjectId, str]] = ..., schema_id: _Optional[str] = ..., source_id: _Optional[str] = ..., generation: _Optional[int] = ..., topics: _Optional[_Iterable[_Union[_topics_pb2.TopicId, str]]] = ...) -> None: ...

class StateTooLarge(_message.Message):
    __slots__ = ("topic", "generation", "seq", "source_timestamp_unix_ns", "source_id", "payload_bytes")
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    GENERATION_FIELD_NUMBER: _ClassVar[int]
    SEQ_FIELD_NUMBER: _ClassVar[int]
    SOURCE_TIMESTAMP_UNIX_NS_FIELD_NUMBER: _ClassVar[int]
    SOURCE_ID_FIELD_NUMBER: _ClassVar[int]
    PAYLOAD_BYTES_FIELD_NUMBER: _ClassVar[int]
    topic: _topics_pb2.TopicId
    generation: int
    seq: int
    source_timestamp_unix_ns: int
    source_id: str
    payload_bytes: int
    def __init__(self, topic: _Optional[_Union[_topics_pb2.TopicId, str]] = ..., generation: _Optional[int] = ..., seq: _Optional[int] = ..., source_timestamp_unix_ns: _Optional[int] = ..., source_id: _Optional[str] = ..., payload_bytes: _Optional[int] = ...) -> None: ...

class EngineFrame(_message.Message):
    __slots__ = ("hello", "state", "heartbeat", "state_too_large")
    HELLO_FIELD_NUMBER: _ClassVar[int]
    STATE_FIELD_NUMBER: _ClassVar[int]
    HEARTBEAT_FIELD_NUMBER: _ClassVar[int]
    STATE_TOO_LARGE_FIELD_NUMBER: _ClassVar[int]
    hello: EngineHello
    state: _stream_pb2.StateFull
    heartbeat: _stream_pb2.Heartbeat
    state_too_large: StateTooLarge
    def __init__(self, hello: _Optional[_Union[EngineHello, _Mapping]] = ..., state: _Optional[_Union[_stream_pb2.StateFull, _Mapping]] = ..., heartbeat: _Optional[_Union[_stream_pb2.Heartbeat, _Mapping]] = ..., state_too_large: _Optional[_Union[StateTooLarge, _Mapping]] = ...) -> None: ...
