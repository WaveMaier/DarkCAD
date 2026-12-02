"""The entrance of the app: what the gateway calls for the interface (plan, section 4.1).

Every call is one fixed command line. A command comes as a `CommandRequest` on the standard
input and is answered with a `CommandResponse` on the standard output, a query likewise. So the
gateway passes bytes on and reads none of them. Secrets come over the standard input only.
"""

from collections.abc import Callable, Iterable
from datetime import datetime
from typing import BinaryIO

from darkcad._gen.darkbot.control.v1 import commands_pb2
from darkcad._gen.darkcad.v1 import app_pb2
from darkcad.domain.access import Login
from darkcad.domain.command import Receipt, Request
from darkcad.domain.door import Role
from darkcad.domain.history import Kind
from darkcad.domain.project import Revision
from darkcad.domain.project import rubrik as rubrik_of
from darkcad.domain.rejection import Code, Rejection
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules, Scope
from darkcad.domain.stand import OutputsState, ReportState
from darkcad.services import (
    chat,
    clients,
    door,
    overview,
    projects,
    release,
    revision_files,
    rules,
)

_REASONS = {
    Code.REQUEST_REUSED: commands_pb2.COMMAND_REJECT_REASON_IDEMPOTENCY_CONFLICT,
    Code.VERSION_CONFLICT: commands_pb2.COMMAND_REJECT_REASON_VERSION_CONFLICT,
    Code.APP_REQUIRED: commands_pb2.COMMAND_REJECT_REASON_FORBIDDEN,
    Code.WRONG_CREDENTIALS: commands_pb2.COMMAND_REJECT_REASON_FORBIDDEN,
    Code.WRONG_ARGUMENT: commands_pb2.COMMAND_REJECT_REASON_INVALID_PARAMS,
    Code.NAME_MISSING: commands_pb2.COMMAND_REJECT_REASON_INVALID_PARAMS,
    Code.NAME_INVALID: commands_pb2.COMMAND_REJECT_REASON_INVALID_PARAMS,
    Code.REQUEST_ID_INVALID: commands_pb2.COMMAND_REJECT_REASON_INVALID_PARAMS,
    Code.UNKNOWN_RUBRIK: commands_pb2.COMMAND_REJECT_REASON_RESOURCE_UNKNOWN,
    Code.UNKNOWN_PROJECT: commands_pb2.COMMAND_REJECT_REASON_RESOURCE_UNKNOWN,
    Code.UNKNOWN_REVISION: commands_pb2.COMMAND_REJECT_REASON_RESOURCE_UNKNOWN,
    Code.UNKNOWN_RULE: commands_pb2.COMMAND_REJECT_REASON_RESOURCE_UNKNOWN,
    Code.UNKNOWN_FILE: commands_pb2.COMMAND_REJECT_REASON_RESOURCE_UNKNOWN,
    Code.STORAGE_UNAVAILABLE: commands_pb2.COMMAND_REJECT_REASON_ENGINE_UNAVAILABLE,
    Code.CAD_UNREACHABLE: commands_pb2.COMMAND_REJECT_REASON_ENGINE_UNAVAILABLE,
}
_REPORT = {
    ReportState.NONE: app_pb2.REPORT_STATE_NONE,
    ReportState.VALID: app_pb2.REPORT_STATE_VALID,
    ReportState.OUTDATED: app_pb2.REPORT_STATE_OUTDATED,
}
_OUTPUTS = {
    OutputsState.NONE: app_pb2.OUTPUTS_STATE_NONE,
    OutputsState.CURRENT: app_pb2.OUTPUTS_STATE_CURRENT,
    OutputsState.OUTDATED: app_pb2.OUTPUTS_STATE_OUTDATED,
    OutputsState.CHANGED: app_pb2.OUTPUTS_STATE_CHANGED,
}
_ROLES = {app_pb2.ROLE_CONSTRUCTOR: Role.CONSTRUCTOR, app_pb2.ROLE_CHECKER: Role.CHECKER}
_ROLE_OF = {role: wire for wire, role in _ROLES.items()}
_CHAT_STATUS = {
    chat.Status.IDLE: app_pb2.AI_CHAT_STATUS_IDLE,
    chat.Status.WORKING: app_pb2.AI_CHAT_STATUS_WORKING,
    chat.Status.FAILED: app_pb2.AI_CHAT_STATUS_FAILED,
}
_ATTACHMENT_KIND = {
    chat.IMAGE: app_pb2.AI_ATTACHMENT_KIND_IMAGE,
    chat.TEXT: app_pb2.AI_ATTACHMENT_KIND_TEXT,
    chat.FILE: app_pb2.AI_ATTACHMENT_KIND_FILE,
}
# How a line of a conversation is shown, by the kind of its entry in the history.
_ITEM_KIND = {
    Kind.PROMPT: app_pb2.AI_ITEM_KIND_PROMPT,
    Kind.ANSWER: app_pb2.AI_ITEM_KIND_TEXT,
    Kind.CALL: app_pb2.AI_ITEM_KIND_TOOL,
    Kind.PYTHON: app_pb2.AI_ITEM_KIND_TOOL,
    Kind.REFUSAL: app_pb2.AI_ITEM_KIND_ERROR,
    Kind.VIOLATION: app_pb2.AI_ITEM_KIND_ERROR,
    Kind.FAILURE: app_pb2.AI_ITEM_KIND_ERROR,
}
# The largest page of a list, whatever a query asks for.
_MAX_PAGE = 500
# The actions that are accepted only from the running app: its secret is the first line.
WITH_SECRET = ("darkcad.revision.lock", "darkcad.revision.unlock")


