"""What the app data keeps about who may release and unlock.

Two things: the hash of the password for unlocking, and the fingerprint of the secret of the
running app. CAD Lock and unlocking are accepted only from that app.
"""

import hashlib
import hmac
import json
import os

from darkcad.domain import access
from darkcad.domain.access import Credentials
from darkcad.state.appdata import app_data_dir
from darkcad.store import files

_CREDENTIALS_FILE = "access.json"
_APP_FILE = "app-secret.sha256"
_SALT_BYTES = 16


def credentials() -> Credentials:
    """The user and the hash of the password. Before the first change: the first ones."""
    content = files.read(app_data_dir() / _CREDENTIALS_FILE)
    if content is None:
        return change(access.FIRST_USER, access.FIRST_PASSWORD)
    kept = json.loads(content)
    return Credentials(kept["user"], bytes.fromhex(kept["salt"]), bytes.fromhex(kept["hash"]))


def change(user: str, password: str) -> Credentials:
    """Keeps a new user and password, as a hash with a new salt."""
    new = access.credentials(user, password, os.urandom(_SALT_BYTES))
    kept = {"user": new.user, "salt": new.salt.hex(), "hash": new.password_hash.hex()}
    files.write(app_data_dir() / _CREDENTIALS_FILE, json.dumps(kept).encode())
    return new


def app_started(secret_sha256: str) -> None:
    """Keeps the fingerprint of the secret of the app that has just started."""
    files.write(app_data_dir() / _APP_FILE, secret_sha256.encode("ascii"))


def app_ended() -> None:
    files.remove(app_data_dir() / _APP_FILE)


def is_running_app(secret: str) -> bool:
    """Whether a caller has shown the secret of the running app."""
    kept = files.read(app_data_dir() / _APP_FILE)
    shown = hashlib.sha256(secret.encode()).hexdigest().encode("ascii")
    return kept is not None and hmac.compare_digest(kept, shown)
