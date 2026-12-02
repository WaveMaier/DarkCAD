"""Self-test of the build-rule checks: every deliberate violation must be reported."""

import importlib.util
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "bauregeln", Path(__file__).parent.parent / "bauregeln.py"
)
assert _SPEC is not None and _SPEC.loader is not None
bauregeln = importlib.util.module_from_spec(_SPEC)
sys.modules["bauregeln"] = bauregeln
_SPEC.loader.exec_module(bauregeln)

PROTO = """enum TopicId {
  TOPIC_ID_UNSPECIFIED = 0;
  TOPIC_ID_DARKCAD_STATUS = 90;
}
"""


GATEWAY_TABLE = """pub const TOPICS: &[TopicSpec] = &[TopicSpec {
    id: TopicId::DarkcadStatus,
    class: TopicClass::State,
    project: ProjectId::Darkcad,
    wire_name: "darkcad.status",
    payload_type: "darkcad.v1.CoreStatus",
}];
"""
FRONTEND_TABLE = """export const TOPIC_TABLE: readonly TopicBinding[] = [
  {
    topic: TopicId.DARKCAD_STATUS,
    wireName: "darkcad.status",
    cls: TopicClass.STATE,
    project: ProjectId.DARKCAD,
    payloadType: "darkcad.v1.CoreStatus",
  },
];
"""


def _write(root: Path, name: str, text: str = "") -> None:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """The smallest tree that passes every check. Each test adds its one violation."""
    for root in bauregeln.SOURCE_ROOTS:
        (tmp_path / root).mkdir(parents=True)
    _write(tmp_path, bauregeln.TOPIC_PROTO, PROTO)
    _write(tmp_path, bauregeln.TOPIC_GATEWAY, GATEWAY_TABLE)
    _write(tmp_path, bauregeln.TOPIC_FRONTEND, FRONTEND_TABLE)
    for name, table in bauregeln.VERSION_TOML.items():
        _write(tmp_path, name, f'[{table}]\nversion = "1.2.0"\n')
    _write(tmp_path, bauregeln.VERSION_JSON, '{"version": "1.2.0"}')
    return tmp_path


def test_a_clean_tree_passes(repo: Path) -> None:
    _write(repo, "core/src/darkcad/store/ablage.py", "x = 1\n")
    assert bauregeln.check(repo) == []


def test_this_repository_passes() -> None:
    assert bauregeln.check(Path(__file__).resolve().parent.parent.parent) == []


@pytest.mark.parametrize(
    "missing",
    [
        "app/src",
        bauregeln.TOPIC_GATEWAY,
        bauregeln.TOPIC_FRONTEND,
        "app/Cargo.toml",
        "frontend/package.json",
    ],
)
def test_a_check_that_does_not_find_its_files_does_not_pass(repo: Path, missing: str) -> None:
    gone = repo / missing
    gone.rmdir() if gone.is_dir() else gone.unlink()
    assert bauregeln.check(repo) == [f"{missing} is missing: the checks cannot run"]


def test_a_catch_all_folder_is_reported(repo: Path) -> None:
    _write(repo, "frontend/src/features/darkcad/utils/format.ts")
    assert any("catch-all" in p for p in bauregeln.check(repo))


def test_a_fourth_folder_level_is_reported(repo: Path) -> None:
    _write(repo, "gateway/src/a/b/c/d/mod.rs")
    assert any("deeper than 3" in p for p in bauregeln.check(repo))


def test_generated_code_may_lie_deeper(repo: Path) -> None:
    _write(repo, "frontend/src/core/generated/darkbot/control/v1/stream_pb.ts")
    assert bauregeln.check(repo) == []


@pytest.mark.parametrize(
    "line",
    [
        "// taken from the bsc status topic",
        "TOPIC_ID_BSC_STATUS = 10;",
        "TopicId::Project0Status,",
        "PROJECT_ID_SOLANA = 3;",
        "import { BscQueryRequestSchema } from './x';",
        "let sniper_positions = 1;",
        "mod project_0;",
        "const darkNode = 1; // DarkNode",
    ],
)
def test_a_darkbot_project_outside_referenz_is_reported(repo: Path, line: str) -> None:
    _write(repo, "gateway/src/topics.rs", f"{line}\n")
    _write(repo, "referenz/kit/topics.rs", f"{line}\n")
    problems = bauregeln.check(repo)
    assert len(problems) == 1, problems
    assert "gateway/src/topics.rs:1" in problems[0]


@pytest.mark.parametrize(
    "line",
    ["fn subscribe() {}", "let projects = 0;", "// project 10 of 20", "unsubscribed.clear();"],
)
def test_what_only_looks_like_a_darkbot_project_is_not_reported(repo: Path, line: str) -> None:
    _write(repo, "gateway/src/ws.rs", f"{line}\n")
    assert bauregeln.check(repo) == []


def test_a_topic_missing_in_the_gateway_is_reported(repo: Path) -> None:
    _write(repo, bauregeln.TOPIC_GATEWAY, "// no topic bound\n")
    assert any("topic table of the gateway" in p for p in bauregeln.check(repo))


def test_a_topic_the_contract_does_not_know_is_reported(repo: Path) -> None:
    more = FRONTEND_TABLE.replace("DARKCAD_STATUS", "DARKCAD_PROJECTS")
    _write(repo, bauregeln.TOPIC_FRONTEND, FRONTEND_TABLE + more)
    assert any("topic table of the frontend" in p for p in bauregeln.check(repo))


@pytest.mark.parametrize(
    ("same", "other"),
    [
        ("darkcad.v1.CoreStatus", "darkcad.v1.Projects"),
        ('"darkcad.status"', '"darkcad.state"'),
        ("TopicClass.STATE", "TopicClass.EVENT"),
        ("ProjectId.DARKCAD", "ProjectId.OTHER"),
    ],
)
def test_a_topic_that_differs_between_gateway_and_frontend_is_reported(
    repo: Path, same: str, other: str
) -> None:
    assert same in FRONTEND_TABLE
    _write(repo, bauregeln.TOPIC_FRONTEND, FRONTEND_TABLE.replace(same, other))
    problems = bauregeln.check(repo)
    assert len(problems) == 1, problems
    assert "topic DARKCAD_STATUS" in problems[0]


def test_a_part_with_another_version_is_reported(repo: Path) -> None:
    _write(repo, "app/Cargo.toml", '[package]\nversion = "1.1.0"\n')
    problems = bauregeln.check(repo)
    assert len(problems) == 1
    assert "different versions" in problems[0]
    assert "app/Cargo.toml 1.1.0" in problems[0]


def test_the_gateway_may_refer_to_its_product_module(repo: Path) -> None:
    _write(repo, "gateway/src/lib.rs", "pub mod darkcad;\nuse crate::darkcad::ENV_PREFIX;\n")
    _write(repo, "gateway/src/main.rs", "use darkcad_gateway::darkcad::ENV_PREFIX;\n")
    _write(repo, "gateway/src/hub.rs", "const TOPIC: TopicId = TopicId::DarkcadStatus;\n")
    assert bauregeln.check(repo) == []


def test_the_product_in_a_generic_file_of_the_gateway_is_reported(repo: Path) -> None:
    _write(repo, "gateway/src/session.rs", 'const COOKIE: &str = "darkcad_session";\n')
    problems = bauregeln.check(repo)
    assert problems == ["B7: gateway/src/session.rs:1 names the product outside darkcad.rs"]
