"""Names of projects: the rule of the design template and what the storage needs beyond it."""

import re
import unicodedata

from darkcad.domain.rejection import Code, Rejection

# White space as the template's rule sees it (JavaScript `\s` and `trim`). Python's own notion
# differs: it counts U+001C to U+001F and U+0085 and leaves out U+FEFF.
_SPACE = "".join(
    chr(point)
    for point in (
        *range(0x09, 0x0E),
        0x20,
        0xA0,
        0x1680,
        *range(0x2000, 0x200B),
        0x2028,
        0x2029,
        0x202F,
        0x205F,
        0x3000,
        0xFEFF,
    )
)
_SEPARATORS = re.compile(f"[{_SPACE}_]+")
_FORBIDDEN = re.compile(r'[\\/:*?"<>|]')
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")

# Windows limits a whole path to 260 characters, and the name stands in it twice: in the folder
# of the project and in the file names of its outputs.
MAX_NAME_LENGTH = 60


def clean_name(text: str) -> str:
    """The name the template makes of an input: `cleanName` in design/vorlage.html."""
    name = _SEPARATORS.sub("-", text.strip(_SPACE))
    name = re.sub("-+", "-", _FORBIDDEN.sub("", name))
    return re.sub("^-|-$", "", name)


def project_name(text: str) -> str:
    """The name a project gets for an input, or the rejection that says why it gets none.

    The name is the template's, written in one Unicode form (NFC). Beyond the template, the core
    refuses what does not work as a folder name under Windows, so that a storage from the Mac can
    be used there unchanged.
    """
    name = unicodedata.normalize("NFC", clean_name(text))
    if not name:
        raise Rejection(Code.NAME_MISSING, "Projektname fehlt.")
    if _CONTROL.search(name):
        raise Rejection(Code.NAME_INVALID, "Der Projektname enthält ein Steuerzeichen.")
    if name.endswith("."):
        raise Rejection(Code.NAME_INVALID, "Der Projektname darf nicht mit einem Punkt enden.")
    if len(name) > MAX_NAME_LENGTH:
        raise Rejection(
            Code.NAME_INVALID,
            f"Der Projektname ist zu lang: {len(name)} Zeichen, erlaubt sind {MAX_NAME_LENGTH}.",
        )
    return name


def same_name(one: str, other: str) -> bool:
    """Whether two names are the same project name, whatever their case and Unicode form."""
    return _key(one) == _key(other)


def _key(name: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())
