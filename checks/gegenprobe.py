"""Counter-check: a deliberate violation must turn its check red.

  python3 checks/gegenprobe.py             every case
  python3 checks/gegenprobe.py <word>...   only the cases whose name contains one of the words

For every machine check of the build rules (plan, section 4.7) that lives with its language, and
for every kind of test, this script plants one deliberate violation, runs the check and requires
that it fails and names the violation. What it planted is taken back, whatever happens. It needs
the tools of all parts: uv, npm and cargo.

The checks of checks/bauregeln.py have their counter-check in checks/tests.
"""

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# Lines of a failed check shown when it did not name the violation.
SHOWN_LINES = 30


@dataclass(frozen=True)
class Case:
    """One deliberate violation and the check that has to catch it."""

    name: str
    # The file that carries the violation, from the root of the repository.
    path: str
    # The content of a new file. In an existing file it is put behind `after`, at the end if
    # `after` is empty.
    text: str
    # The check: the directory it runs in and its command line.
    where: str
    check: tuple[str, ...]
    # What the failing check has to print.
    names: str
    after: str = ""


def _branches(line: str) -> str:
    """Eleven branches in a row: one more than every limit of ten allows."""
    return "".join(line.format(i=i) for i in range(11))


PYTHON_COMPLEX = (
    "def gegenprobe(n: int) -> int:\n"
    + _branches("    if n == {i}:\n        n += {i}\n")
    + "    return n\n"
)
TYPESCRIPT_COMPLEX = (
    "export function gegenprobe(n: number): number {{\n{branches}  return n;\n}}\n"
).format(branches=_branches("  if (n === {i}) n += {i};\n"))
# Clippy counts differently and allows more; twice the eleven branches are beyond its limit.
RUST_COMPLEX = ("\npub fn gegenprobe(mut n: u32) -> u32 {{\n{branches}    n\n}}\n").format(
    branches=_branches("    if n == {i} {{\n        n += 1;\n    }}\n") * 2
)

LINT_IMPORTS = ("uv", "run", "lint-imports")
RUFF = ("uv", "run", "ruff", "check", "src")
CLIPPY = ("cargo", "clippy", "--locked", "--all-targets", "--", "-D", "warnings")
COMPONENT = "frontend/src/features/darkcad/components/gegenprobe.ts"
GENERIC = "frontend/src/shared/gegenprobe.ts"

