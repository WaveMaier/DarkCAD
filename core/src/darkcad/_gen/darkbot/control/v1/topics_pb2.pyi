from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class ProjectId(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    PROJECT_ID_UNSPECIFIED: _ClassVar[ProjectId]
    PROJECT_ID_DARKCAD: _ClassVar[ProjectId]

class TopicClass(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    TOPIC_CLASS_UNSPECIFIED: _ClassVar[TopicClass]
    TOPIC_CLASS_STATE: _ClassVar[TopicClass]
    TOPIC_CLASS_EVENT: _ClassVar[TopicClass]

class TopicId(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    TOPIC_ID_UNSPECIFIED: _ClassVar[TopicId]
    TOPIC_ID_DARKCAD_STATUS: _ClassVar[TopicId]
    TOPIC_ID_DARKCAD_PROJECTS: _ClassVar[TopicId]
    TOPIC_ID_DARKCAD_RULES: _ClassVar[TopicId]
    TOPIC_ID_DARKCAD_CONNECTION: _ClassVar[TopicId]
    TOPIC_ID_DARKCAD_CLIENTS: _ClassVar[TopicId]
    TOPIC_ID_DARKCAD_AI: _ClassVar[TopicId]
PROJECT_ID_UNSPECIFIED: ProjectId
PROJECT_ID_DARKCAD: ProjectId
TOPIC_CLASS_UNSPECIFIED: TopicClass
TOPIC_CLASS_STATE: TopicClass
TOPIC_CLASS_EVENT: TopicClass
TOPIC_ID_UNSPECIFIED: TopicId
TOPIC_ID_DARKCAD_STATUS: TopicId
TOPIC_ID_DARKCAD_PROJECTS: TopicId
TOPIC_ID_DARKCAD_RULES: TopicId
TOPIC_ID_DARKCAD_CONNECTION: TopicId
TOPIC_ID_DARKCAD_CLIENTS: TopicId
TOPIC_ID_DARKCAD_AI: TopicId

class TopicDescriptor(_message.Message):
    __slots__ = ("topic", "project", "wire_name", "payload_type", "available")
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    CLASS_FIELD_NUMBER: _ClassVar[int]
    PROJECT_FIELD_NUMBER: _ClassVar[int]
    WIRE_NAME_FIELD_NUMBER: _ClassVar[int]
    PAYLOAD_TYPE_FIELD_NUMBER: _ClassVar[int]
    AVAILABLE_FIELD_NUMBER: _ClassVar[int]
    topic: TopicId
    project: ProjectId
    wire_name: str
    payload_type: str
    available: bool
    def __init__(self, topic: _Optional[_Union[TopicId, str]] = ..., project: _Optional[_Union[ProjectId, str]] = ..., wire_name: _Optional[str] = ..., payload_type: _Optional[str] = ..., available: _Optional[bool] = ..., **kwargs) -> None: ...
