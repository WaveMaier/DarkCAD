"""Machine checks of the build rules from the plan, section 4.7.

  python3 checks/bauregeln.py

Checked here: B7 (no reference to a DarkBot project outside referenz/, and the gateway names the
product only in its one product module), B8 (flat structure, no catch-all folders) and B12 (the
topic table is the same at its three places, and all parts carry the same version number). The
other machine checks live with their language: import rules, generated types, complexity, unused
code.
"""

import json
import re
import sys
import tomllib
from pathlib import Path

SOURCE_ROOTS = ("core/src/darkcad", "gateway/src", "frontend/src", "app/src")
MAX_DEPTH = 3
CATCH_ALL = {"utils", "util", "helpers", "helper", "common", "misc", "shared_utils"}
GENERATED = {"_gen", "generated"}
SKIPPED = {"node_modules", "target", "dist", ".venv", "__pycache__", ".git"}

# The names of the DarkBot projects. They are looked for as words inside identifiers as well:
# TOPIC_ID_BSC_STATUS, BscQueryRequest and sniper_positions all name one.
FOREIGN = {"bsc", "sniper", "solana", "darknode", "marginfi"}
# Project_0 has no word of its own: it is found by its spellings as one identifier.
FOREIGN_NUMBERED = re.compile(r"project_?0(?![0-9])", re.IGNORECASE)
# The words of a line: runs of capitals, a word with at most one leading capital, a number.
WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
CODE = {
    ".py",
    ".rs",
    ".ts",
    ".tsx",
    ".js",
    ".mjs",
    ".proto",
    ".toml",
    ".json",
    ".yml",
    ".yaml",
    ".css",
    ".html",
}
# The frozen template and its stylesheet name their origin in comments. They stay byte for byte.
FOREIGN_EXEMPT = {
    "DarkCAD.html",
    "frontend/src/shared/ui/graphite/tokens.css",
    "frontend/src/shared/ui/graphite/v8.css",
    "checks/bauregeln.py",
}
FOREIGN_EXEMPT_ROOTS = ("referenz", "design", "checks/tests")

# The one file of the gateway that holds everything about the product, and how the other files
# may refer to it: as the path to that module, as the crate, as the generated names of its topics.
GATEWAY_SOURCE = "gateway/src"
GATEWAY_PRODUCT = "darkcad.rs"
PRODUCT = re.compile(r"darkcad", re.IGNORECASE)
PRODUCT_PATH = re.compile(
    r"\bcrate::darkcad\b|\bdarkcad_gateway(?:::darkcad)?\b|\bmod darkcad;"
    r"|\b(?:TopicId|ProjectId)::Darkcad\w*"
)

TOPIC_PROTO = "protocol/schemas/darkbot/control/v1/topics.proto"
TOPIC_GATEWAY = "gateway/src/darkcad.rs"
TOPIC_FRONTEND = "frontend/src/core/realtime/topicTable.ts"

# One entry of the topic table as gateway and frontend write it. Both give the same five values.
ENTRY_GATEWAY = re.compile(
    r"id: TopicId::(?P<topic>\w+),\s*class: TopicClass::(?P<cls>\w+),"
    r"\s*project: ProjectId::(?P<project>\w+),"
    r'\s*wire_name: "(?P<wire>[^"]*)",\s*payload_type: "(?P<payload>[^"]*)"'
)
ENTRY_FRONTEND = re.compile(
    r'topic: TopicId\.(?P<topic>\w+),\s*wireName: "(?P<wire>[^"]*)",'
    r"\s*cls: TopicClass\.(?P<cls>\w+),\s*project: ProjectId\.(?P<project>\w+),"
    r'\s*payloadType: "(?P<payload>[^"]*)"'
)

# Where each part states its version: the file and the table that holds the key "version".
VERSION_TOML = {
    "core/pyproject.toml": "project",
    "gateway/Cargo.toml": "package",
    "app/Cargo.toml": "package",
}
VERSION_JSON = "frontend/package.json"


def _folders(root: Path) -> list[Path]:
    found = []
    for folder in sorted(p for p in root.rglob("*") if p.is_dir()):
        parts = folder.relative_to(root).parts
        if not SKIPPED.intersection(parts) and not GENERATED.intersection(parts):
            found.append(folder)
    return found


def flat_structure(repo: Path) -> list[str]:
    """B8: at most three folder levels below a source root, and no catch-all folder."""
    problems = []
    for name in SOURCE_ROOTS:
        root = repo / name
        for folder in _folders(root):
            relative = folder.relative_to(root)
            if len(relative.parts) > MAX_DEPTH:
                problems.append(
                    f"B8: {name}/{relative.as_posix()} lies deeper than {MAX_DEPTH} levels"
                )
            if folder.name.lower() in CATCH_ALL:
                problems.append(f"B8: {name}/{relative.as_posix()} is a catch-all folder")
    return problems


