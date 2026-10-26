"""The schema itself enforces the rules of decision 019, for every writer (not only the API)."""

import psycopg
import pytest
from alembic import command
from conftest import PASSWORD, alembic_config, url_for

TABLES = {"users", "refresh_tokens"}


def connect(port: int, database: str = "auth") -> psycopg.Connection:
    return psycopg.connect(
        f"host=127.0.0.1 port={port} user=auth dbname={database} password={PASSWORD}",
        autocommit=True,
    )


def tables(port: int, database: str) -> set[str]:
    with connect(port, database) as connection:
        rows = connection.execute(
            "select table_name from information_schema.tables where table_schema = 'public'"
        ).fetchall()
    return {row[0] for row in rows}


def add_user(connection: psycopg.Connection, email: str, role: str = "student") -> str:
    return connection.execute(
        "insert into users (email, password_hash, role) values (%s, 'x', %s) returning id",
        (email, role),
    ).fetchone()[0]


@pytest.fixture
def db(server, database_url):
    """A connection to the migrated `auth` database, emptied before and after the test."""
    with connect(server) as connection:
        connection.execute("truncate users, refresh_tokens")
        yield connection
        connection.execute("truncate users, refresh_tokens")


def test_upgrade_from_empty_creates_both_tables_and_downgrade_removes_them(server):
    """A scratch database, so the shared one used by the other tests stays untouched."""
    with connect(server) as admin:
        admin.execute("create database scratch")

    config = alembic_config(url_for(server, "scratch"))
    command.upgrade(config, "head")
    assert TABLES <= tables(server, "scratch")

    command.downgrade(config, "base")
    assert not TABLES & tables(server, "scratch")


def test_email_is_unique_ignoring_case(db):
    add_user(db, "ana@uni.example")
    for duplicate in ("ana@uni.example", "ANA@Uni.Example"):
        with pytest.raises(psycopg.errors.UniqueViolation) as error:
            add_user(db, duplicate)
        assert error.value.diag.constraint_name == "uq_users_email"


def test_unknown_role_is_rejected(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        add_user(db, "eve@uni.example", role="superuser")


def test_deleting_a_user_deletes_their_refresh_tokens(db):
    """Otherwise a deleted user could keep getting new access tokens."""
    user_id = add_user(db, "ana@uni.example")
    db.execute(
        "insert into refresh_tokens (user_id, token_hash, expires_at) "
        "values (%s, %s, now() + interval '7 days')",
        (user_id, "a" * 64),
    )
    db.execute("delete from users where id = %s", (user_id,))
    assert db.execute("select count(*) from refresh_tokens").fetchone()[0] == 0
