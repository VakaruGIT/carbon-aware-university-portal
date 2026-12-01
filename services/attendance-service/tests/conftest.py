"""Test database: a throwaway PostgreSQL in Docker, the same image tag as the Postgres chart,
with the real Alembic migrations applied (decision 018). No SQLite, no cluster."""

import os
import re
import shutil
import subprocess
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import jwt
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

SERVICE = Path(__file__).resolve().parents[1]
POSTGRES_VALUES = SERVICE.parents[1] / "deploy" / "helm" / "postgres" / "values.yaml"
PASSWORD = "test-password"
QR_KEY = "test-qr-key-" + "x" * 32
os.environ.setdefault("QR_KEY", QR_KEY)  # app.main refuses to start without it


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
    """Host and port of a running PostgreSQL (role and database `attendance`)."""
    if not shutil.which("docker"):
        pytest.fail("Docker not found: the tests need a real PostgreSQL (decision 018)")
    name = f"attendance-tests-{uuid.uuid4().hex[:8]}"
    docker(
        "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1::5432",
        "-e", "POSTGRES_USER=attendance", "-e", f"POSTGRES_PASSWORD={PASSWORD}",
        "-e", "POSTGRES_DB=attendance", postgres_image(),
    )  # fmt: skip
    try:
        host_port = docker("port", name, "5432/tcp").stdout.split()[0]
        port = int(host_port.rsplit(":", 1)[1])
        for _ in range(90):  # the server restarts once while it initialises
            try:
                psycopg.connect(
                    f"host=127.0.0.1 port={port} user=attendance dbname=attendance "
                    f"password={PASSWORD}",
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


def url_for(port: int, database: str = "attendance") -> str:
    return f"postgresql+psycopg://attendance:{PASSWORD}@127.0.0.1:{port}/{database}"


@pytest.fixture(scope="session")
def database_url(server) -> str:
    """The `attendance` database with all migrations applied."""
    url = url_for(server)
    command.upgrade(alembic_config(url), "head")
    return url


KID = "test-key"
RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_token(role: str = "admin", key=RSA_KEY, kid: str = KID, **claims) -> str:
    """An access token as auth-service would issue it (decision 019); `claims` override."""
    now = datetime.now(UTC)
    body = {
        "sub": str(uuid.uuid4()),
        "role": role,
        "person_id": None,
        "iss": "auth-service",
        "aud": "carbon-portal",
        "iat": now,
        "exp": now + timedelta(minutes=15),
        **claims,
    }
    body = {name: value for name, value in body.items() if value is not ...}  # `...` drops a claim
    return jwt.encode(body, key, algorithm="RS256", headers={"kid": kid})


class AuthService:
    """Stands in for auth-service: serves the JWKS, counts the calls, can be switched off."""

    def __init__(self) -> None:
        self.calls = 0
        self.down = False
        self.keys = {KID: RSA_KEY.public_key()}

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.down:
            raise httpx.ConnectError("auth-service is down")
        assert request.url.path == "/.well-known/jwks.json"
        keys = [
            {**RSAAlgorithm.to_jwk(key, as_dict=True), "kid": kid, "use": "sig", "alg": "RS256"}
            for kid, key in self.keys.items()
        ]
        return httpx.Response(200, json={"keys": keys})


@pytest.fixture
def auth_service(monkeypatch) -> AuthService:
    from app import auth

    service = AuthService()
    monkeypatch.setattr(auth, "TRANSPORT", httpx.MockTransport(service.handle))
    auth.store.clear()
    yield service
    auth.store.clear()


@pytest.fixture
def raw_client(database_url, monkeypatch, auth_service):
    """The real app on the test database, with empty tables and no token."""
    from fastapi.testclient import TestClient

    from app import db
    from app.main import app

    monkeypatch.setenv("DATABASE_URL", database_url)
    db.get_engine.cache_clear()
    with db.get_engine().begin() as connection:
        connection.exec_driver_sql("truncate check_ins, roster, sessions")
    yield TestClient(app, raise_server_exceptions=False)
    db.get_engine.cache_clear()


@pytest.fixture
def client(raw_client):
    """`raw_client` logged in as an admin."""
    raw_client.headers["Authorization"] = f"Bearer {make_token('admin')}"
    return raw_client


class OtherServices:
    """Stands in for schedule-service and curriculum-service: known classes, enrolments per course,
    a switch to take each one down, and the tokens they received."""

    def __init__(self) -> None:
        self.classes: dict[str, dict] = {}  # class_id -> class body
        self.enrolments: dict[str, list[str]] = {}  # course_id -> student ids
        self.down: set[str] = set()  # host names that do not answer
        self.status: dict[str, int] = {}  # host name -> forced status code
        self.tokens: list[str] = []
        self.calls: list[str] = []
        self.holidays: dict[str, str] = {}  # "2027-01-15" -> holiday name (decision 052)

    def add_class(self, teacher_id: str, students: list[str]) -> dict:
        body = {"id": str(uuid.uuid4()), "course_id": str(uuid.uuid4()), "teacher_id": teacher_id}
        self.classes[body["id"]] = body
        self.enrolments[body["course_id"]] = students
        return body

    def handle(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        self.calls.append(f"{host}{request.url.path}")
        self.tokens.append(request.headers.get("authorization", ""))
        if host in self.down:
            raise httpx.ConnectError(f"{host} is down")
        if host in self.status:
            return httpx.Response(self.status[host])
        if (host, request.url.path) == ("schedule-service", "/holidays"):
            name = self.holidays.get(request.url.params["date"])
            items = [{"name": name}] if name else []
            return httpx.Response(200, json={"items": items, "total": len(items)})
        if host == "schedule-service":
            class_id = request.url.path.removeprefix("/classes/")
            body = self.classes.get(class_id)
            return httpx.Response(200, json=body) if body else httpx.Response(404)
        assert (host, request.url.path) == ("curriculum-service", "/course-enrolments")
        course = request.url.params["course_id"]
        limit, offset = int(request.url.params["limit"]), int(request.url.params["offset"])
        students = self.enrolments.get(course, [])
        items = [
            {"id": str(uuid.uuid4()), "course_id": course, "student_id": student}
            for student in students[offset : offset + limit]
        ]
        body = {"items": items, "total": len(students), "limit": limit, "offset": offset}
        return httpx.Response(200, json=body)


@pytest.fixture
def others(monkeypatch) -> OtherServices:
    from app import clients

    services = OtherServices()
    monkeypatch.setattr(clients, "TRANSPORT", httpx.MockTransport(services.handle))
    return services


class Clock:
    """A clock the tests move by hand (code windows, session expiry)."""

    def __init__(self) -> None:
        self.now = 1_800_000_000.0  # a fixed instant, at the start of a 10 s window

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock(monkeypatch) -> Clock:
    from app import clock as app_clock

    fake = Clock()
    monkeypatch.setattr(app_clock, "timestamp", lambda: fake.now)
    return fake