def no_foreign_projects(repo: Path) -> list[str]:
    """B7: no code file outside referenz/ names a project of DarkBot."""
    problems = []
    for path in sorted(p for p in repo.rglob("*") if p.is_file() and p.suffix in CODE):
        relative = path.relative_to(repo).as_posix()
        if SKIPPED.intersection(path.relative_to(repo).parts) or relative in FOREIGN_EXEMPT:
            continue
        if relative.startswith(tuple(f"{root}/" for root in FOREIGN_EXEMPT_ROOTS)):
            continue
        if path.name in {"package-lock.json", "Cargo.lock", "uv.lock"}:
            continue
        for number, line in enumerate(
            path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
        ):
            hit = foreign_project(line)
            if hit:
                problems.append(f"B7: {relative}:{number} names the DarkBot project '{hit}'")
    return problems


def foreign_project(line: str) -> str | None:
    """The DarkBot project a line names, also inside an identifier."""
    words = [word.lower() for word in WORD.findall(line)]
    # A name may be written as two words (DarkNode): each word is tried with its neighbour too.
    for word, following in zip(words, [*words[1:], ""], strict=False):
        hit = next((name for name in (word, word + following) if name in FOREIGN), None)
        if hit:
            return hit
    numbered = FOREIGN_NUMBERED.search(line)
    return numbered.group(0) if numbered else None


def generic_gateway(repo: Path) -> list[str]:
    """B7: outside its one product module the gateway does not name the product."""
    problems = []
    for path in sorted((repo / GATEWAY_SOURCE).rglob("*.rs")):
        relative = path.relative_to(repo).as_posix()
        if path.name == GATEWAY_PRODUCT:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if PRODUCT.search(PRODUCT_PATH.sub("", line)):
                problems.append(
                    f"B7: {relative}:{number} names the product outside {GATEWAY_PRODUCT}"
                )
    return problems


def same_topic_table(repo: Path) -> list[str]:
    """B12: the topic table of the gateway and of the frontend say the same, for every topic of
    the contract: class, project, wire name and payload type."""
    proto = (repo / TOPIC_PROTO).read_text(encoding="utf-8")
    block = re.search(r"enum TopicId \{(.*?)\n\}", proto, re.DOTALL)
    names = set(re.findall(r"TOPIC_ID_([A-Z0-9_]+) = \d+;", block.group(1) if block else ""))
    names.discard("UNSPECIFIED")
    tables = {
        "gateway": _entries(repo / TOPIC_GATEWAY, ENTRY_GATEWAY),
        "frontend": _entries(repo / TOPIC_FRONTEND, ENTRY_FRONTEND),
    }
    problems = [
        f"B12: the topic table of the {part} has {sorted(table)}, the contract {sorted(names)}"
        for part, table in tables.items()
        if set(table) != names
    ]
    for topic in sorted(set(tables["gateway"]) & set(tables["frontend"])):
        gateway, frontend = tables["gateway"][topic], tables["frontend"][topic]
        if gateway != frontend:
            problems.append(
                f"B12: topic {topic}: the gateway says {gateway}, the frontend {frontend}"
            )
    return problems


def _entries(table: Path, entry: re.Pattern[str]) -> dict[str, tuple[str, ...]]:
    """The entries of a topic table by the name of their topic, each as (class, project, wire
    name, payload type)."""
    found = {}
    for match in entry.finditer(table.read_text(encoding="utf-8")):
        cls, project = camel_to_upper(match["cls"]), camel_to_upper(match["project"])
        found[camel_to_upper(match["topic"])] = (cls, project, match["wire"], match["payload"])
    return found


def one_version(repo: Path) -> list[str]:
    """B12: core, gateway, app and frontend carry the same version number."""
    versions = {}
    for name, table in VERSION_TOML.items():
        stated = tomllib.loads((repo / name).read_text(encoding="utf-8"))
        versions[name] = stated.get(table, {}).get("version")
    stated = json.loads((repo / VERSION_JSON).read_text(encoding="utf-8"))
    versions[VERSION_JSON] = stated.get("version")
    if len(set(versions.values())) > 1:
        stated = ", ".join(f"{name} {version}" for name, version in versions.items())
        return [f"B12: the parts carry different versions: {stated}"]
    return []


def camel_to_upper(name: str) -> str:
    """DarkcadStatus or DARKCAD_STATUS -> DARKCAD_STATUS."""
    if name.isupper() or "_" in name:
        return name.upper()
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


def check(repo: Path) -> list[str]:
    # A check that does not find its files must not pass: it says so and the others still run.
    needed = (
        *SOURCE_ROOTS,
        TOPIC_PROTO,
        TOPIC_GATEWAY,
        TOPIC_FRONTEND,
        *VERSION_TOML,
        VERSION_JSON,
    )
    missing = [
        f"{name} is missing: the checks cannot run" for name in needed if not (repo / name).exists()
    ]
    if missing:
        return missing
    return [
        *flat_structure(repo),
        *no_foreign_projects(repo),
        *generic_gateway(repo),
        *same_topic_table(repo),
        *one_version(repo),
    ]


def main() -> int:
    problems = check(Path(__file__).resolve().parent.parent)
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"Bauregeln: {len(problems)} Verstöße" if problems else "Bauregeln: in Ordnung")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
