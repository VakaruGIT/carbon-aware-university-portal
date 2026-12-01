"""Token check of decision 024: who gets in, and what happens when auth-service is away."""

import httpx
import jwt
import pytest
from conftest import KID, RSA_KEY, make_token
from cryptography.hazmat.primitives.asymmetric import rsa

from app import auth

PROBLEM = "application/problem+json"
NEW_TEACHER = {"name": "Dr. Test", "email": "dr.test@example.com", "department": "CS"}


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


def test_only_an_admin_writes_people(raw_client):
    """Decision 050: a teacher reads students and teachers but changes none of them."""
    admin, teacher = bearer(make_token("admin")), bearer(make_token("teacher"))
    assert raw_client.post("/teachers", json=NEW_TEACHER, headers=teacher).status_code == 403
    created = raw_client.post("/teachers", json=NEW_TEACHER, headers=admin)
    assert created.status_code == 201
    url = f"/teachers/{created.json()['id']}"
    me = bearer(make_token("teacher", person_id=created.json()["id"]))  # not even the own record
    assert raw_client.patch(url, json={"department": "Math"}, headers=me).status_code == 403
    assert raw_client.delete(url, headers=teacher).status_code == 403
    student = {"name": "A", "email": "a@x.org", "group": "A1"}
    assert raw_client.post("/students", json=student, headers=teacher).status_code == 403
    assert raw_client.patch(url, json={"department": "Math"}, headers=admin).status_code == 200
    assert raw_client.delete(url, headers=admin).status_code == 204


def test_student_cannot_change_or_delete(raw_client, client):
    created = client.post("/students", json={"name": "A", "email": "a@x.org", "group": "A1"})
    url = f"/students/{created.json()['id']}"
    headers = bearer(make_token("student", person_id=created.json()["id"]))  # own record (036)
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


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(httpx.Response(500), id="5xx"),
        pytest.param(httpx.Response(200, text="<html>"), id="not JSON"),
        pytest.param(
            httpx.Response(200, json={"keys": [{"kty": "RSA", "kid": "x"}]}), id="bad key"
        ),
        pytest.param(httpx.Response(200, json={}), id="no keys field"),
    ],
)
def test_broken_key_answer_is_503_not_401(raw_client, auth_service, monkeypatch, answer):
    """The caller did nothing wrong, so a UI must not log the user out."""
    monkeypatch.setattr(
        auth, "TRANSPORT", httpx.MockTransport(lambda request, answer=answer: answer)
    )
    assert get(raw_client, make_token()).status_code == 503


def test_token_without_kid_is_401(raw_client):
    claims = jwt.decode(make_token(), options={"verify_signature": False})
    token = jwt.encode(claims, RSA_KEY, algorithm="RS256")
    assert get(raw_client, token).status_code == 401


def test_unknown_kid_while_auth_service_is_down_is_503(raw_client, auth_service, monkeypatch):
    """A new key we could not fetch is not the caller's fault: 503, not 401."""
    assert get(raw_client, make_token()).status_code == 200
    auth_service.down = True
    monkeypatch.setattr(auth, "REFETCH_SECONDS", 0.0)
    assert get(raw_client, make_token(kid="rotated")).status_code == 503
    monkeypatch.setattr(auth, "REFETCH_SECONDS", 30.0)
    assert get(raw_client, make_token(kid="rotated")).status_code == 503  # still not 401
    assert get(raw_client, make_token()).status_code == 200  # the cached key still works


def test_empty_or_huge_key_answer_keeps_the_old_keys(raw_client, auth_service, monkeypatch):
    assert get(raw_client, make_token()).status_code == 200
    monkeypatch.setattr(auth, "REFETCH_SECONDS", 0.0)
    for answer in (httpx.Response(200, json={"keys": []}), httpx.Response(200, text="x" * 70_000)):
        monkeypatch.setattr(
            auth, "TRANSPORT", httpx.MockTransport(lambda request, answer=answer: answer)
        )
        assert get(raw_client, make_token(kid="other")).status_code == 503
        assert get(raw_client, make_token()).status_code == 200  # the cached key still works