def _now() -> datetime:
    return datetime.now().astimezone()


def _revision(ref: app_pb2.RevisionRef) -> Revision:
    return projects.find(ref.project, ref.revision or None)


def _scope(scope: app_pb2.RuleScope) -> Scope:
    match scope.WhichOneof("scope"):
        case "rubrik":
            return RubrikRules(rubrik_of(scope.rubrik))
        case "drawings":
            return DrawingRules()
        case "project":
            return ProjectRules(_revision(scope.project))
    raise Rejection(Code.WRONG_ARGUMENT, "Es fehlt, für wen die Regel gilt.")


# --- commands ----------------------------------------------------------------------------


def _accepted(asked: commands_pb2.CommandRequest, text: str, result: str = "") -> bytes:
    return commands_pb2.CommandResponse(
        status=commands_pb2.COMMAND_STATUS_ACCEPTED,
        command_id=asked.request_id,
        request_id=asked.request_id,
        detail=text,
        persisted=commands_pb2.ExpectedVersion(content_version=result),
        phase=commands_pb2.COMMAND_PHASE_COMPLETED,
    ).SerializeToString()


def _rejected(request_id: str, code: Code, text: str) -> bytes:
    return commands_pb2.CommandResponse(
        status=commands_pb2.COMMAND_STATUS_REJECTED,
        request_id=request_id,
        reject_reason=_REASONS.get(code, commands_pb2.COMMAND_REJECT_REASON_GATE_BLOCKED),
        detail=text,
        phase=commands_pb2.COMMAND_PHASE_FAILED,
    ).SerializeToString()


def _answered(asked: commands_pb2.CommandRequest, receipt: Receipt) -> bytes:
    if receipt.rejected is not None:
        return _rejected(asked.request_id, receipt.rejected, receipt.text)
    return _accepted(asked, receipt.text, receipt.result)


def _create_project(asked: commands_pb2.CommandRequest, request: Request, _secret: str) -> bytes:
    params = app_pb2.CreateProjectParams.FromString(asked.params)
    return _answered(asked, projects.create(params.rubrik, params.name, request))


def _create_revision(asked: commands_pb2.CommandRequest, request: Request, _secret: str) -> bytes:
    source = _revision(app_pb2.RevisionParams.FromString(asked.params).revision)
    return _answered(asked, projects.create_revision(source, request, _now()))


def _rule(
    edit: Callable[[Scope, app_pb2.RuleParams, Request], Receipt],
) -> Callable[[commands_pb2.CommandRequest, Request, str], bytes]:
    def run(asked: commands_pb2.CommandRequest, request: Request, _secret: str) -> bytes:
        params = app_pb2.RuleParams.FromString(asked.params)
        return _answered(asked, edit(_scope(params.scope), params, request))

    return run


