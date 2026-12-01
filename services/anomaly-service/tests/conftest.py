"""Test database: a throwaway PostgreSQL in Docker, the same image tag as the Postgres chart,
with the real Alembic migrations applied (decision 018). No SQLite, no cluster."""

import json
import os
import re
import shutil
import subprocess
import time
import types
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
os.environ["LOOP"] = "off"  # no scan loop thread in tests: they call tick() themselves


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
    """Host and port of a running PostgreSQL (role and database `anomaly`)."""
    if not shutil.which("docker"):
        pytest.fail("Docker not found: the tests need a real PostgreSQL (decision 018)")
    name = f"anomaly-tests-{uuid.uuid4().hex[:8]}"
    docker(
        "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1::5432",
        "-e", "POSTGRES_USER=anomaly", "-e", f"POSTGRES_PASSWORD={PASSWORD}",
        "-e", "POSTGRES_DB=anomaly", postgres_image(),
    )  # fmt: skip
    try:
        host_port = docker("port", name, "5432/tcp").stdout.split()[0]
        port = int(host_port.rsplit(":", 1)[1])
        for _ in range(90):  # the server restarts once while it initialises
            try:
                psycopg.connect(
                    f"host=127.0.0.1 port={port} user=anomaly dbname=anomaly password={PASSWORD}",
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


def url_for(port: int, database: str = "anomaly") -> str:
    return f"postgresql+psycopg://anomaly:{PASSWORD}@127.0.0.1:{port}/{database}"


@pytest.fixture(scope="session")
def database_url(server) -> str:
    """The `anomaly` database with all migrations applied."""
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
        connection.exec_driver_sql("truncate warnings, runs")
    yield TestClient(app, raise_server_exceptions=False)
    db.get_engine.cache_clear()


@pytest.fixture
def client(raw_client):
    """`raw_client` logged in as an admin."""
    raw_client.headers["Authorization"] = f"Bearer {make_token('admin')}"
    return raw_client


class OtherServices:
    """Stands in for auth-service (/login), attendance-service (/records), carbon-service
    (/regions), region-scheduler (/status) and Groq (/chat/completions): data, switches, and what
    each one received."""

    def __init__(self) -> None:
        self.records: list[dict] = []
        self.carbon: dict[str, float] = {"west": 150.0, "central": 400.0, "south": 300.0}
        self.runs_in: str | None = None  # region-scheduler /status: where anomaly-service runs
        self.down: set[str] = set()  # host names that do not answer
        self.status: dict[str, int] = {}  # host -> forced status code
        self.groq_answer: object = None  # None: echo the drafts as the "rewritten" text
        self.groq_bodies: list[bytes] = []
        self.groq_429: list[str] = []  # Retry-After of the next Groq answers that are a 429
        self.waits: list[float] = []  # what the LLM retry slept (reasons.SLEEP)
        self.calls: list[str] = []
        self.logins = 0

    def handle(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        self.calls.append(f"{host}{request.url.path}")
        if host in self.down:
            raise httpx.ConnectError(f"{host} is down")
        if host in self.status:
            return httpx.Response(self.status[host])
        if host == "auth-service":
            self.logins += 1
            return httpx.Response(200, json={"access_token": f"admin-token-{self.logins}"})
        if host == "attendance-service":
            if request.headers.get("authorization") != f"Bearer admin-token-{self.logins}":
                return httpx.Response(401)  # only the newest admin token is valid
            limit, offset = int(request.url.params["limit"]), int(request.url.params["offset"])
            items = self.records[offset : offset + limit]
            body = {"items": items, "total": len(self.records), "limit": limit, "offset": offset}
            return httpx.Response(200, json=body)
        if host == "region-scheduler":
            mine = {"region": self.runs_in, "target": None, "reason": "stay"}
            decisions = {"anomaly-service": mine} if self.runs_in else {}
            return httpx.Response(200, json={"settings": {}, "decisions": decisions})
        if host == "carbon-service":
            best = min(self.carbon, key=self.carbon.get)
            regions = [{"region": r, "carbon_gco2_kwh": c} for r, c in self.carbon.items()]
            return httpx.Response(200, json={"best_region": best, "regions": regions})
        assert host == "api.groq.com", host
        self.groq_bodies.append(request.content)
        if self.groq_429:
            return httpx.Response(429, headers={"retry-after": self.groq_429.pop(0)})
        if self.groq_answer is None:
            items = json.loads(json.loads(request.content)["messages"][1]["content"])
            content = {"reasons": [{"n": i["n"], "text": f"LLM: {i['draft']}"} for i in items]}
        else:
            content = self.groq_answer
        text = content if isinstance(content, str) else json.dumps(content)
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


@pytest.fixture
def others(monkeypatch) -> OtherServices:
    from app import clients, reasons

    services = OtherServices()
    transport = httpx.MockTransport(services.handle)
    monkeypatch.setattr(clients, "TRANSPORT", transport)
    monkeypatch.setattr(reasons, "TRANSPORT", transport)
    monkeypatch.setattr(reasons, "SLEEP", services.waits.append)  # no real waiting in tests
    monkeypatch.setattr(clients.admin, "token", None)
    monkeypatch.setenv("AUTH_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("AUTH_ADMIN_PASSWORD", "admin-password-1")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    return services


class Clock:
    """A clock the tests set by hand (the scan periods)."""

    def __init__(self) -> None:
        self.now = datetime(2026, 11, 22, 1, 0, tzinfo=UTC).timestamp()

    def set(self, moment: datetime) -> None:
        self.now = moment.timestamp()


@pytest.fixture
def clock(monkeypatch) -> Clock:
    from app import clock as app_clock

    fake = Clock()
    monkeypatch.setattr(app_clock, "timestamp", lambda: fake.now)
    return fake


# --- attendance data -------------------------------------------------------------------------

MONDAY = datetime(2026, 10, 5, 8, 0, tzinfo=UTC)  # first of 6 weeks, 2 sessions a week


def course(
    students: int = 30, weeks: int = 6, odd: dict[int, str] | None = None, seed: int = 1
) -> list[dict]:
    """Records of one course, Monday and Thursday, `weeks` weeks. Most students attend ~88%,
    2-4 minutes late. `odd` plants a pattern: student index -> fade | weekday | streak | late |
    perfect."""
    import random

    draw = random.Random(seed)
    course_id, teacher_id = str(uuid.uuid4()), str(uuid.uuid4())
    people = [str(uuid.uuid4()) for _ in range(students)]
    odd = odd or {}
    records = []
    for week in range(weeks):
        for day in (0, 3):
            opened = MONDAY + timedelta(weeks=week, days=day)
            session_id = str(uuid.uuid4())
            for index, student in enumerate(people):
                kind = odd.get(index)
                recent = week >= weeks - 2
                chance, late = 0.88, draw.uniform(1, 4)
                if kind == "fade":
                    chance = 0.05 if recent else 0.95
                elif kind == "weekday":
                    chance = 0.0 if day == 0 else 0.95
                elif kind == "streak":
                    chance = 0.0 if recent else 0.95
                elif kind == "late":
                    chance, late = 0.95, draw.uniform(10, 13)
                elif kind == "perfect":
                    chance, late = 1.0, 0.0
                present = draw.random() < chance
                records.append(
                    {
                        "session_id": session_id,
                        "course_id": course_id,
                        "teacher_id": teacher_id,
                        "opened_at": opened.isoformat(),
                        "student_id": student,
                        "present": present,
                        "minutes_late": round(late, 1) if present else None,
                    }
                )
    return records


class FakeTracker:
    """CodeCarbon stand-in (decision 047): no threads, no sensors, a fixed energy."""

    ENERGY_KWH = 0.002

    def __init__(self, carbon: float | None) -> None:
        self.carbon = carbon
        self.stopped = False
        self.final_emissions_data = types.SimpleNamespace(energy_consumed=self.ENERGY_KWH)

    def stop(self) -> None:
        self.stopped = True


@pytest.fixture(autouse=True)
def fake_codecarbon(monkeypatch) -> list[FakeTracker]:
    """Every test measures with FakeTracker; the list holds the trackers started."""
    from app import energy

    started: list[FakeTracker] = []

    def start(carbon):
        started.append(FakeTracker(carbon))
        return started[-1]

    monkeypatch.setattr(energy, "start_tracker", start)
    return started
