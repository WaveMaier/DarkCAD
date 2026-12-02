"""The history of a revision: who did what and when, as Markdown that reads back unchanged.

Every entry is a heading and a fenced block:

    ## 2026-12-02T03:14:07+01:00 · Klartext · Claude Code

    ```
    Wand auf 1,2 mm verstärkt.
    ```

The fence is longer than any run of backticks in the text, so every text fits in unchanged.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from darkcad.domain import names

_HEADING = "## "
_FIELDS = " · "
_FENCE = re.compile(r"`{3,}")


class Kind(Enum):
    """What an entry is. The value is what stands in the file."""

    TEXT = "Klartext"
    # What the door writes without anybody asking: every call, every block of Python word for
    # word, every refusal, and a violation the check after Python has found.
    CALL = "Aufruf"
    PYTHON = "Python"
    REFUSAL = "Ablehnung"
    VIOLATION = "Verstoß"
    ORIGIN = "Herkunft"
    REPORT = "Prüfbericht"
    LOCK = "CAD Lock"
    UNLOCK = "Entsperrt"
    # The AI window: what the user wrote, with its attachments, what Claude answered, what
    # DarkCAD notes about a run, and a run that failed.
    PROMPT = "Auftrag"
    ATTACHMENT = "Anhang"
    ANSWER = "Antwort"
    NOTE = "Vermerk"
    FAILURE = "Fehler"


@dataclass(frozen=True)
class Entry:
    time: datetime
    kind: Kind
    who: str
    text: str


def entry(time: datetime, kind: Kind, who: str, text: str) -> Entry:
    """An entry as it is kept: the writer in one line.

    The time keeps its full precision: it alone puts the entries of several files in order.
    """
    return Entry(time, kind, " ".join(who.split()), text)


def file_name(started: datetime, who: str) -> str:
    """The history file of one writer: `<date>_<time>_<who>.md`."""
    return f"{started:%Y-%m-%d_%H-%M-%S}_{names.clean_name(who)}.md"


def render(entries: list[Entry]) -> str:
    return "".join(_render(e) for e in entries)


def _render(e: Entry) -> str:
    longest = max((len(run) for run in _FENCE.findall(e.text)), default=2)
    fence = "`" * (longest + 1)
    heading = _FIELDS.join((e.time.isoformat(), e.kind.value, e.who))
    return f"{_HEADING}{heading}\n\n{fence}\n{e.text}\n{fence}\n\n"


def parse(text: str) -> list[Entry]:
    """The entries of one history file. Lines outside of entries are skipped."""
    entries = []
    lines = iter(text.split("\n"))
    for line in lines:
        if not line.startswith(_HEADING):
            continue
        time, kind, who = line[len(_HEADING) :].split(_FIELDS, 2)
        fence = next((candidate for candidate in lines if candidate), "")
        body = []
        for content in lines:
            if content == fence:
                break
            body.append(content)
        entries.append(Entry(datetime.fromisoformat(time), Kind(kind), who, "\n".join(body)))
    return entries
