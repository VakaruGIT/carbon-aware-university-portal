"""Settings from environment variables. Docs: services/schedule-service/README.md."""

import os


def database_url() -> str:
    """postgresql+psycopg://schedule:<password>@postgres:5432/schedule (built by the chart)."""
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def curriculum_service_url() -> str:
    """Where courses are looked up when a class is created (decision 032)."""
    return os.getenv("CURRICULUM_SERVICE_URL", "http://curriculum-service:8000").rstrip("/")


def curriculum_timeout() -> float:
    return float(os.getenv("CURRICULUM_TIMEOUT", "2"))


def auth_service_url() -> str:
    return os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000").rstrip("/")


def auth_timeout() -> float:
    return float(os.getenv("AUTH_TIMEOUT", "2"))
