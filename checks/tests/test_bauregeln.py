"""Self-test of the build-rule checks: every deliberate violation must be reported."""

import importlib.util
import sys
from pathlib import Path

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


def _write(root: Path, name: str, text: str = "") -> None:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_a_clean_tree_passes(tmp_path: Path) -> None:
    _write(tmp_path, "core/src/darkcad/store/ablage.py", "x = 1\n")
    _write(tmp_path, bauregeln.TOPIC_PROTO, PROTO)
    _write(tmp_path, bauregeln.TOPIC_GATEWAY, "TopicId::DarkcadStatus\n")
    _write(tmp_path, bauregeln.TOPIC_FRONTEND, "TopicId.DARKCAD_STATUS\n")
    assert bauregeln.check(tmp_path) == []


def test_a_catch_all_folder_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "frontend/src/features/darkcad/utils/format.ts")
    assert any("catch-all" in p for p in bauregeln.check(tmp_path))


def test_a_fourth_folder_level_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "gateway/src/a/b/c/d/mod.rs")
    assert any("deeper than 3" in p for p in bauregeln.check(tmp_path))


def test_generated_code_may_lie_deeper(tmp_path: Path) -> None:
    _write(tmp_path, "frontend/src/core/generated/darkbot/control/v1/stream_pb.ts")
    assert bauregeln.check(tmp_path) == []


def test_a_darkbot_project_outside_referenz_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "gateway/src/topics.rs", "// taken from the bsc status topic\n")
    _write(tmp_path, "referenz/kit/topics.rs", "// bsc\n")
    problems = bauregeln.check(tmp_path)
    assert len(problems) == 1
    assert "gateway/src/topics.rs:1" in problems[0]


def test_subscribe_is_not_a_darkbot_project(tmp_path: Path) -> None:
    _write(tmp_path, "gateway/src/ws.rs", "fn subscribe() {}\n")
    assert bauregeln.check(tmp_path) == []


def test_a_topic_missing_in_the_gateway_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, bauregeln.TOPIC_PROTO, PROTO)
    _write(tmp_path, bauregeln.TOPIC_GATEWAY, "// no topic bound\n")
    _write(tmp_path, bauregeln.TOPIC_FRONTEND, "TopicId.DARKCAD_STATUS\n")
    assert any("topic table of the gateway" in p for p in bauregeln.check(tmp_path))


def test_the_same_version_in_every_part_passes(tmp_path: Path) -> None:
    _write(tmp_path, "core/pyproject.toml", '[project]\nversion = "1.2.0"\n')
    _write(tmp_path, "gateway/Cargo.toml", '[package]\nversion = "1.2.0"\n')
    _write(tmp_path, "app/Cargo.toml", '[package]\nversion = "1.2.0"\n')
    _write(tmp_path, "frontend/package.json", '{"version": "1.2.0"}')
    assert bauregeln.check(tmp_path) == []


def test_a_part_with_another_version_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "core/pyproject.toml", '[project]\nversion = "1.2.0"\n')
    _write(tmp_path, "app/Cargo.toml", '[package]\nversion = "1.1.0"\n')
    problems = bauregeln.check(tmp_path)
    assert len(problems) == 1
    assert "different versions" in problems[0]
    assert "app/Cargo.toml 1.1.0" in problems[0]


def test_the_gateway_may_refer_to_its_product_module(tmp_path: Path) -> None:
    _write(tmp_path, "gateway/src/darkcad.rs", 'pub const ENV_PREFIX: &str = "DARKCAD_";\n')
    _write(tmp_path, "gateway/src/lib.rs", "pub mod darkcad;\nuse crate::darkcad::ENV_PREFIX;\n")
    _write(tmp_path, "gateway/src/main.rs", "use darkcad_gateway::darkcad::ENV_PREFIX;\n")
    _write(tmp_path, "gateway/src/hub.rs", "const TOPIC: TopicId = TopicId::DarkcadStatus;\n")
    assert bauregeln.check(tmp_path) == []


def test_the_product_in_a_generic_file_of_the_gateway_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "gateway/src/session.rs", 'const COOKIE: &str = "darkcad_session";\n')
    problems = bauregeln.check(tmp_path)
    assert problems == ["B7: gateway/src/session.rs:1 names the product outside darkcad.rs"]
