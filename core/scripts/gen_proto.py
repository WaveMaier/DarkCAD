"""Generate the Python protobuf code of the core from protocol/schemas.

  uv run python scripts/gen_proto.py            write src/darkcad/_gen
  uv run python scripts/gen_proto.py --check    fail when the committed code is not up to date

protoc writes imports relative to the schema root. The generated modules live inside the package
darkcad._gen, so those imports get that prefix. Every file is written with LF line ends, so the
check compares equal bytes on every system.
"""

import filecmp
import re
import sys
import tempfile
from pathlib import Path

from grpc_tools import protoc

CORE = Path(__file__).resolve().parent.parent
SCHEMAS = CORE.parent / "protocol" / "schemas"
TARGET = CORE / "src" / "darkcad" / "_gen"
PACKAGE = "darkcad._gen"
ROOTS = ("darkbot", "darkcad")
IMPORT = re.compile(rf"^(from|import) ({'|'.join(ROOTS)})\.", re.MULTILINE)


def generate(out: Path) -> None:
    files = sorted(str(p) for p in SCHEMAS.rglob("*.proto"))
    args = ["protoc", f"-I{SCHEMAS}", f"--python_out={out}", f"--pyi_out={out}", *files]
    if protoc.main(args) != 0:
        raise SystemExit("protoc failed")
    for module in sorted(out.rglob("*.py*")):
        text = module.read_text(encoding="utf-8")
        module.write_text(IMPORT.sub(rf"\1 {PACKAGE}.\2.", text), encoding="utf-8", newline="\n")
    for folder in sorted(p for p in (out, *out.rglob("*")) if p.is_dir()):
        (folder / "__init__.py").write_text("", encoding="utf-8", newline="\n")
    schema_id = (SCHEMAS.parent / "schema_id.txt").read_text(encoding="ascii").strip()
    (out / "schema.py").write_text(
        f'"""Schema id of the protobuf contract this code was generated from."""\n\n'
        f'SCHEMA_ID = "{schema_id}"\n',
        encoding="utf-8",
        newline="\n",
    )


def same(left: Path, right: Path) -> bool:
    if _files(left) != _files(right):
        return False
    return all(filecmp.cmp(left / name, right / name, shallow=False) for name in _files(left))


def _files(root: Path) -> list[str]:
    return sorted(
        str(path.relative_to(root))
        for path in root.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    )


def main() -> int:
    if "--check" in sys.argv:
        with tempfile.TemporaryDirectory() as scratch:
            generate(Path(scratch))
            if not same(Path(scratch), TARGET):
                print(
                    "src/darkcad/_gen is not up to date: run scripts/gen_proto.py", file=sys.stderr
                )
                return 1
        return 0
    if TARGET.exists():
        for old in sorted(TARGET.rglob("*"), reverse=True):
            old.unlink() if old.is_file() else old.rmdir()
    TARGET.mkdir(parents=True, exist_ok=True)
    generate(TARGET)
    return 0


if __name__ == "__main__":
    sys.exit(main())
