"""Settings from environment variables. Docs: services/attendance-service/README.md."""

import os

MIN_QR_KEY_BYTES = 32


def database_url() -> str:
    """postgresql+psycopg://attendance:<password>@postgres:5432/attendance (built by the chart)."""
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def qr_key() -> bytes:
    """HMAC key of the rotating codes (decision 038), from a Kubernetes Secret. Required."""
    key = os.getenv("QR_KEY", "").encode()
    if len(key) < MIN_QR_KEY_BYTES:
        raise RuntimeError(f"QR_KEY must be set and at least {MIN_QR_KEY_BYTES} bytes long")
    return key


def rotate_seconds() -> int:
    """How often the code changes."""
    return int(os.getenv("ROTATE_SECONDS", "10"))


def session_minutes() -> int:
    """How long a session stays open."""
    return int(os.getenv("SESSION_MINUTES", "15"))


def schedule_service_url() -> str:
    """Where the class is read when a session opens."""
    return os.getenv("SCHEDULE_SERVICE_URL", "http://schedule-service:8000").rstrip("/")


def curriculum_service_url() -> str:
    """Where the roster is read when a session opens."""
    return os.getenv("CURRICULUM_SERVICE_URL", "http://curriculum-service:8000").rstrip("/")


def service_timeout() -> float:
    """Seconds per call to schedule-service or curriculum-service."""
    return float(os.getenv("SERVICE_TIMEOUT", "2"))


def history_import() -> bool:
    """`POST /history` is open only while `make seed` adds the past weeks (decision 042)."""
    return os.getenv("ALLOW_HISTORY_IMPORT", "false").lower() == "true"


def auth_service_url() -> str:
    return os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000").rstrip("/")


def auth_timeout() -> float:
    return float(os.getenv("AUTH_TIMEOUT", "2"))
