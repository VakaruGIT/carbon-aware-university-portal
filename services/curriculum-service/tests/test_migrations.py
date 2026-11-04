"""Part 2 of step 25: the six tables, and the rules the database enforces for every writer."""

import uuid

import psycopg
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import PASSWORD, alembic_config, url_for
from sqlalchemy import create_engine

TABLES = {
    "programmes",
    "subjects",
    "semesters",
    "courses",
    "programme_enrolments",
    "course_enrolments",
}


def connect(port: int, database: str = "curriculum", **options) -> psycopg.Connection:
    return psycopg.connect(
        f"host=127.0.0.1 port={port} user=curriculum dbname={database} password={PASSWORD}",
        **options,
    )


def tables(port: int, database: str) -> set[str]:
    with connect(port, database) as connection:
        rows = connection.execute(
            "select table_name from information_schema.tables where table_schema = 'public'"
        ).fetchall()
    return {row[0] for row in rows}


def test_upgrade_from_empty_creates_the_six_tables_and_downgrade_removes_them(server):
    """A scratch database, so the shared one used by the other tests stays untouched."""
    with connect(server, autocommit=True) as admin:
        admin.execute("create database scratch")

    config = alembic_config(url_for(server, "scratch"))
    command.upgrade(config, "head")
    assert TABLES <= tables(server, "scratch")

    command.downgrade(config, "base")
    assert not TABLES & tables(server, "scratch")


def test_models_and_migration_describe_the_same_schema(database_url):
    """A column or constraint added to models.py without a migration fails here."""
    from app.models import Base

    engine = create_engine(database_url)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert diff == []


@pytest.fixture
def sql(server, database_url):
    """A psql-like connection to the migrated database; every statement commits at once."""
    with connect(server, autocommit=True) as connection:
        connection.execute(f"truncate {', '.join(TABLES)} cascade")
        yield connection


def programme(sql, code: str = "BCS") -> uuid.UUID:
    return sql.execute(
        "insert into programmes (code, name, degree, semesters, ects_total) "
        "values (%s, 'Computer Science', 'bachelor', 6, 180) returning id",
        (code,),
    ).fetchone()[0]


def subject(sql, programme_id, code: str = "BCS-1-01") -> uuid.UUID:
    return sql.execute(
        "insert into subjects (code, name, ects, programme_id, semester_number) "
        "values (%s, 'Programming 1', 5, %s, 1) returning id",
        (code, programme_id),
    ).fetchone()[0]


def semester(sql, name: str = "Winter 2026/27") -> uuid.UUID:
    return sql.execute(
        "insert into semesters (name, start_date, end_date) "
        "values (%s, '2026-10-01', '2027-01-31') returning id",
        (name,),
    ).fetchone()[0]


def course(sql, subject_id, semester_id) -> uuid.UUID:
    return sql.execute(
        "insert into courses (subject_id, semester_id, teacher_id) "
        "values (%s, %s, %s) returning id",
        (subject_id, semester_id, uuid.uuid4()),
    ).fetchone()[0]


@pytest.mark.parametrize(
    ("make", "duplicate", "constraint"),
    [
        (
            lambda sql: programme(sql, "BCS"),
            lambda sql: programme(sql, "bcs"),
            "uq_programmes_code",
        ),
        (
            lambda sql: subject(sql, programme(sql), "BCS-1-01"),
            lambda sql: subject(sql, programme(sql, "BDS"), "bcs-1-01"),
            "uq_subjects_code",
        ),
        (
            lambda sql: semester(sql, "Winter 2026/27"),
            lambda sql: semester(sql, "WINTER 2026/27"),
            "uq_semesters_name",
        ),
    ],
)
def test_codes_and_semester_names_are_unique_ignoring_case(sql, make, duplicate, constraint):
    make(sql)
    with pytest.raises(psycopg.errors.UniqueViolation) as error:
        duplicate(sql)
    assert error.value.diag.constraint_name == constraint


def test_one_course_per_subject_and_semester_and_one_enrolment_per_student(sql):
    subject_id, semester_id = subject(sql, programme(sql)), semester(sql)
    course_id = course(sql, subject_id, semester_id)
    with pytest.raises(psycopg.errors.UniqueViolation) as error:
        course(sql, subject_id, semester_id)
    assert error.value.diag.constraint_name == "uq_courses_subject_semester"

    student = uuid.uuid4()
    insert = "insert into course_enrolments (student_id, course_id) values (%s, %s)"
    sql.execute(insert, (student, course_id))
    with pytest.raises(psycopg.errors.UniqueViolation) as error:
        sql.execute(insert, (student, course_id))
    assert error.value.diag.constraint_name == "uq_course_enrolments_student_course"


def test_a_student_has_one_programme_enrolment(sql):
    programme_id, student = programme(sql), uuid.uuid4()
    insert = (
        "insert into programme_enrolments (student_id, programme_id, semester_number) "
        "values (%s, %s, 1)"
    )
    sql.execute(insert, (student, programme_id))
    with pytest.raises(psycopg.errors.UniqueViolation):
        sql.execute(insert, (student, programme(sql, "BDS")))


@pytest.mark.parametrize(
    ("statement", "constraint"),
    [
        (
            "insert into programmes (code, name, degree, semesters, ects_total) "
            "values ('X', 'x', 'phd', 6, 180)",
            "ck_programmes_degree",
        ),
        (
            "insert into semesters (name, start_date, end_date) "
            "values ('Backwards', '2027-01-31', '2026-10-01')",
            "ck_semesters_dates",
        ),
    ],
)
def test_impossible_values_are_refused(sql, statement, constraint):
    with pytest.raises(psycopg.errors.CheckViolation) as error:
        sql.execute(statement)
    assert error.value.diag.constraint_name == constraint


def test_a_programme_with_subjects_cannot_be_deleted(sql):
    """ON DELETE RESTRICT: no subject, course or enrolment is ever lost by accident."""
    programme_id = programme(sql)
    subject(sql, programme_id)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        sql.execute("delete from programmes where id = %s", (programme_id,))