def _open_in_freecad(asked: commands_pb2.CommandRequest, _request: Request, _secret: str) -> bytes:
    revision = _revision(app_pb2.RevisionParams.FromString(asked.params).revision)
    door.open_in_freecad(revision)
    return _accepted(asked, f"In FreeCAD geöffnet: {revision.identifier}")


def _connect(asked: commands_pb2.CommandRequest, _request: Request, _secret: str) -> bytes:
    ref = app_pb2.RevisionParams.FromString(asked.params).revision
    steps = door.check_connection(_revision(ref) if ref.project else None)
    failed = next((step for step in steps if not step.passed), None)
    if failed is not None:
        return _rejected(asked.request_id, Code.CAD_UNREACHABLE, f"{failed.name}: {failed.text}")
    return _accepted(asked, "FreeCAD verbunden")


def _lock(asked: commands_pb2.CommandRequest, request: Request, secret: str) -> bytes:
    revision = _revision(app_pb2.RevisionParams.FromString(asked.params).revision)
    return _answered(asked, release.lock(revision, secret, request, _now()))


def _unlock(asked: commands_pb2.CommandRequest, request: Request, secret: str) -> bytes:
    params = app_pb2.UnlockParams.FromString(asked.params)
    login = Login(params.user, params.password)
    receipt = release.unlock(_revision(params.revision), secret, login, request, _now())
    return _answered(asked, receipt)


def _enter_client(asked: commands_pb2.CommandRequest, request: Request, _secret: str) -> bytes:
    client = clients.find(app_pb2.ClientParams.FromString(asked.params).key)
    return _answered(asked, clients.enter_once(client, request))


def _ai_create(asked: commands_pb2.CommandRequest, request: Request, _secret: str) -> bytes:
    params = app_pb2.AiChatCreateParams.FromString(asked.params)
    if params.role not in _ROLES:
        raise Rejection(Code.WRONG_ARGUMENT, "Die Rolle fehlt: Konstrukteur oder Prüfer.")
    revision = _revision(params.revision)
    return _answered(asked, chat.create(revision, _ROLES[params.role], request, _now()))


def _ai_set(asked: commands_pb2.CommandRequest, request: Request, _secret: str) -> bytes:
    params = app_pb2.AiChatSetParams.FromString(asked.params)
    match params.WhichOneof("change"):
        case "archived":
            receipt = chat.archive(params.chat_id, request, _now())
        case "model":
            receipt = chat.change(params.chat_id, request, _now(), model=params.model)
        case _:
            receipt = chat.change(params.chat_id, request, _now(), title=params.title)
    return _answered(asked, receipt)


def _ai_prompt(asked: commands_pb2.CommandRequest, request: Request, _secret: str) -> bytes:
    params = app_pb2.AiPromptParams.FromString(asked.params)
    return _answered(asked, chat.prompt(params.chat_id, params.text, request, _now()))


def _ai_stop(asked: commands_pb2.CommandRequest, _request: Request, _secret: str) -> bytes:
    return _accepted(asked, chat.stop(app_pb2.AiChatParams.FromString(asked.params).chat_id))


def _ai_remove(asked: commands_pb2.CommandRequest, request: Request, _secret: str) -> bytes:
    params = app_pb2.AiChatParams.FromString(asked.params)
    receipt = chat.remove_attachment(params.chat_id, params.attachment, request, _now())
    return _answered(asked, receipt)


def _ai_sign(direction: str) -> Callable[[commands_pb2.CommandRequest, Request, str], bytes]:
    def run(asked: commands_pb2.CommandRequest, _request: Request, _secret: str) -> bytes:
        return _accepted(asked, chat.sign(direction))

    return run


_ACTIONS: dict[str, Callable[[commands_pb2.CommandRequest, Request, str], bytes]] = {
    "darkcad.project.create": _create_project,
    "darkcad.revision.create": _create_revision,
    "darkcad.rule.add": _rule(lambda scope, p, request: rules.add(scope, p.text, request)),
    "darkcad.rule.change": _rule(
        lambda scope, p, request: rules.change(scope, p.number, p.text, request)
    ),
    "darkcad.rule.delete": _rule(lambda scope, p, request: rules.remove(scope, p.number, request)),
    "darkcad.freecad.open": _open_in_freecad,
    "darkcad.freecad.connect": _connect,
    "darkcad.revision.lock": _lock,
    "darkcad.revision.unlock": _unlock,
    "darkcad.client.enter": _enter_client,
    "darkcad.ai.chat.create": _ai_create,
    "darkcad.ai.chat.set": _ai_set,
    "darkcad.ai.prompt": _ai_prompt,
    "darkcad.ai.stop": _ai_stop,
    "darkcad.ai.attachment.remove": _ai_remove,
    "darkcad.ai.login": _ai_sign("login"),
    "darkcad.ai.logout": _ai_sign("logout"),
}
ACTIONS = tuple(_ACTIONS)


