"""The Isolation Forest and the "bad way" rule (decision 042)."""

from conftest import course

from app import model
from app.features import Record, build_rows


def rows_of(*courses: list[dict]):
    return build_rows([Record.parse(item) for records in courses for item in records])


def student_of(records: list[dict], index: int, students: int = 30) -> str:
    return records[index]["student_id"]  # the first session lists the students in order


def test_planted_patterns_are_flagged():
    planted = course(odd={0: "fade", 1: "weekday", 2: "streak", 3: "late"}, seed=7)
    rows = rows_of(planted, course(seed=2), course(seed=3), course(seed=4))
    flags = model.find(rows, contamination=0.04)
    flagged = {str(f.row.student_id) for f in flags}
    assert {student_of(planted, i) for i in range(4)} <= flagged
    assert [f.score for f in flags] == sorted(f.score for f in flags)  # strangest first
    assert all(f.score < 0 for f in flags)


def test_perfect_attendance_is_never_a_warning():
    """Unusual the good way: the forest may call it an outlier, the rule drops it."""
    perfect = course(odd={i: "perfect" for i in range(3)}, seed=5)
    rows = rows_of(perfect, course(seed=6))
    good = {student_of(perfect, i) for i in range(3)}
    for contamination in (0.05, 0.2, 0.5):
        flags = model.find(rows, contamination)
        assert not good & {str(f.row.student_id) for f in flags}


def test_same_rows_same_flags():
    rows = rows_of(course(odd={0: "fade"}, seed=8), course(seed=9))
    first = [(f.row.student_id, f.score) for f in model.find(rows, 0.05)]
    assert first == [(f.row.student_id, f.score) for f in model.find(rows, 0.05)]


def test_too_few_rows_flag_nothing():
    rows = rows_of(course(students=model.MIN_ROWS - 1, odd={0: "streak"}))
    assert model.find(rows, 0.2) == []
