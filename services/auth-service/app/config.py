"""Settings from environment variables. Docs: services/auth-service/README.md."""

import os


def database_url() -> str:
    """postgresql+psycopg://auth:<password>@postgres:5432/auth (built by the chart)."""
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url
