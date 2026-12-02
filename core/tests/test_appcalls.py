"""The entrance of the app: commands, queries and files as the gateway passes them on."""

import io
from collections.abc import Callable
from pathlib import Path

from darkcad import appcalls
from darkcad._gen.darkbot.control.v1 import commands_pb2
from darkcad._gen.darkcad.v1 import app_pb2
from darkcad.domain.command import Request

Ask = Callable[..., Request]


def command(
    action: str, params: bytes, request_id: str, expected: str = ""
) -> commands_pb2.CommandResponse:
    asked = commands_pb2.CommandRequest(
        request_id=request_id,
        action=action,
        params=params,
        expected=commands_pb2.ExpectedVersion(content_version=expected),
    )
    answer = io.BytesIO()
    appcalls.command(action, io.BytesIO(asked.SerializeToString()), answer)
    return commands_pb2.CommandResponse.FromString(answer.getvalue())


def query(**asked: object) -> app_pb2.QueryResponse:
    answer = io.BytesIO()
    request = app_pb2.QueryRequest(**asked)  # type: ignore[arg-type]
    appcalls.query(io.BytesIO(request.SerializeToString()), answer)
    return app_pb2.QueryResponse.FromString(answer.getvalue())


def test_the_interface_creates_a_project_adds_a_rule_and_a_file_and_sees_them(ablage: Path) -> None:
    new = app_pb2.CreateProjectParams(rubrik="Blech", name="Winkel").SerializeToString()
    created = command("darkcad.project.create", new, "test-00000001")
    assert created.status == commands_pb2.COMMAND_STATUS_ACCEPTED, created.detail
    # The same request once more: the same answer, no second project.
    assert command("darkcad.project.create", new, "test-00000001") == created

    listed = query(projects=app_pb2.ProjectsQuery()).projects
    assert (listed.total, listed.projects[0].name) == (1, "Winkel")
    assert listed.projects[0].revisions[0].identifier == "1_Winkel_Rev1.0"

    ref = app_pb2.RevisionRef(project=1)
    scope = app_pb2.RuleScope(project=ref)
    rule = app_pb2.RuleParams(scope=scope, text="Immer Messing.").SerializeToString()
    seen = query(rules=scope).rules.version
    assert command("darkcad.rule.add", rule, "test-00000002", seen).status == (
        commands_pb2.COMMAND_STATUS_ACCEPTED
    )
    # The version it has seen is old now: refused, with the reason for the interface.
    stale = command("darkcad.rule.add", rule, "test-00000003", seen)
    assert stale.reject_reason == commands_pb2.COMMAND_REJECT_REASON_VERSION_CONFLICT

    added = appcalls.add_file(1, 0, "../../Platine neu.step", "test-00000004", io.BytesIO(b"step"))
    assert commands_pb2.CommandResponse.FromString(added).status == (
        commands_pb2.COMMAND_STATUS_ACCEPTED
    )
    detail = query(revision=ref).revision
    assert [(f.name, f.size) for f in detail.inputs] == [("Platine neu.step", 4)]
    assert list(detail.rules.rules) == ["Immer Messing."]
    assert (detail.locked, detail.folder) == (False, "Projects/Blech/1_Winkel/Rev1.0/")
    assert [e.text for e in query(history=app_pb2.HistoryQuery(revision=ref)).history.entries][
        -1
    ].startswith("Datei in Inputs gelegt: Platine neu.step")

    shown = io.BytesIO()
    appcalls.read_file(1, 1, "inputs", "Platine neu.step", shown)
    assert shown.getvalue() == b"step"
    # Never a path: nothing outside the folder of the area is given out.
    outside = io.BytesIO()
    for name in ("../Rules/Projektregeln.md", "/etc/hosts", ""):
        try:
            appcalls.read_file(1, 1, "inputs", name, outside)
        except Exception as refused:
            assert "gibt es" in str(refused)
    assert outside.getvalue() == b""


def test_a_command_that_needs_the_app_is_refused_without_its_secret(ablage: Path) -> None:
    new = app_pb2.CreateProjectParams(rubrik="Blech", name="Winkel").SerializeToString()
    command("darkcad.project.create", new, "test-00000001")
    lock = app_pb2.RevisionParams(revision=app_pb2.RevisionRef(project=1)).SerializeToString()
    asked = commands_pb2.CommandRequest(
        request_id="test-00000002", action="darkcad.revision.lock", params=lock
    )
    answer = io.BytesIO()
    stdin = io.BytesIO(b"geraten\n" + asked.SerializeToString())
    appcalls.command("darkcad.revision.lock", stdin, answer)
    refused = commands_pb2.CommandResponse.FromString(answer.getvalue())
    assert refused.reject_reason == commands_pb2.COMMAND_REJECT_REASON_FORBIDDEN
    assert "Oberfläche" in refused.detail
