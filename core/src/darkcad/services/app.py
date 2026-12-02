"""What happens when the app starts and ends, and who may unlock."""

from darkcad.domain.access import Login
from darkcad.domain.rejection import Code, Rejection
from darkcad.services import projects, release
from darkcad.state import access, appdata, doorcopy, locks, operations, receipts


def ready() -> None:
    """Refuses to work on app data that a newer version of DarkCAD has written."""
    appdata.check_format()


def started(secret_sha256: str | None) -> None:
    """The app has started: from now on its secret counts, and nothing stays half done."""
    if secret_sha256:
        access.app_started(secret_sha256)
    # The entries of the AIs point to a copy of this program outside of the app.
    doorcopy.refresh()
    receipts.prune()
    for name in operations.names():
        numbers = locks.revision_of(name)
        if numbers is None:
            continue
        try:
            revision = projects.find(*numbers)
        except Rejection:
            # The revision is gone or the storage cannot be reached: nothing to finish now.
            continue
        with locks.held((name,), holder=f"der Wiederanlauf von {revision.identifier}"):
            release.recover(revision)


def ended() -> None:
    """The app has ended: its secret does not count any more."""
    access.app_ended()


def change_login(old: Login, new: Login) -> None:
    """Sets a new user and password for unlocking, for who knows the old ones."""
    if not access.credentials().match(old):
        raise Rejection(Code.WRONG_CREDENTIALS, "Benutzer oder Passwort falsch.")
    if not new.user.strip() or not new.password:
        raise Rejection(Code.WRONG_CREDENTIALS, "Der neue Benutzer oder das neue Passwort fehlt.")
    access.change(new.user.strip(), new.password)
