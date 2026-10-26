"""Settings from environment variables. Docs: services/auth-service/README.md -> Settings."""

import os
from pathlib import Path

# Written into every access token and checked by every service (decision 019).
ISSUER = "auth-service"
AUDIENCE = "carbon-portal"


def database_url() -> str:
    """postgresql+psycopg://auth:<password>@postgres:5432/auth (built by the chart)."""
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def signing_key_file() -> Path:
    """PEM file with the RSA private key; the chart mounts the Secret `auth-signing-key`."""
    path = os.getenv("SIGNING_KEY_FILE")
    if not path:
        raise RuntimeError("SIGNING_KEY_FILE is not set")
    return Path(path)


def access_ttl_seconds() -> int:
    return int(os.getenv("ACCESS_TTL_SECONDS", "900"))  # 15 min


def refresh_ttl_seconds() -> int:
    return int(os.getenv("REFRESH_TTL_SECONDS", str(7 * 24 * 3600)))  # 7 days
