import psycopg
from alembic import command
from conftest import PASSWORD, alembic_config, url_for


def connect(port: int, database: str = "classes", autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(
        f"host=127.0.0.1 port={port} user=classes dbname={database} password={PASSWORD}",
        autocommit=autocommit,
    )


def tables(port: int, database: str) -> set[str]:
    with connect(port, database) as connection:
        rows = connection.execute(
            "select table_name from information_schema.tables where table_schema = 'public'"
        ).fetchall()
    return {row[0] for row in rows}


def test_upgrade_from_empty_creates_both_tables_and_downgrade_removes_them(server):
    """A scratch database, so the shared one used by the other tests stays untouched."""
    with connect(server, autocommit=True) as admin:
        admin.execute("create database scratch")

    config = alembic_config(url_for(server, "scratch"))
    command.upgrade(config, "head")
    assert {"rooms", "classes"} <= tables(server, "scratch")

    command.downgrade(config, "base")
    assert not {"rooms", "classes"} & tables(server, "scratch")


def refused(connection: psycopg.Connection, sql: str, constraint: str) -> None:
    try:
        connection.execute(sql)
    except psycopg.errors.IntegrityError as error:
        assert error.diag.constraint_name == constraint
    else:
        raise AssertionError(f"accepted: {sql}")


def test_database_refuses_bad_capacity_times_and_weekday(server, database_url):
    """The checks live in the schema, so a script or psql cannot break them either."""
    with connect(server, autocommit=True) as connection:
        connection.execute("delete from classes")
        connection.execute("delete from rooms")
        room = connection.execute(
            "insert into rooms (name, building, capacity) values ('A1', 'Main', 10) returning id"
        ).fetchone()[0]
        for capacity in (0, -5):
            refused(
                connection,
                "insert into rooms (name, building, capacity) "
                f"values ('B{capacity}', 'M', {capacity})",
                "ck_rooms_capacity",
            )
        refused(
            connection,
            "insert into rooms (name, building, capacity) values ('a1', 'Main', 10)",
            "uq_rooms_name",
        )

        def new_class(weekday: str, start: str, end: str) -> str:
            return (
                "insert into classes (name, teacher_id, room_id, weekday, start_time, end_time) "
                f"values ('c', gen_random_uuid(), '{room}', '{weekday}', '{start}', '{end}')"
            )

        refused(connection, new_class("monday", "11:00", "10:00"), "ck_classes_times")
        refused(connection, new_class("monday", "10:00", "10:00"), "ck_classes_times")
        refused(connection, new_class("Monday", "10:00", "11:00"), "ck_classes_weekday")
        connection.execute(new_class("monday", "10:00", "11:00"))
        connection.execute("delete from classes")
        connection.execute("delete from rooms")
