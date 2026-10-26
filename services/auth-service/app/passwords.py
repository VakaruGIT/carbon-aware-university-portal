"""Password hashing with argon2id (decision 019). No I/O."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # argon2id with the library's current recommended parameters

# Checked when the e-mail is unknown, so that answer takes as long as a wrong password and
# nobody can tell from the timing which e-mails have an account.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify(password_hash: str | None, password: str) -> bool:
    """True if the password matches. password_hash=None means "no such user": still hashes."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with older parameters; rehash it at the next login."""
    return _hasher.check_needs_rehash(password_hash)
