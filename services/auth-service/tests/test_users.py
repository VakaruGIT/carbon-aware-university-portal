"""Vital paths of the admin routes: role checks, sessions end on change, last admin stays."""

import pytest

from app import passwords
from app.db import get_engine

PASSWORD = "correct horse battery"


def add_user(email: str, role: str) -> str:
    with get_engine().begin() as connection:
        return connection.exec_driver_sql(
            "insert into users (email, password_hash, role) values (%s, %s, %s) returning id",
            (email, passwords.hash_password(PASSWORD), role),
        ).scalar_one()


def login(client, email: str, password: str = PASSWORD) -> dict:
    response = client.post("/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.json()
    return response.json()


def as_user(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
def admin(client) -> dict:
    """Headers of a logged-in admin; the admin's id is in ["id"]."""
    user_id = add_user("admin@uni.example", "admin")
    return {"headers": as_user(login(client, "admin@uni.example")), "id": user_id}


def test_only_an_admin_can_manage_users(client, admin):
    add_user("ana@uni.example", "teacher")
    teacher = as_user(login(client, "ana@uni.example"))

    assert client.get("/users").status_code == 401  # not logged in
    response = client.get("/users", headers=teacher)
    assert response.status_code == 403 and response.json()["type"] == "forbidden"
    new = {"email": "x@uni.example", "password": PASSWORD, "role": "admin"}
    assert client.post("/users", json=new, headers=teacher).status_code == 403

    assert client.get("/users", headers=admin["headers"]).json()["total"] == 2


def test_admin_creates_a_user_who_can_then_log_in(client, admin):
    body = {"email": "Bob@Uni.Example", "password": PASSWORD, "role": "student"}
    response = client.post("/users", json=body, headers=admin["headers"])
    assert response.status_code == 201
    user = response.json()
    assert response.headers["Location"] == f"/users/{user['id']}"
    assert user["email"] == "bob@uni.example" and user["role"] == "student"
    assert "password" not in str(user)  # neither the password nor its hash

    assert login(client, "bob@uni.example")["role"] == "student"

    again = client.post("/users", json=body, headers=admin["headers"])
    assert again.status_code == 409 and again.json()["type"] == "email_taken"


def test_short_password_and_unknown_role_are_rejected(client, admin):
    for body in (
        {"email": "c@uni.example", "password": "short", "role": "student"},
        {"email": "c@uni.example", "password": PASSWORD, "role": "superuser"},
    ):
        response = client.post("/users", json=body, headers=admin["headers"])
        assert response.status_code == 422 and response.json()["type"] == "validation_error"


def test_a_demoted_admin_loses_the_admin_routes_at_once(client, admin):
    """The role is read from the database, so the old token no longer opens /users."""
    other_id = add_user("eve@uni.example", "admin")
    eve = login(client, "eve@uni.example")
    assert client.get("/users", headers=as_user(eve)).status_code == 200

    demote = client.patch(f"/users/{other_id}", json={"role": "student"}, headers=admin["headers"])
    assert demote.status_code == 200
    assert client.get("/users", headers=as_user(eve)).status_code == 403
    # and the old session is over: the refresh token no longer works
    assert client.post("/refresh", json={"refresh_token": eve["refresh_token"]}).status_code == 401


def test_a_new_password_ends_all_sessions_of_that_user(client, admin):
    user_id = add_user("ana@uni.example", "teacher")
    ana = login(client, "ana@uni.example")

    new_password = "a brand new password"
    change = client.patch(
        f"/users/{user_id}", json={"password": new_password}, headers=admin["headers"]
    )
    assert change.status_code == 200
    assert client.post("/refresh", json={"refresh_token": ana["refresh_token"]}).status_code == 401
    assert login(client, "ana@uni.example", new_password)["role"] == "teacher"


def test_the_last_admin_cannot_be_deleted_or_demoted(client, admin):
    """Otherwise nobody could manage users any more."""
    url = f"/users/{admin['id']}"
    for response in (
        client.delete(url, headers=admin["headers"]),
        client.patch(url, json={"role": "teacher"}, headers=admin["headers"]),
    ):
        assert response.status_code == 409 and response.json()["type"] == "last_admin"

    # With a second admin it is allowed.
    add_user("eve@uni.example", "admin")
    assert client.delete(url, headers=admin["headers"]).status_code == 204


def test_unknown_user_is_404(client, admin):
    response = client.get("/users/00000000-0000-4000-8000-000000000000", headers=admin["headers"])
    assert response.status_code == 404 and response.json()["type"] == "not_found"
