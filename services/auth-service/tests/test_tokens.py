"""Vital paths of decision 019: login, token checks, refresh rotation, logout."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from conftest import write_rsa_key

from app import passwords, tokens
from app.db import get_engine
from app.models import Role

PASSWORD = "correct horse battery"


@pytest.fixture
def user(client):
    """A teacher in the database; returns (email, id)."""
    with get_engine().begin() as connection:
        user_id = connection.exec_driver_sql(
            "insert into users (email, password_hash, role) values (%s, %s, %s) returning id",
            ("ana@example.com", passwords.hash_password(PASSWORD), "teacher"),
        ).scalar_one()
    return "ana@example.com", user_id


def login(client, email: str, password: str = PASSWORD):
    return client.post("/login", json={"email": email, "password": password})


def me(client, access_token: str):
    return client.get("/me", headers={"Authorization": f"Bearer {access_token}"})


def test_login_returns_a_token_other_services_can_check_with_the_public_key_only(client, user):
    email, user_id = user
    response = login(client, email.upper())  # e-mail is matched ignoring case
    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "teacher" and body["token_type"] == "bearer"

    # What people-service will do: only the JWKS, no private key, no call per request.
    jwks = client.get("/.well-known/jwks.json").json()
    assert "d" not in jwks["keys"][0]  # the private part is never published
    public_key = jwt.PyJWK(jwks["keys"][0]).key
    claims = jwt.decode(
        body["access_token"],
        public_key,
        algorithms=["RS256"],
        audience="carbon-portal",
        issuer="auth-service",
    )
    assert claims["sub"] == str(user_id) and claims["role"] == "teacher"

    assert me(client, body["access_token"]).json()["email"] == email


def test_wrong_password_and_unknown_email_get_the_same_answer(client, user):
    wrong_password = login(client, user[0], "not the password")
    unknown_email = login(client, "nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["type"] == "unauthorized"


def signed_with_another_key(monkeypatch, tmp_path, user_id: uuid.UUID) -> str:
    """An admin token signed by someone who does not have our private key."""
    real = tokens.private_key()
    monkeypatch.setenv("SIGNING_KEY_FILE", str(write_rsa_key(tmp_path / "other.pem")))
    tokens.private_key.cache_clear()
    forged = tokens.issue_access_token(user_id, Role.ADMIN, None)
    monkeypatch.setattr(tokens, "private_key", lambda: real)  # back to the service's key
    return forged


def test_me_rejects_missing_expired_forged_and_unsigned_tokens(client, user, tmp_path, monkeypatch):
    user_id = user[1]
    expired = tokens.issue_access_token(
        user_id, Role.TEACHER, None, now=datetime.now(UTC) - timedelta(hours=1)
    )
    forged = signed_with_another_key(monkeypatch, tmp_path, user_id)

    # alg "none": a token with no signature at all must never be accepted.
    unsigned = jwt.encode(
        {"sub": str(user_id), "role": "admin", "iss": "auth-service", "aud": "carbon-portal"},
        None,
        algorithm="none",
    )

    assert client.get("/me").status_code == 401
    for token in (expired, forged, unsigned, "not-a-token"):
        response = me(client, token)
        assert response.status_code == 401, token
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_a_refresh_token_works_exactly_once(client, user):
    first = login(client, user[0]).json()

    second = client.post("/refresh", json={"refresh_token": first["refresh_token"]})
    assert second.status_code == 200
    assert me(client, second.json()["access_token"]).status_code == 200

    reused = client.post("/refresh", json={"refresh_token": first["refresh_token"]})
    assert reused.status_code == 401


def test_after_logout_the_refresh_token_no_longer_works(client, user):
    pair = login(client, user[0]).json()
    assert client.post("/logout", json={"refresh_token": pair["refresh_token"]}).status_code == 204
    assert client.post("/refresh", json={"refresh_token": pair["refresh_token"]}).status_code == 401


def test_an_expired_refresh_token_is_rejected(client, user, monkeypatch):
    monkeypatch.setenv("REFRESH_TTL_SECONDS", "-1")
    pair = login(client, user[0]).json()
    assert client.post("/refresh", json={"refresh_token": pair["refresh_token"]}).status_code == 401


def test_only_hashes_are_stored(client, user):
    """A copy of the database holds neither passwords nor usable refresh tokens."""
    pair = login(client, user[0]).json()
    with get_engine().connect() as connection:
        stored = connection.exec_driver_sql
        password_hash = stored("select password_hash from users").scalar_one()
        token_hash = stored("select token_hash from refresh_tokens").scalar_one()
    assert password_hash.startswith("$argon2id$") and PASSWORD not in password_hash
    assert token_hash == tokens.hash_refresh_token(pair["refresh_token"])
    assert token_hash != pair["refresh_token"]


def test_unknown_user_id_in_a_valid_token_is_rejected(client, user):
    """Account deleted after the token was issued."""
    token = tokens.issue_access_token(uuid.uuid4(), Role.ADMIN, None)
    assert me(client, token).status_code == 401
