"""The rotating QR code (decision 038): `<session_id>.<window>.<mac>`, where `window` is the
number of `ROTATE_SECONDS` periods since the epoch and `mac` an HMAC-SHA256 over
`<session_id>.<window>` with `QR_KEY`, cut to 16 bytes, base64url without padding.

Nothing is stored: every replica computes and checks the same codes from the key and the clock.
A code is valid in its own window and the next one, so it lives at most 2 x ROTATE_SECONDS."""

import base64
import hashlib
import hmac
import uuid

from app import clock, config

MAC_BYTES = 16
MAX_CODE_LENGTH = 100  # longer input is not a code; refused before any work


def _window(timestamp: float) -> int:
    return int(timestamp // config.rotate_seconds())


def _mac(session_id: uuid.UUID, window: int) -> str:
    message = f"{session_id}.{window}".encode()
    digest = hmac.new(config.qr_key(), message, hashlib.sha256).digest()[:MAC_BYTES]
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def current(session_id: uuid.UUID) -> tuple[str, int]:
    """The code to show now and the whole seconds until it changes (at least 1)."""
    timestamp = clock.timestamp()
    window = _window(timestamp)
    expires_in = max(1, int((window + 1) * config.rotate_seconds() - timestamp))
    return f"{session_id}.{window}.{_mac(session_id, window)}", expires_in


def verify(code: str) -> uuid.UUID | None:
    """The session id of a valid code, else None. Never says why (tampered and expired look the
    same) and never touches the database."""
    if len(code) > MAX_CODE_LENGTH:
        return None
    parts = code.split(".")
    if len(parts) != 3 or not code.isascii() or not parts[1].isdigit():
        return None  # compare_digest refuses non-ASCII text (TypeError): refuse it here
    try:
        session_id = uuid.UUID(parts[0])
    except ValueError:
        return None
    window = int(parts[1])
    if window not in (_window(clock.timestamp()), _window(clock.timestamp()) - 1):
        return None
    if not hmac.compare_digest(parts[2], _mac(session_id, window)):
        return None
    return session_id
