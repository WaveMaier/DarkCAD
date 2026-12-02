"""Versions: a short text that changes whenever the content it stands for changes.

A command names the version it has seen. If the content has changed since, by whatever hand, the
core refuses the command.
"""

import hashlib
from collections.abc import Mapping


def of(content: bytes) -> str:
    """The version of one content: its SHA-256."""
    return hashlib.sha256(content).hexdigest()


def of_parts(parts: Mapping[str, str]) -> str:
    """The version of something that consists of named parts, each with its own version."""
    listing = "".join(f"{name}\0{parts[name]}\n" for name in sorted(parts))
    return of(listing.encode())
