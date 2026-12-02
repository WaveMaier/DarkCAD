"""Only one place writes files (plan, section 4.5: no code outside `store` writes to the
storage folder). Everything else that has to write goes through `darkcad.store.files`."""

import ast
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "src" / "darkcad"
THE_ONE_PLACE = "store/files.py"
# Runs inside FreeCAD, as a program of its own, and writes the outputs FreeCAD makes.
INSIDE_FREECAD = "connectors/freecad/modell.py"
# Methods only a path has, and that change the file system.
PATH_WRITERS = {
    "write_text",
    "write_bytes",
    "mkdir",
    "unlink",
    "rmdir",
    "touch",
    "chmod",
    "symlink_to",
    "hardlink_to",
    "rename",
}
OS_WRITERS = {
    "remove",
    "unlink",
    "rename",
    "renames",
    "replace",
    "mkdir",
    "makedirs",
    "rmdir",
    "removedirs",
    "chmod",
    "chown",
    "link",
    "symlink",
    "truncate",
    "utime",
    "open",
    "write",
}
READ_MODES = {"r", "rb"}
# The one exception: the lock file of the operating system has to be opened by the one who
# holds the lock, and it lies in the app data, not in the storage folder.
ALLOWED = {("state/locks.py", "os.open")}


def _mode(call: ast.Call, position: int) -> object:
    """The mode a call of open is given, at its position or by name. Without one: reading."""
    given = [k.value for k in call.keywords if k.arg == "mode"] + call.args[position:][:1]
    if not given:
        return "r"
    return given[0].value if isinstance(given[0], ast.Constant) else None


def _write(call: ast.Call) -> str | None:
    """What a call writes with, if it is one of the ways to change the file system."""
    function = call.func
    if isinstance(function, ast.Name):
        return "open" if function.id == "open" and _mode(call, 1) not in READ_MODES else None
    if not isinstance(function, ast.Attribute):
        return None
    owner = function.value.id if isinstance(function.value, ast.Name) else ""
    name = function.attr
    # shutil.which only looks for a program; everything else of shutil copies, moves or removes.
    if (owner == "shutil" and name != "which") or (owner == "os" and name in OS_WRITERS):
        return f"{owner}.{name}"
    # A path is replaced by one other path; a text replaces one part by another.
    moves_a_path = name == "replace" and len(call.args) == 1
    opens_to_write = name == "open" and _mode(call, 0) not in READ_MODES
    return name if name in PATH_WRITERS or moves_a_path or opens_to_write else None


def _writes(tree: ast.AST) -> list[str]:
    calls = (node for node in ast.walk(tree) if isinstance(node, ast.Call))
    return [written for written in map(_write, calls) if written is not None]


def test_only_one_place_writes_files() -> None:
    writers = set()
    for path in sorted(SOURCE.rglob("*.py")):
        relative = path.relative_to(SOURCE).as_posix()
        if relative.startswith("_gen/") or relative in (THE_ONE_PLACE, INSIDE_FREECAD):
            continue
        for written in _writes(ast.parse(path.read_text(encoding="utf-8"))):
            writers.add((relative, written))
    assert writers == ALLOWED


def test_the_check_finds_every_way_to_write() -> None:
    planted = """
Path("a").write_text("x")
Path("a").open("w")
Path("a").open(mode="wb")
open("a", "ab")
os.replace("a", "b")
shutil.rmtree("a")
scratch.replace(target)
folder.mkdir(parents=True)
"""
    assert _writes(ast.parse(planted)) == [
        "write_text",
        "open",
        "open",
        "open",
        "os.replace",
        "shutil.rmtree",
        "replace",
        "mkdir",
    ]


def test_the_check_leaves_reading_and_texts_alone() -> None:
    harmless = """
Path("a").open("rb")
Path("a").open()
open("a")
text.replace("old", "new")
entries.remove(entry)
files.write(path, content)
os.close(handle)
"""
    assert _writes(ast.parse(harmless)) == []
