"""Features from known records (decision 042)."""

import uuid
from datetime import UTC, datetime, timedelta

from conftest import MONDAY, course

from app.features import MIN_SESSIONS, Record, build_rows

COURSE, TEACHER = uuid.uuid4(), uuid.uuid4()


def records(student: uuid.UUID, pattern: list[bool], late: float = 2.0) -> list[Record]:
    """One student, Monday and Thursday sessions in order; True = present."""
    result = []
    for i, present in enumerate(pattern):
        opened = MONDAY + timedelta(weeks=i // 2, days=0 if i % 2 == 0 else 3)
        result.append(
            Record(
                uuid.uuid4(), COURSE, TEACHER, opened, student, present, late if present else None
            )
        )
    return result


def row_of(student: uuid.UUID, rows):
    return next(r for r in rows if r.student_id == student)


def test_rate_drop_streak_and_lateness():
    a, b = uuid.uuid4(), uuid.uuid4()
    # 12 sessions in 6 weeks: a attends the first 8, misses the last 4; b attends all.
    data = records(a, [True] * 8 + [False] * 4, late=6.0) + records(b, [True] * 12)
    rows = build_rows(data)
    ra, rb = row_of(a, rows), row_of(b, rows)
    assert ra.sessions == 12 and round(ra.rate, 3) == round(8 / 12, 3)
    assert ra.class_rate == (8 / 12 + 1) / 2
    assert ra.rate_vs_class < 0 < rb.rate_vs_class
    # Recent = the 2 weeks up to the newest session: the last 4 sessions.
    assert (ra.recent_rate, ra.before_rate, ra.drop) == (0.0, 1.0, -1.0)
    assert ra.streak == 4 and rb.streak == 0
    assert ra.late == 6.0


def test_weekday_gap_finds_the_skipped_day():
    a = uuid.uuid4()
    rows = build_rows(records(a, [False, True] * 6))  # every Monday absent
    (row,) = rows
    assert row.worst_weekday == "monday"
    assert row.weekday_gap == 1.0


def test_too_few_sessions_are_not_scored():
    a, b = uuid.uuid4(), uuid.uuid4()
    rows = build_rows(records(a, [True] * (MIN_SESSIONS - 1)) + records(b, [True] * MIN_SESSIONS))
    assert [r.student_id for r in rows] == [b]


def test_numbers_hold_no_id():
    """What may go to the LLM (decision 042): figures only."""
    rows = build_rows([Record.parse(item) for item in course(students=5)])
    text = str([r.numbers() for r in rows])
    assert all(str(value) not in text for r in rows for value in (r.student_id, r.course_id))
    assert "teacher" not in text


def test_parse_reads_an_api_row():
    item = {
        "session_id": str(uuid.uuid4()), "course_id": str(COURSE), "teacher_id": str(TEACHER),
        "opened_at": "2026-11-09T08:00:00Z", "student_id": str(uuid.uuid4()),
        "present": False, "minutes_late": None,
    }  # fmt: skip
    record = Record.parse(item)
    assert record.opened_at == datetime(2026, 11, 9, 8, tzinfo=UTC)
    assert record.present is False and record.minutes_late is None
