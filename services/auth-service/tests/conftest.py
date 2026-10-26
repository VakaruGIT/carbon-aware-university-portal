"""Test database: a throwaway PostgreSQL in Docker, the same image tag as the Postgres chart,
with the real Alembic migrations applied (decision 018). No SQLite, no cluster."""

import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config

SERVICE = Path(__file__).resolve().parents[1]
POSTGRES_VALUES = SERVICE.parents[1] / "deploy" / "helm" / "postgres" / "values.yaml"
PASSWORD = "test-password"


def postgres_image() -> str:
    """The image tag the chart runs, so tests and cluster use the same PostgreSQL."""
    tag = re.search(r"^\s*tag:\s*(\S+)", POSTGRES_VALUES.read_text(encoding="utf-8"), re.M)
    return f"postgres:{tag.group(1)}"


def docker(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def alembic_config(url: str) -> Config:
    os.environ["DATABASE_URL"] = url  # migrations/env.py reads it, like the service
    config = Config(str(SERVICE / "alembic.ini"))
    config.set_main_option("script_location", str(SERVICE / "migrations"))
    return config


@pytest.fixture(scope="session")
def server():
    """Host and port of a running PostgreSQL (role and database `auth`)."""
    if not shutil.which("docker"):
        pytest.fail("Docker not found: the tests need a real PostgreSQL (decision 018)")
    name = f"auth-tests-{uuid.uuid4().hex[:8]}"
    docker(
        "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1::5432",
        "-e", "POSTGRES_USER=auth", "-e", f"POSTGRES_PASSWORD={PASSWORD}",
        "-e", "POSTGRES_DB=auth", postgres_image(),
    )  # fmt: skip
    try:
        host_port = docker("port", name, "5432/tcp").stdout.split()[0]
        port = int(host_port.rsplit(":", 1)[1])
        for _ in range(90):  # the server restarts once while it initialises
            try:
                psycopg.connect(
                    f"host=127.0.0.1 port={port} user=auth dbname=auth password={PASSWORD}",
                    connect_timeout=2,
                ).close()
                break
            except psycopg.OperationalError:
                time.sleep(1)
        else:
            pytest.fail("PostgreSQL did not start in time")
        yield port
    finally:
        docker("rm", "-f", name, check=False)


def url_for(port: int, database: str = "auth") -> str:
    return f"postgresql+psycopg://auth:{PASSWORD}@127.0.0.1:{port}/{database}"


@pytest.fixture(scope="session")
def database_url(server) -> str:
    """The `auth` database with all migrations applied."""
    url = url_for(server)
    command.upgrade(alembic_config(url), "head")
    return url


def write_rsa_key(path: Path) -> Path:
    """A fresh RSA private key as PEM, like the Secret `auth-signing-key` holds."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return path


@pytest.fixture(scope="session")
def signing_key_file(tmp_path_factory) -> Path:
    """Generated for the test run: no key is ever stored in the repo (CLAUDE.md rule 8)."""
    return write_rsa_key(tmp_path_factory.mktemp("keys") / "private.pem")


@pytest.fixture
def client(database_url, signing_key_file, monkeypatch):
    """The real app on the test database, with empty tables and a test signing key."""
    from fastapi.testclient import TestClient

    from app import db, tokens
    from app.main import app

    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("SIGNING_KEY_FILE", str(signing_key_file))
    db.get_engine.cache_clear()
    tokens.private_key.cache_clear()
    tokens.key_id.cache_clear()
    with db.get_engine().begin() as connection:
        connection.exec_driver_sql("truncate users, refresh_tokens")
    yield TestClient(app, raise_server_exceptions=False)
    db.get_engine.cache_clear()
