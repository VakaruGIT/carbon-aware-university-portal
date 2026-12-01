"""Settings from environment variables. Docs: services/anomaly-service/README.md."""

import os
from datetime import timedelta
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


def region_scheduler_url() -> str:
    """Where the scan asks which region it runs in (decision 047)."""
    return os.getenv("REGION_SCHEDULER_URL", "http://region-scheduler:8000").rstrip("/")


def deployment_name() -> str:
    """This service's Deployment, as the region-scheduler names it in GET /status."""
    return os.getenv("DEPLOYMENT_NAME", "anomaly-service")


def service_timeout() -> float:
    """Seconds per call to auth-, attendance- or carbon-service."""
    return float(os.getenv("SERVICE_TIMEOUT", "10"))


def scan_every() -> timedelta:
    """Length of a period with at most one automatic scan (decision 048)."""
    return timedelta(hours=float(os.getenv("SCAN_EVERY_HOURS", "6")))


def max_gap() -> timedelta:
    """Longest time without an automatic scan: then it scans even on a dirty grid (decision 048)."""
    return timedelta(hours=float(os.getenv("MAX_HOURS_WITHOUT_SCAN", "24")))


def green_threshold() -> float:
    """gCO2/kWh of the best region at or below which a period's scan starts."""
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
    return os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")


def groq_timeout() -> float:
    return float(os.getenv("GROQ_TIMEOUT", "10"))


def groq_reasoning_effort() -> str:
    """How long a reasoning model (gpt-oss) thinks before it answers. "low" leaves the output
    tokens for the 25 reasons; empty = not sent (for models that do not reason)."""
    return os.getenv("GROQ_REASONING_EFFORT", "low").strip()
