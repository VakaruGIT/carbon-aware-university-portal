"""Token check of decision 024: who gets in, and what happens when auth-service is away."""

import jwt
import pytest
from conftest import KID, make_token
from cryptography.hazmat.primitives.asymmetric import rsa

from app import auth

PROBLEM = "application/problem+json"
NEW_TEACHER = {"name": "Dr. Test", "email": "dr.test@example.org", "department": "CS"}


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def get(raw_client, token: str | None):
    return raw_client.get("/teachers", headers=bearer(token) if token else {})


def test_no_token_is_401_with_challenge(raw_client):
    response = get(raw_client, None)
    assert response.status_code == 401
    assert response.headers["content-type"] == PROBLEM
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["type"] == "unauthorized"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("not-a-jwt", id="garbage"),
        pytest.param(make_token(exp=1), id="expired"),
        pytest.param(make_token(aud="other"), id="wrong audience"),
        pytest.param(make_token(iss="someone"), id="wrong issuer"),
        pytest.param(make_token(role="superuser"), id="unknown role"),
        pytest.param(make_token(role=...), id="no role"),
        pytest.param(make_token(sub="not-a-uuid"), id="bad subject"),
        pytest.param(make_token(kid="other-kid"), id="unknown kid"),
        pytest.param(
            make_token(key=rsa.generate_private_key(public_exponent=65537, key_size=2048)),
            id="signed with another key",
        ),
    ],
)
def test_bad_token_is_401(raw_client, token):
    assert get(raw_client, token).status_code == 401


def test_other_algorithms_are_refused(raw_client):
    """The header names the algorithm; we never follow it (HS256 and `none`)."""
    claims = jwt.decode(make_token(), options={"verify_signature": False})
    hs256 = jwt.encode(claims, "a-shared-secret-of-32-characters!", "HS256", {"kid": KID})
    assert get(raw_client, hs256).status_code == 401
    unsigned = jwt.encode(claims, None, "none", {"kid": KID})
    assert get(raw_client, unsigned).status_code == 401


def test_student_reads_but_cannot_write(raw_client):
    student = make_token("student")
    assert get(raw_client, student).status_code == 200
    response = raw_client.post("/teachers", json=NEW_TEACHER, headers=bearer(student))
    assert response.status_code == 403
    assert response.json()["type"] == "forbidden"


@pytest.mark.parametrize("role", ["teacher", "admin"])
def test_teacher_and_admin_write(raw_client, role):
    headers = bearer(make_token(role))
    created = raw_client.post("/teachers", json=NEW_TEACHER, headers=headers)
    assert created.status_code == 201
    url = f"/teachers/{created.json()['id']}"
    assert raw_client.patch(url, json={"department": "Math"}, headers=headers).status_code == 200
    assert raw_client.delete(url, headers=headers).status_code == 204


def test_student_cannot_change_or_delete(raw_client, client):
    created = client.post("/students", json={"name": "A", "email": "a@x.org", "group": "A1"})
    url = f"/students/{created.json()['id']}"
    headers = bearer(make_token("student"))
    assert raw_client.patch(url, json={"name": "B"}, headers=headers).status_code == 403
    assert raw_client.delete(url, headers=headers).status_code == 403
    assert raw_client.get(url, headers=headers).status_code == 200


def test_open_routes_need_no_token(raw_client):
    assert raw_client.get("/health").status_code == 200
    assert raw_client.get("/metrics").status_code == 200
    assert raw_client.get("/ready").status_code == 200


def test_swagger_has_the_authorize_button(raw_client):
    schemes = raw_client.get("/openapi.json").json()["components"]["securitySchemes"]
    assert any(item["type"] == "http" and item["scheme"] == "bearer" for item in schemes.values())


def test_auth_service_down_at_start_is_503_then_recovers(raw_client, auth_service, monkeypatch):
    auth_service.down = True
    response = get(raw_client, make_token())
    assert response.status_code == 503
    assert response.json()["type"] == "service_unavailable"
    assert raw_client.get("/health").status_code == 200  # the pod is not restarted for it

    auth_service.down = False
    monkeypatch.setattr(auth, "RETRY_SECONDS", 0.0)
    assert get(raw_client, make_token()).status_code == 200


def test_key_is_cached_when_auth_service_goes_away(raw_client, auth_service):
    assert get(raw_client, make_token()).status_code == 200
    auth_service.down = True
    assert get(raw_client, make_token()).status_code == 200
    assert auth_service.calls == 1


def test_bad_tokens_do_not_flood_auth_service(raw_client, auth_service):
    assert get(raw_client, make_token()).status_code == 200
    for _ in range(5):
        assert get(raw_client, make_token(kid="unknown")).status_code == 401
    assert auth_service.calls == 1  # the key set was fetched a moment ago


def test_new_key_is_picked_up(raw_client, auth_service, monkeypatch):
    """Key rotation: a token with a new kid works after one more fetch."""
    assert get(raw_client, make_token()).status_code == 200
    new_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    auth_service.keys["rotated"] = new_key.public_key()
    monkeypatch.setattr(auth, "REFETCH_SECONDS", 0.0)
    assert get(raw_client, make_token(key=new_key, kid="rotated")).status_code == 200
    assert auth_service.calls == 2
