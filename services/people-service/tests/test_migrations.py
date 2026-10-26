import psycopg
from alembic import command
from conftest import PASSWORD, alembic_config, url_for


def tables(port: int, database: str) -> set[str]:
    with psycopg.connect(
        f"host=127.0.0.1 port={port} user=people dbname={database} password={PASSWORD}"
    ) as connection:
        rows = connection.execute(
            "select table_name from information_schema.tables where table_schema = 'public'"
        ).fetchall()
    return {row[0] for row in rows}


def test_upgrade_from_empty_creates_both_tables_and_downgrade_removes_them(server):
    """A scratch database, so the shared one used by the other tests stays untouched."""
    with psycopg.connect(
        f"host=127.0.0.1 port={server} user=people dbname=people password={PASSWORD}",
        autocommit=True,
    ) as admin:
        admin.execute("create database scratch")

    config = alembic_config(url_for(server, "scratch"))
    command.upgrade(config, "head")
    assert {"students", "teachers"} <= tables(server, "scratch")

    command.downgrade(config, "base")
    assert not {"students", "teachers"} & tables(server, "scratch")


def test_email_is_unique_ignoring_case_in_the_schema_itself(server, database_url):
    """The database enforces it for every writer, not only the API."""
    with psycopg.connect(
        f"host=127.0.0.1 port={server} user=people dbname=people password={PASSWORD}",
        autocommit=True,
    ) as connection:
        for table, column in (("teachers", "department"), ("students", "group_name")):
            connection.execute(f"delete from {table}")
            connection.execute(
                f"insert into {table} (name, email, {column}) values ('a', 'x@y.z', 'd')"
            )
            for duplicate in ("x@y.z", "X@Y.Z"):  # same address, same address in capitals
                try:
                    connection.execute(
                        f"insert into {table} (name, email, {column}) "
                        f"values ('b', '{duplicate}', 'd')"
                    )
                except psycopg.errors.UniqueViolation as error:
                    assert error.diag.constraint_name == f"uq_{table}_email"
                else:
                    raise AssertionError(f"{duplicate} was accepted twice in {table}")
            connection.execute(f"delete from {table}")
