"""Settings from environment variables. Docs: services/anomaly-service/README.md."""

import os
from datetime import time
from pathlib import Path


def database_url() -> str:
    """postgresql+psycopg://anomaly:<password>@postgres:5432/anomaly (built by the chart)."""
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def auth_service_url() -> str:
    return os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000").rstrip("/")


def auth_timeout() -> float:
    return float(os.getenv("AUTH_TIMEOUT", "2"))


def admin_email() -> str:
    """The login of the scan (decision 042: the `auth-admin` account)."""
    return os.getenv("AUTH_ADMIN_EMAIL", "")


def admin_password() -> str:
    """From AUTH_ADMIN_PASSWORD_FILE (a mounted Secret, read at every login, so a new password
    from `make seed SEED_PASSWORD=...` is picked up without a restart), else AUTH_ADMIN_PASSWORD."""
    path = os.getenv("AUTH_ADMIN_PASSWORD_FILE")
    if path and Path(path).is_file():
        return Path(path).read_text(encoding="utf-8").strip()
    return os.getenv("AUTH_ADMIN_PASSWORD", "")


def attendance_service_url() -> str:
    return os.getenv("ATTENDANCE_SERVICE_URL", "http://attendance-service:8000").rstrip("/")


def carbon_service_url() -> str:
    return os.getenv("CARBON_SERVICE_URL", "http://carbon-service:8000").rstrip("/")


def service_timeout() -> float:
    """Seconds per call to auth-, attendance- or carbon-service."""
    return float(os.getenv("SERVICE_TIMEOUT", "10"))


def clock_time(name: str, default: str) -> time:
    return time.fromisoformat(os.getenv(name, default))


def night_start() -> time:
    """Start of the night window (UTC)."""
    return clock_time("NIGHT_START", "22:00")


def night_end() -> time:
    """End of the night window (UTC)."""
    return clock_time("NIGHT_END", "06:00")


def deadline() -> time:
    """Latest scan time of a night (UTC): a dirty night still gets its scan."""
    return clock_time("DEADLINE", "05:00")


def green_threshold() -> float:
    """gCO2/kWh of the best region at or below which the night's scan starts."""
    return float(os.getenv("GREEN_THRESHOLD", "200"))


def loop_seconds() -> float:
    """How often the loop looks at the clock and the grid."""
    return float(os.getenv("LOOP_SECONDS", "600"))


def history_weeks() -> int:
    """How far back a scan reads attendance."""
    return int(os.getenv("HISTORY_WEEKS", "6"))


def contamination() -> float:
    """Expected share of outliers for the Isolation Forest."""
    return float(os.getenv("CONTAMINATION", "0.02"))


def groq_api_key() -> str:
    """Empty = the LLM is off; the template reasons are used (decision 042)."""
    return os.getenv("GROQ_API_KEY", "").strip()


def groq_base_url() -> str:
    return os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")


def groq_model() -> str:
    return os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")


def groq_timeout() -> float:
    return float(os.getenv("GROQ_TIMEOUT", "10"))
