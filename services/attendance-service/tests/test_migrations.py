"""Migrations and the database rules of decision 038 (they hold for every writer)."""

import uuid

import psycopg
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import PASSWORD, alembic_config, url_for
from sqlalchemy import create_engine

from app.models import Base

TABLES = {"sessions", "roster", "check_ins"}


def connect(port: int, database: str = "attendance", autocommit: bool = False):
    return psycopg.connect(
        f"host=127.0.0.1 port={port} user=attendance dbname={database} password={PASSWORD}",
        autocommit=autocommit,
    )


def tables(port: int, database: str) -> set[str]:
    with connect(port, database) as connection:
        rows = connection.execute(
            "select table_name from information_schema.tables where table_schema = 'public'"
        ).fetchall()
    return {row[0] for row in rows}


def test_upgrade_creates_the_tables_and_downgrade_removes_them(server):
    """A scratch database, so the shared one used by the other tests stays untouched."""
    with connect(server, autocommit=True) as admin:
        admin.execute("drop database if exists scratch")
        admin.execute("create database scratch")
    config = alembic_config(url_for(server, "scratch"))
    command.upgrade(config, "head")
    assert TABLES <= tables(server, "scratch")
    command.downgrade(config, "base")
    assert not TABLES & tables(server, "scratch")


def test_models_and_migration_describe_the_same_schema(database_url):
    engine = create_engine(database_url)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert diff == []


def refused(connection: psycopg.Connection, sql: str, params: tuple, constraint: str) -> None:
    try:
        connection.execute(sql, params)
    except psycopg.errors.IntegrityError as error:
        assert error.diag.constraint_name == constraint
    else:
        raise AssertionError(f"accepted: {sql}")


def test_database_refuses_off_roster_and_double_check_ins(server, database_url):
    with connect(server, autocommit=True) as connection:
        connection.execute("truncate check_ins, roster, sessions")
        session = connection.execute(
            "insert into sessions (class_id, course_id, teacher_id, opened_at, closes_at) "
            "values (%s, %s, %s, now(), now() + interval '15 minutes') returning id",
            (uuid.uuid4(), uuid.uuid4(), uuid.uuid4()),
        ).fetchone()[0]
        student = uuid.uuid4()
        connection.execute("insert into roster values (%s, %s)", (session, student))
        insert = "insert into check_ins (session_id, student_id) values (%s, %s)"
        refused(connection, insert, (session, uuid.uuid4()), "fk_check_ins_roster")
        connection.execute(insert, (session, student))
        refused(connection, insert, (session, student), "uq_check_ins_session_student")
        refused(
            connection,
            "insert into sessions (class_id, course_id, teacher_id, opened_at, closes_at) "
            "values (%s, %s, %s, now(), now())",
            (uuid.uuid4(), uuid.uuid4(), uuid.uuid4()),
            "ck_sessions_times",
        )
