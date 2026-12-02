"""Rejections: what the core answers when it refuses a command."""

from enum import Enum


class Code(Enum):
    """The fixed code of every rejection. Programs decide by the code, people read the text."""

    NAME_MISSING = "name-missing"
    NAME_INVALID = "name-invalid"
    NAME_TAKEN = "name-taken"
    UNKNOWN_RUBRIK = "unknown-rubrik"
    UNKNOWN_PROJECT = "unknown-project"
    UNKNOWN_REVISION = "unknown-revision"
    NO_RULES = "no-rules"
    RULE_EMPTY = "rule-empty"
    RULE_INVALID = "rule-invalid"
    UNKNOWN_RULE = "unknown-rule"
    REQUEST_ID_INVALID = "request-id-invalid"
    REQUEST_REUSED = "request-reused"
    VERSION_CONFLICT = "version-conflict"
    BUSY = "busy"
    STORAGE_UNAVAILABLE = "storage-unavailable"
    LOCKED = "locked"
    NOT_LOCKED = "not-locked"
    WRONG_CREDENTIALS = "wrong-credentials"
    APP_REQUIRED = "app-required"
    REPORT_INCOMPLETE = "report-incomplete"
    REPORT_REQUIRED = "report-required"
    NOT_SUPPORTED = "not-supported"
    NEWER_APP_DATA = "newer-app-data"
    NO_MODEL = "no-model"
    OUTPUTS_FAILED = "outputs-failed"
    CHANGED_MEANWHILE = "changed-meanwhile"
    UNKNOWN_FILE = "unknown-file"
    FILE_TOO_LARGE = "file-too-large"
    # The door.
    SESSION_STOPPED = "session-stopped"
    NO_PROJECT = "no-project"
    WRONG_ROLE = "wrong-role"
    TAKEN_OVER = "taken-over"
    TOOL_UNKNOWN = "tool-unknown"
    TOOL_BLOCKED = "tool-blocked"
    WRONG_DOCUMENT = "wrong-document"
    FILE_OUTSIDE_INPUTS = "file-outside-inputs"
    MODEL_NOT_OPEN = "model-not-open"
    OTHER_DOCUMENTS_OPEN = "other-documents-open"
    WRONG_ARGUMENT = "wrong-argument"
    UNSAVED_CHANGES = "unsaved-changes"
    MODEL_REOPENED = "model-reopened"
    ACTIVE_ELSEWHERE = "active-elsewhere"
    CAD_UNREACHABLE = "cad-unreachable"
    CONFIG_UNREADABLE = "config-unreadable"
    OTHER_PROJECT = "other-project"
    # The AI window.
    UNKNOWN_CHAT = "unknown-chat"
    RUN_OPEN = "run-open"
    NOT_SIGNED_IN = "not-signed-in"
    ATTACHMENT_REFUSED = "attachment-refused"


class Rejection(Exception):
    """A command the core refuses, with a fixed code and a plain text that says what to do."""

    def __init__(self, code: Code, text: str) -> None:
        super().__init__(text)
        self.code = code
        self.text = text
