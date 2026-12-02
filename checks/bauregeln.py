"""Machine checks of the build rules from the plan, section 4.7.

  python3 checks/bauregeln.py            check this repository
  python3 checks/bauregeln.py <root>     check another tree (used by the self-test)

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

FOREIGN = re.compile(r"\b(bsc|sniper|project_?0|solana|darknode|marginfi)\b", re.IGNORECASE)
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
        for folder in _folders(root) if root.is_dir() else []:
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
            hit = FOREIGN.search(line)
            if hit:
                problems.append(
                    f"B7: {relative}:{number} names the DarkBot project '{hit.group(0)}'"
                )
    return problems


def generic_gateway(repo: Path) -> list[str]:
    """B7: outside its one product module the gateway does not name the product."""
    root = repo / GATEWAY_SOURCE
    problems = []
    for path in sorted(root.rglob("*.rs")) if root.is_dir() else []:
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
    """B12: the topic numbers of the contract, the gateway and the frontend are the same."""
    proto, gateway, frontend = (repo / p for p in (TOPIC_PROTO, TOPIC_GATEWAY, TOPIC_FRONTEND))
    if not (proto.is_file() and gateway.is_file() and frontend.is_file()):
        return []
    block = re.search(r"enum TopicId \{(.*?)\n\}", proto.read_text(encoding="utf-8"), re.DOTALL)
    names = dict(re.findall(r"(TOPIC_ID_[A-Z0-9_]+) = (\d+);", block.group(1) if block else ""))
    names.pop("TOPIC_ID_UNSPECIFIED", None)
    contract = {int(n) for n in names.values()}
    problems = []
    for label, path in (("gateway", gateway), ("frontend", frontend)):
        text = path.read_text(encoding="utf-8")
        bound = {
            int(names[f"TOPIC_ID_{camel_to_upper(n)}"])
            for n in re.findall(r"TopicId(?:::|\.)([A-Za-z0-9_]+)", text)
            if f"TOPIC_ID_{camel_to_upper(n)}" in names
        }
        if bound != contract:
            have, want = sorted(bound), sorted(contract)
            problems.append(f"B12: the topic table of the {label} has {have}, the contract {want}")
    return problems


def one_version(repo: Path) -> list[str]:
    """B12: core, gateway, app and frontend carry the same version number."""
    versions = {}
    for name, table in VERSION_TOML.items():
        if (repo / name).is_file():
            stated = tomllib.loads((repo / name).read_text(encoding="utf-8"))
            versions[name] = stated.get(table, {}).get("version")
    if (repo / VERSION_JSON).is_file():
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
    return [
        *flat_structure(repo),
        *no_foreign_projects(repo),
        *generic_gateway(repo),
        *same_topic_table(repo),
        *one_version(repo),
    ]


def main() -> int:
    repo = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    problems = check(repo)
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"Bauregeln: {len(problems)} Verstöße" if problems else "Bauregeln: in Ordnung")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
