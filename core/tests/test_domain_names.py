"""The naming rule: the same names as the design template, and no name Windows cannot store."""

import json
from pathlib import Path

import pytest

from darkcad.domain import names
from darkcad.domain.rejection import Code, Rejection

TABLE = Path(__file__).resolve().parent.parent.parent / "protocol" / "golden" / "namen.json"


def test_the_rule_gives_the_names_of_the_template() -> None:
    rows = json.loads(TABLE.read_text(encoding="utf-8"))
    assert len(rows) > 20
    assert [names.clean_name(row["input"]) for row in rows] == [row["name"] for row in rows]


def test_a_name_is_written_in_one_unicode_form() -> None:
    assert names.project_name("Geha\u0308use") == "Gehäuse"


@pytest.mark.parametrize("text", ["", "   ", "---", '*?"'])
def test_an_input_without_a_name_is_rejected(text: str) -> None:
    with pytest.raises(Rejection) as rejected:
        names.project_name(text)
    assert rejected.value.code is Code.NAME_MISSING


@pytest.mark.parametrize(
    "text",
    ["Ende.", "a\u001cb", "a\u0085b", "x" * (names.MAX_NAME_LENGTH + 1)],
    ids=["trailing dot", "control character", "C1 control character", "too long"],
)
def test_a_name_windows_cannot_store_is_rejected(text: str) -> None:
    with pytest.raises(Rejection) as rejected:
        names.project_name(text)
    assert rejected.value.code is Code.NAME_INVALID
    assert rejected.value.text


def test_the_longest_name_is_accepted() -> None:
    assert names.project_name("x" * names.MAX_NAME_LENGTH) == "x" * names.MAX_NAME_LENGTH


def test_names_are_compared_whatever_their_case_and_unicode_form() -> None:
    assert names.same_name("Geha\u0308use", "GEHÄUSE")
    assert names.same_name("Halter", "halter")
    assert not names.same_name("Halter", "Halter-2")
