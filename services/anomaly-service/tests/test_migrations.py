"""Migrations match the models (decision 018)."""

import psycopg
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import PASSWORD, alembic_config, url_for
from sqlalchemy import create_engine

from app.models import Base

TABLES = {"runs", "warnings"}


def tables(port: int, database: str) -> set[str]:
    with psycopg.connect(
        f"host=127.0.0.1 port={port} user=anomaly dbname={database} password={PASSWORD}"
    ) as connection:
        rows = connection.execute(
            "select table_name from information_schema.tables where table_schema = 'public'"
        ).fetchall()
    return {row[0] for row in rows}


def test_upgrade_creates_the_tables_and_downgrade_removes_them(server):
    with psycopg.connect(
        f"host=127.0.0.1 port={server} user=anomaly dbname=anomaly password={PASSWORD}",
        autocommit=True,
    ) as admin:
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
