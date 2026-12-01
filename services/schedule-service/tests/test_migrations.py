import psycopg
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import PASSWORD, alembic_config, url_for
from sqlalchemy import create_engine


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


def test_upgrade_from_empty_creates_the_tables_and_downgrade_removes_them(server):
    """A scratch database, so the shared one used by the other tests stays untouched."""
    with connect(server, autocommit=True) as admin:
        admin.execute("create database scratch")

    config = alembic_config(url_for(server, "scratch"))
    command.upgrade(config, "head")
    assert {"rooms", "classes", "holidays"} <= tables(server, "scratch")

    command.downgrade(config, "base")
    assert not {"rooms", "classes", "holidays"} & tables(server, "scratch")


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
                "insert into classes (course_id, semester_id, teacher_id, room_id, weekday, "
                "start_time, end_time) values (gen_random_uuid(), gen_random_uuid(), "
                f"gen_random_uuid(), '{room}', '{weekday}', '{start}', '{end}')"
            )

        refused(connection, new_class("monday", "11:00", "10:00"), "ck_classes_times")
        refused(connection, new_class("monday", "10:00", "10:00"), "ck_classes_times")
        refused(connection, new_class("Monday", "10:00", "11:00"), "ck_classes_weekday")
        connection.execute(new_class("monday", "10:00", "11:00"))
        connection.execute("delete from classes")
        connection.execute("delete from rooms")


def test_0002_deletes_the_old_classes_and_keeps_the_rooms(server):
    """Decision 032: old classes have no course and are seed data only."""
    with connect(server, autocommit=True) as admin:
        admin.execute("create database step26")
    config = alembic_config(url_for(server, "step26"))
    command.upgrade(config, "0001")
    with connect(server, "step26", autocommit=True) as connection:
        room = connection.execute(
            "insert into rooms (name, building, capacity) values ('S1', 'Main', 24) returning id"
        ).fetchone()[0]
        connection.execute(
            "insert into classes (name, teacher_id, room_id, weekday, start_time, end_time) "
            f"values ('Old', gen_random_uuid(), '{room}', 'monday', '10:00', '11:30')"
        )
    command.upgrade(config, "head")
    with connect(server, "step26") as connection:
        assert connection.execute("select count(*) from classes").fetchone()[0] == 0
        assert connection.execute("select count(*) from rooms").fetchone()[0] == 1
        columns = {
            row[0]
            for row in connection.execute(
                "select column_name from information_schema.columns where table_name = 'classes'"
            )
        }
    assert {"course_id", "semester_id", "teacher_id"} <= columns and "name" not in columns
    command.downgrade(config, "0001")  # back to the old columns, without rows


def test_models_and_migrations_describe_the_same_schema(database_url):
    """A column or index added to models.py without a migration fails here."""
    from app.models import Base

    engine = create_engine(database_url)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert diff == []