CASES = (
    # --- Build rules -----------------------------------------------------------------------
    Case(
        name="B1/B5 Kern: eine untere Schicht benutzt eine obere",
        path="core/src/darkcad/domain/gegenprobe.py",
        text="from darkcad.services import status\n\n__all__ = ['status']\n",
        where="core",
        check=LINT_IMPORTS,
        names="Schichten des Kerns BROKEN",
    ),
    Case(
        name="B1/B5 Kern: ein Zugang greift an den Aufgaben vorbei",
        path="core/src/darkcad/reporter/gegenprobe.py",
        text="from darkcad.state import appdata\n\n__all__ = ['appdata']\n",
        where="core",
        check=LINT_IMPORTS,
        names="Zugänge rufen nur die Aufgaben auf BROKEN",
    ),
    Case(
        name="B2 Kern: erzeugte Protobuf-Typen außerhalb der Zugänge",
        path="core/src/darkcad/services/gegenprobe.py",
        text="from darkcad._gen import schema\n\n__all__ = ['schema']\n",
        where="core",
        check=LINT_IMPORTS,
        names="Erzeugte Protobuf-Typen nur in den Zugängen BROKEN",
    ),
    Case(
        name="B2 Oberfläche: erzeugte Protobuf-Typen außerhalb von Echtzeitschicht und Adapter",
        path=COMPONENT,
        text='export * from "@/core/generated/darkcad/v1/status_pb";\n',
        where="frontend",
        check=("npm", "run", "lint:boundaries"),
        names="Generated protobuf types may only be imported",
    ),
    Case(
        name="B1/B7 Oberfläche: ein allgemeiner Teil benutzt ein Feature",
        path=GENERIC,
        text='export * from "@/features/darkcad/store/darkcadStore";\n',
        where="frontend",
        check=("npm", "run", "lint:boundaries"),
        names="core/ and shared/ import nothing from a feature",
    ),
    Case(
        name="B7 Oberfläche: ein allgemeiner Teil nennt das Produkt",
        path=GENERIC,
        text='export const product = "DarkCAD";\n',
        where="frontend",
        check=("npm", "run", "lint:generic"),
        names="names the product in a generic part",
    ),
    Case(
        name="B4 Oberfläche: ein Timer holt Daten",
        path=COMPONENT,
        text="export const timer = setInterval(() => undefined, 1000);\n",
        where="frontend",
        check=("npm", "run", "lint"),
        names="No timers for data",
    ),
    Case(
        name="B10 Kern: unbenutzter Import",
        path="core/src/darkcad/domain/gegenprobe.py",
        text="import os\n",
        where="core",
        check=RUFF,
        names="F401",
    ),
    Case(
        name="B10 Kern: unbenutzte Funktion",
        path="core/src/darkcad/domain/gegenprobe.py",
        text="def gegenprobe() -> None:\n    return None\n",
        where="core",
        check=("uv", "run", "vulture"),
        names="unused function 'gegenprobe'",
    ),
    Case(
        name="B10 Oberfläche: unbenutzte Variable",
        path=COMPONENT,
        text="const unused = 1;\nexport {};\n",
        where="frontend",
        check=("npm", "run", "type-check"),
        names="TS6133",
    ),
    Case(
        name="B10 Oberfläche: unbenutzter Export",
        path="frontend/src/features/darkcad/store/darkcadStore.ts",
        text="\nexport const gegenprobe = 1;\n",
        where="frontend",
        check=("npm", "run", "lint:unused"),
        names="gegenprobe",
    ),
    Case(
        name="B10 Gateway: unbenutzter Code",
        path="gateway/src/lib.rs",
        text="\nfn gegenprobe() {}\n",
        where="gateway",
        check=CLIPPY,
        names="function `gegenprobe` is never used",
    ),
    Case(
        name="B11 Kern: Komplexität über der Grenze",
        path="core/src/darkcad/domain/gegenprobe.py",
        text=PYTHON_COMPLEX,
        where="core",
        check=RUFF,
        names="C901",
    ),
    Case(
        name="B11 Oberfläche: Komplexität über der Grenze",
        path=COMPONENT,
        text=TYPESCRIPT_COMPLEX,
        where="frontend",
        check=("npm", "run", "lint"),
        names="has a complexity of",
    ),
    Case(
        name="B11 Gateway: Komplexität über der Grenze",
        path="gateway/src/lib.rs",
        text=RUST_COMPLEX,
        where="gateway",
        check=CLIPPY,
        names="cognitive complexity",
    ),
    Case(
        name="B15 Kern: Abhängigkeit ohne festgelegte Version",
        path="core/pyproject.toml",
        after="dependencies = [\n",
        text='    "tomli==2.0.1",\n',
        where="core",
        check=("uv", "sync", "--locked"),
        names="needs to be updated",
    ),
    Case(
        name="B15 Oberfläche: Abhängigkeit ohne festgelegte Version",
        path="frontend/package.json",
        after='"dependencies": {\n',
        text='    "left-pad": "1.3.0",\n',
        where="frontend",
        # Without --dry-run a passing check would rebuild node_modules.
        check=("npm", "ci", "--dry-run"),
        names="package.json and package-lock.json",
    ),
    Case(
        name="B15 Gateway: Abhängigkeit ohne festgelegte Version",
        path="gateway/Cargo.toml",
        after="[dependencies]\n",
        text='hex = "0.4"\n',
        where="gateway",
        check=("cargo", "metadata", "--locked", "--format-version", "1"),
        names="because --locked was passed",
    ),
    Case(
        name="Design: feste Farbe statt Variable",
        path="frontend/src/features/darkcad/components/gegenprobe.css",
        text=".gegenprobe{color:#ff0000}\n",
        where="frontend",
        check=("npm", "run", "lint:css"),
        names="raw hex colour",
    ),
    # --- One red test per kind of test -----------------------------------------------------
    Case(
        name="Testart pytest: ein roter Test",
        path="core/tests/test_gegenprobe.py",
        text='def test_red_on_purpose() -> None:\n    raise AssertionError("gegenprobe")\n',
        where="core",
        check=("uv", "run", "pytest", "tests/test_gegenprobe.py"),
        names="1 failed",
    ),
    Case(
        name="Testart vitest: ein roter Test",
        path="frontend/src/gegenprobe.test.ts",
        text='import { expect, it } from "vitest";\n\n'
        'it("is red on purpose", () => {\n  expect(1).toBe(2);\n});\n',
        where="frontend",
        check=("npx", "vitest", "run", "src/gegenprobe.test.ts"),
        names="1 failed",
    ),
    Case(
        name="Testart cargo test: ein roter Test",
        path="gateway/tests/gegenprobe.rs",
        text='#[test]\nfn red_on_purpose() {\n    panic!("gegenprobe");\n}\n',
        where="gateway",
        check=("cargo", "test", "--locked", "--test", "gegenprobe"),
        names="test result: FAILED",
    ),
    Case(
        name="Testart playwright: ein roter Test",
        path="frontend/tests/gegenprobe.spec.ts",
        text='import { expect, test } from "@playwright/test";\n\n'
        'test("is red on purpose", () => {\n  expect(1).toBe(2);\n});\n',
        where="frontend",
        check=("npx", "playwright", "test", "tests/gegenprobe.spec.ts", "--project=chromium"),
        names="1 failed",
    ),
)