def command(action: str, stdin: BinaryIO, stdout: BinaryIO) -> None:
    """Runs one command of the interface and writes its answer."""
    secret = stdin.readline().decode("utf-8").rstrip("\r\n") if action in WITH_SECRET else ""
    asked = commands_pb2.CommandRequest.FromString(stdin.read())
    request = Request(asked.request_id, asked.expected.content_version or None)
    try:
        if asked.action != action:
            raise Rejection(Code.WRONG_ARGUMENT, "Der Befehl passt nicht zu seinem Aufruf.")
        answer = _ACTIONS[action](asked, request, secret)
    except Rejection as refused:
        answer = _rejected(asked.request_id, refused.code, refused.text)
    stdout.write(answer)


# --- queries -----------------------------------------------------------------------------


def _project_list(asked: app_pb2.ProjectsQuery) -> app_pb2.QueryResponse:
    page, total = overview.project_list(asked.offset, min(asked.limit or _MAX_PAGE, _MAX_PAGE))
    rows = [
        app_pb2.ProjectRow(
            number=project.number,
            rubrik=project.rubrik.value,
            name=project.name,
            revisions=[
                app_pb2.RevisionRow(
                    number=one.revision.number,
                    identifier=one.revision.identifier,
                    locked=one.locked,
                    changed_unix_s=int(one.changed.timestamp()),
                )
                for one in revisions
            ],
        )
        for project, revisions in page
    ]
    return app_pb2.QueryResponse(projects=app_pb2.ProjectList(projects=rows, total=total))


def _file_rows(sizes: dict[str, int]) -> list[app_pb2.FileRow]:
    return [app_pb2.FileRow(name=name, size=size) for name, size in sizes.items()]


def _revision_detail(ref: app_pb2.RevisionRef) -> app_pb2.QueryResponse:
    revision = _revision(ref)
    detail = overview.revision_detail(revision)
    points = [
        app_pb2.ReportPoint(
            rules=point.rules,
            number=point.number,
            rule=rule,
            result=point.result.value,
            reason=point.reason,
            measured=point.measured,
        )
        for point, rule in detail.open_points
    ]
    model = dict([detail.model]) if detail.model is not None else {}
    shown = app_pb2.RevisionDetail(
        revision=app_pb2.RevisionRef(project=revision.project.number, revision=revision.number),
        identifier=revision.identifier,
        rubrik=revision.project.rubrik.value,
        folder=detail.folder,
        locked=detail.state.locked,
        version=detail.state.version,
        report=_REPORT[detail.state.report],
        outputs_state=_OUTPUTS[detail.state.outputs],
        inputs=_file_rows(detail.inputs),
        model=next(iter(_file_rows(model)), None),
        outputs=_file_rows(detail.outputs),
        rules=app_pb2.RuleList(rules=detail.rules, version=detail.rules_version),
        open_points=points,
        history_entries=detail.history_entries,
    )
    return app_pb2.QueryResponse(revision=shown)


def _history_page(asked: app_pb2.HistoryQuery) -> app_pb2.QueryResponse:
    limit = min(asked.limit or _MAX_PAGE, _MAX_PAGE)
    page, total = overview.history_page(_revision(asked.revision), asked.offset, limit)
    entries = [
        app_pb2.HistoryEntry(
            who=entry.who,
            time_unix_s=int(entry.time.timestamp()),
            kind=entry.kind.value,
            text=entry.text,
        )
        for entry in page
    ]
    return app_pb2.QueryResponse(history=app_pb2.HistoryPage(entries=entries, total=total))


