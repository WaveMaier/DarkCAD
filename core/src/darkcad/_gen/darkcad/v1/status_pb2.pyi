from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class StorageState(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    STORAGE_STATE_UNSPECIFIED: _ClassVar[StorageState]
    STORAGE_STATE_OK: _ClassVar[StorageState]
    STORAGE_STATE_MISSING: _ClassVar[StorageState]
    STORAGE_STATE_UNREADABLE: _ClassVar[StorageState]
STORAGE_STATE_UNSPECIFIED: StorageState
STORAGE_STATE_OK: StorageState
STORAGE_STATE_MISSING: StorageState
STORAGE_STATE_UNREADABLE: StorageState

class CoreStatus(_message.Message):
    __slots__ = ("core_version", "storage_state")
    CORE_VERSION_FIELD_NUMBER: _ClassVar[int]
    STORAGE_STATE_FIELD_NUMBER: _ClassVar[int]
    core_version: str
    storage_state: StorageState
    def __init__(self, core_version: _Optional[str] = ..., storage_state: _Optional[_Union[StorageState, str]] = ...) -> None: ...
