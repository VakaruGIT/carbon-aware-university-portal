"""Settings from environment variables. Docs: services/people-service/README.md."""

import os


def database_url() -> str:
    """postgresql+psycopg://people:<password>@postgres:5432/people (built by the chart)."""
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url
