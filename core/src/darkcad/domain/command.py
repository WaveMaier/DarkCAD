"""Commands: every change is a command with a request id, the version it expects and a receipt.

The same request id with the same content always gets the same receipt and is never executed
twice. The same request id with another content is refused.
"""

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass

from darkcad.domain.rejection import Code, Rejection

# A request id is also the name of the file that keeps its receipt.
_REQUEST_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{7,63}$")


def request_id(text: str) -> str:
    """The request id as given, or the rejection if it cannot be one."""
    if not _REQUEST_ID.match(text):
        raise Rejection(
            Code.REQUEST_ID_INVALID,
            "Die Anfrage-ID besteht aus 8 bis 64 Buchstaben, Ziffern und Bindestrichen.",
        )
    return text


def fingerprint(action: str, target: str, expected: str, details: Mapping[str, str]) -> str:
    """What tells two commands apart: action, target, expected version and every detail."""
    content = {"action": action, "target": target, "expected": expected, "details": dict(details)}
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class Request:
    """What a caller sends with every command."""

    id: str
    # The version of the target the caller has seen. `None` for a command that only adds
    # something new.
    expected: str | None = None


@dataclass(frozen=True)
class Receipt:
    """The answer to a command. A refused command has the code of its rejection."""

    request_id: str
    # What the command has made: the new version of its target, or the name of what is new.
    # Empty for a refused command.
    result: str
    text: str
    rejected: Code | None = None