def _planted(case: Case, before: bytes | None) -> bytes:
    if before is None:
        return case.text.encode()
    anchor = case.after.encode()
    if anchor not in before:
        raise SystemExit(f"{case.path} does not contain {case.after!r} any more")
    cut = before.index(anchor) + len(anchor) if anchor else len(before)
    return before[:cut] + case.text.encode() + before[cut:]


def problem(case: Case) -> str | None:
    """Plants the violation, runs the check and takes the violation back.

    Returns what is wrong with the check, or `None` when it caught the violation.
    """
    target = REPO / case.path
    before = target.read_bytes() if target.exists() else None
    program = shutil.which(case.check[0])
    if program is None:
        return f"{case.check[0]} is not installed"
    target.write_bytes(_planted(case, before))
    try:
        done = subprocess.run(
            [program, *case.check[1:]],
            cwd=REPO / case.where,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    finally:
        if before is None:
            target.unlink()
        else:
            target.write_bytes(before)
    if done.returncode == 0:
        return "the check passed although the violation was there"
    output = done.stdout + done.stderr
    if case.names not in output:
        shown = "\n".join(output.splitlines()[-SHOWN_LINES:])
        return f"the check failed without naming the violation ({case.names!r}):\n{shown}"
    return None


def main() -> int:
    words = sys.argv[1:]
    cases = [c for c in CASES if not words or any(word in c.name for word in words)]
    failed = 0
    for case in cases:
        wrong = problem(case)
        print(f"{'ROT ' if wrong is None else 'FEHLT'}  {case.name}", flush=True)
        if wrong is not None:
            failed += 1
            print(f"       {wrong}", file=sys.stderr, flush=True)
    print(
        f"Gegenprobe: {failed} von {len(cases)} Verstößen blieben unbemerkt"
        if failed
        else f"Gegenprobe: alle {len(cases)} Verstöße wurden bemerkt"
    )
    return 1 if failed or not cases else 0


if __name__ == "__main__":
    sys.exit(main())
