"""What the interface shows (plan, section 5.6).

Small states are pushed: the feed hands a new picture to its listener whenever the storage or
the app data change, never on a timer. Lists are asked for, page by page. Nothing here decides
or writes.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from importlib.metadata import version as version_of

from darkcad.connectors.freecad import program
from darkcad.domain import version
from darkcad.domain.history import Entry
from darkcad.domain.project import Project, Revision, Rubrik
from darkcad.domain.rejection import Rejection
from darkcad.domain.report import RuleResult
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules, Rules, Scope
from darkcad.domain.status import CoreStatus
from darkcad.services import chat, clients, commands, history, projects, release, rules
from darkcad.services.projects import Listed
from darkcad.state import appdata, connection, sessions
from darkcad.state.sessions import Session
from darkcad.store import files, layout
from darkcad.store.ablage import ChangeWatch, StorageWatch, storage_state

# The server of the bridge DarkCAD carries, as the settings page names it.
_SERVER = "freecad-robust-mcp"


@dataclass(frozen=True)
class ProjectsState:
    version: str
    count: int


@dataclass(frozen=True)
class Part:
    """One part the AIs need for FreeCAD, with its place and whether it is there."""

    name: str
    place: str
    present: bool


@dataclass(frozen=True)
class Connection:
    freecad_connected: bool
    last_check: tuple[connection.Step, ...]
    sessions: tuple[Session, ...]
    # Project and revision that are active in FreeCAD.
    active: tuple[int, int] | None
    parts: tuple[Part, ...]
    bridge_address: str


@dataclass(frozen=True)
class ClientRow:
    key: str
    label: str
    state: clients.State
    connected_since: datetime | None


@dataclass(frozen=True)
class Shown:
    """Everything that is pushed, at one moment."""

    status: CoreStatus
    projects: ProjectsState
    rules: str
    connection: Connection
    clients: tuple[ClientRow, ...]
    ai: chat.AiShown


@dataclass(frozen=True)
class Detail:
    """One revision as its drawer shows it."""

    state: release.State
    folder: str
    inputs: dict[str, int]
    # Name and size of the model file; `None` as long as the revision has none.
    model: tuple[str, int] | None
    outputs: dict[str, int]
    rules: Rules
    rules_version: str
    open_points: list[tuple[RuleResult, str]]
    history_entries: int


# --- what is pushed ----------------------------------------------------------------------


def shown() -> Shown:
    root = appdata.storage_root()
    status = CoreStatus(version_of("darkcad"), storage_state(root))
    living = tuple(sessions.living())
    try:
        listed = projects.listing()
        about_rules = _rules_version()
    except Rejection:
        # The storage cannot be reached: the status says so, and there is nothing to list.
        listed, about_rules = [], ""
    return Shown(
        status,
        _projects_state(listed),
        about_rules,
        _connection(living),
        _clients(living),
        chat.shown(),
    )


def _projects_state(listed: list[tuple[Project, list[Listed]]]) -> ProjectsState:
    parts = {
        f"{one.revision.identifier}/{one.revision.project.rubrik.value}": (
            f"{int(one.locked)}/{one.changed.timestamp()}"
        )
        for _, revisions in listed
        for one in revisions
    }
    return ProjectsState(version.of_parts(parts) if listed else "", len(listed))


def _rules_version() -> str:
    scopes: list[Scope] = [RubrikRules(rubrik) for rubrik in Rubrik if rubrik.has_rules]
    scopes.append(DrawingRules())
    return version.of_parts({str(scope): rules.read(scope)[1] for scope in scopes})


def _connection(living: tuple[Session, ...]) -> Connection:
    active = sessions.active()
    freecad = program.location()
    door = appdata.mcp_program()
    parts = (
        Part("FreeCAD", str(freecad), program.headless().exists()),
        Part("MCP-Server", f"eingebaut: {_SERVER} {version_of(_SERVER)}", True),
        Part("DarkCAD-MCP", str(door), door.exists()),
    )
    return Connection(
        freecad_connected=program.bridge_answers(),
        last_check=tuple(connection.last()),
        sessions=living,
        active=(active.project, active.revision) if active is not None else None,
        parts=parts,
        bridge_address=program.bridge_address(),
    )


def _clients(living: tuple[Session, ...]) -> tuple[ClientRow, ...]:
    connected: dict[str, datetime] = {}
    for session in living:
        key = clients.key_of(session.who)
        if key is not None and (key not in connected or session.since < connected[key]):
            connected[key] = session.since
    rows = []
    for client in clients.clients():
        try:
            state = clients.state(client)
        except Rejection:
            # A configuration file that cannot be read: the door is not entered there.
            state = clients.State.MISSING
        rows.append(ClientRow(client.key, client.label, state, connected.get(client.key)))
    return tuple(rows)


class Feed:
    """Hands every new picture to a listener: once at start, then only on change."""

    def __init__(self, on_change: Callable[[], None] = lambda: None) -> None:
        # Called before every new look: who works on what has changed does so first.
        self._on_change = on_change
        # Read once: the watches and the picture always speak of the same folder.
        self._root = appdata.storage_root()
        # Higher with every start, so a receiver tells a restarted feed from an old one.
        self.generation = appdata.next_generation()
        self._listener: Callable[[Shown], None] | None = None
        self._lock = threading.Lock()
        self._last: Shown | None = None
        self._changes = ChangeWatch(self._publish)
        self._storage = (
            StorageWatch(self._root, self._storage_moved) if self._root is not None else None
        )

    def start(self, listener: Callable[[Shown], None]) -> None:
        """Hands the current picture to the listener and from then on every new one."""
        self._listener = listener
        # The watches are set up before the first look, so a change between the two is not lost.
        self._changes.start()
        self._watch()
        if self._storage is not None:
            self._storage.start()
        self._publish()

    def stop(self) -> None:
        """Ends the feed. The listener is not called any more after this returns."""
        if self._storage is not None:
            self._storage.stop()
        self._changes.stop()

    def _watch(self) -> None:
        app_data = appdata.app_data_dir()
        folders = [app_data, *([self._root] if self._root is not None else [])]
        # Locks come and go with every command and say nothing about what is shown.
        self._changes.watch(folders, leave_out=[app_data / "locks"])

    def _storage_moved(self) -> None:
        # The storage folder has appeared or disappeared: the watch inside it is set anew.
        self._watch()
        self._publish()

    def _publish(self) -> None:
        with self._lock:
            self._on_change()
            picture = shown()
            if picture == self._last or self._listener is None:
                return
            self._last = picture
            self._listener(picture)


# --- what is asked for -------------------------------------------------------------------


def project_list(offset: int, limit: int) -> tuple[list[tuple[Project, list[Listed]]], int]:
    """One page of the projects, the newest first, and how many there are."""
    listed = projects.listing()[::-1]
    return listed[offset : offset + limit], len(listed)


def revision_detail(revision: Revision) -> Detail:
    root = commands.root()
    folder = layout.revision_dir(root, revision)
    model = layout.model_file(root, revision)
    own_rules, own_version = rules.read(ProjectRules(revision))
    return Detail(
        state=release.state(revision),
        folder=f"{folder.relative_to(root).as_posix()}/",
        inputs=files.sizes(folder / layout.INPUTS),
        model=(model.name, model.stat().st_size) if model.is_file() else None,
        outputs=files.sizes(folder / layout.OUTPUTS),
        rules=own_rules,
        rules_version=own_version,
        open_points=release.open_points(revision),
        history_entries=len(history.read(revision)),
    )


def history_page(revision: Revision, offset: int, limit: int) -> tuple[list[Entry], int]:
    """The newest entries after skipping `offset` of them, the oldest of the page first."""
    entries = history.read(revision)
    end = max(len(entries) - offset, 0)
    return entries[max(end - limit, 0) : end], len(entries)


def rule_list(scope: Scope) -> tuple[Rules, str, bool]:
    """The rules of a rule file, their version, and whether the Rubrik is the open design."""
    if isinstance(scope, RubrikRules) and not scope.rubrik.has_rules:
        return (), "", True
    current, current_version = rules.read(scope)
    return current, current_version, False