def _rule_list(asked: app_pb2.RuleScope) -> app_pb2.QueryResponse:
    current, current_version, free = overview.rule_list(_scope(asked))
    listed = app_pb2.RuleList(rules=current, version=current_version, free=free)
    return app_pb2.QueryResponse(rules=listed)


def _attachments(attached: Iterable[chat.Attachment]) -> list[app_pb2.AiAttachment]:
    return [
        app_pb2.AiAttachment(name=a.name, kind=_ATTACHMENT_KIND[a.kind], size=a.size)
        for a in attached
    ]


def _ai_chat(one: chat.Chat) -> app_pb2.AiChat:
    return app_pb2.AiChat(
        chat_id=one.id,
        title=one.title,
        role=_ROLE_OF[one.role],
        revision=app_pb2.RevisionRef(project=one.project, revision=one.revision),
        status=_CHAT_STATUS[one.status],
        updated_unix_s=int(one.updated.timestamp()),
        model=one.model,
    )


def _ai_chats(asked: app_pb2.AiChatsQuery) -> app_pb2.QueryResponse:
    listed = [_ai_chat(one) for one in chat.of_revision(_revision(asked.revision))]
    return app_pb2.QueryResponse(ai_chats=app_pb2.AiChatList(chats=listed))


def _ai_transcript(asked: app_pb2.AiTranscriptQuery) -> app_pb2.QueryResponse:
    limit = min(asked.limit or _MAX_PAGE, _MAX_PAGE)
    page, total, pending = chat.transcript(asked.chat_id, asked.offset, limit)
    items = [
        app_pb2.AiItem(
            kind=_ITEM_KIND.get(item.entry.kind, app_pb2.AI_ITEM_KIND_NOTE),
            text=item.entry.text,
            time_unix_s=int(item.entry.time.timestamp()),
            attachments=_attachments(item.attachments),
        )
        for item in page
    ]
    shown = app_pb2.AiTranscript(items=items, total=total, pending=_attachments(pending))
    return app_pb2.QueryResponse(ai_transcript=shown)


def query(stdin: BinaryIO, stdout: BinaryIO) -> None:
    """Answers one query of the interface."""
    asked = app_pb2.QueryRequest.FromString(stdin.read())
    try:
        match asked.WhichOneof("query"):
            case "projects":
                answer = _project_list(asked.projects)
            case "revision":
                answer = _revision_detail(asked.revision)
            case "history":
                answer = _history_page(asked.history)
            case "rules":
                answer = _rule_list(asked.rules)
            case "ai_chats":
                answer = _ai_chats(asked.ai_chats)
            case "ai_transcript":
                answer = _ai_transcript(asked.ai_transcript)
            case _:
                raise Rejection(Code.WRONG_ARGUMENT, "Diese Abfrage gibt es nicht.")
    except Rejection as refused:
        answer = app_pb2.QueryResponse(rejected=refused.text)
    stdout.write(answer.SerializeToString())


# --- files -------------------------------------------------------------------------------


def read_file(project: int, revision: int, area: str, name: str, stdout: BinaryIO) -> None:
    """Writes one file of a revision to the standard output, for the preview."""
    stdout.write(revision_files.read(projects.find(project, revision or None), area, name))


def add_file(project: int, revision: int, name: str, request_id: str, stdin: BinaryIO) -> bytes:
    """Puts the content of the standard input into Inputs/ and returns the answer."""
    asked = commands_pb2.CommandRequest(request_id=request_id)
    try:
        target = projects.find(project, revision or None)
        receipt = revision_files.add_input(target, name, stdin.read(), Request(request_id), _now())
    except Rejection as refused:
        return _rejected(request_id, refused.code, refused.text)
    return _answered(asked, receipt)


def read_attachment(chat_id: str, name: str, stdout: BinaryIO) -> None:
    """Writes a picture or a text of a conversation to the standard output."""
    stdout.write(chat.read_attachment(chat_id, name))


def add_attachment(chat_id: str, name: str, request_id: str, stdin: BinaryIO) -> bytes:
    """Takes the content of the standard input as an attachment for the next message."""
    asked = commands_pb2.CommandRequest(request_id=request_id)
    try:
        content = stdin.read()
        receipt = chat.add_attachment(chat_id, name, content, Request(request_id), _now())
    except Rejection as refused:
        return _rejected(request_id, refused.code, refused.text)
    return _answered(asked, receipt)
