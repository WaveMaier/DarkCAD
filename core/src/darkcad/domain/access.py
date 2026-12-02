"""Who may unlock: a user name and a password, of which only a hash is ever kept."""

import hashlib
import hmac
from dataclasses import dataclass

# The first user and password, until they are changed.
FIRST_USER = "admin"
FIRST_PASSWORD = "admin"

# scrypt as recommended for interactive logins: about 16 MiB of memory and a few milliseconds.
_COST, _BLOCK, _PARALLEL, _LENGTH = 2**14, 8, 1, 32


@dataclass(frozen=True)
class Login:
    """What somebody types to unlock."""

    user: str
    password: str


@dataclass(frozen=True)
class Credentials:
    """A user name with the salted hash of its password."""

    user: str
    salt: bytes
    password_hash: bytes

    def match(self, login: Login) -> bool:
        """Whether user and password are the right ones. Takes the same time either way."""
        hashed = _hash(login.password, self.salt)
        right_user = hmac.compare_digest(login.user.encode(), self.user.encode())
        return hmac.compare_digest(hashed, self.password_hash) and right_user


def credentials(user: str, password: str, salt: bytes) -> Credentials:
    return Credentials(user, salt, _hash(password, salt))


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode(), salt=salt, n=_COST, r=_BLOCK, p=_PARALLEL, dklen=_LENGTH
    )
