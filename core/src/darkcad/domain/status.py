"""The state of the core as the core itself knows it."""

from dataclasses import dataclass
from enum import Enum


class StorageState(Enum):
    """Whether the core reaches its storage folder."""

    OK = "ok"
    MISSING = "missing"
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class CoreStatus:
    """Version of the core and the state of its storage."""

    core_version: str
    storage_state: StorageState
