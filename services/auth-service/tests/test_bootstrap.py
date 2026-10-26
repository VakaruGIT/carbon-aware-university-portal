"""First admin from the Secret: created once, never overwritten."""

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.bootstrap import bootstrap
from app.db import get_engine

PASSWORD = "first admin password"


def test_first_admin_is_created_once_and_can_log_in(client):
    with Session(get_engine()) as session:
        assert bootstrap(session, "Admin@Uni.Example", PASSWORD) is True
        assert bootstrap(session, "admin@uni.example", "another password") is False

    login = client.post("/login", json={"email": "admin@uni.example", "password": PASSWORD})
    assert login.status_code == 200 and login.json()["role"] == "admin"


def test_an_existing_admin_is_never_changed(client):
    """Runs on every upgrade: a password the admin changed later must not be reset."""
    with Session(get_engine()) as session:
        bootstrap(session, "admin@uni.example", PASSWORD)
        assert bootstrap(session, "other@uni.example", "another password") is False
    answer = client.post("/login", json={"email": "other@uni.example", "password": "x" * 10})
    assert answer.status_code == 401  # no second admin was added


def test_email_of_a_non_admin_is_not_promoted(client):
    """No admin yet, but a student has the configured e-mail: stop, do not promote them."""
    with Session(get_engine()) as session:
        session.execute(
            text(
                "insert into users (email, password_hash, role) "
                "values ('admin@uni.example', 'x', 'student')"
            )
        )
        session.commit()
        with pytest.raises(SystemExit):
            bootstrap(session, "admin@uni.example", PASSWORD)
