"""make demo (services/demo/README.md -> Demo mode): it finds logins that make the demo work."""

import importlib.util

import pytest

from helm import DEPLOY, MAKEFILE

SPEC = importlib.util.spec_from_file_location("demo_script", DEPLOY / "demo" / "demo.py")
demo = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(demo)

T1, T2 = "teacher-1", "teacher-2"


def warning(teacher: str, course: str, student: str = "s-x") -> dict:
    return {"teacher_id": teacher, "course_id": course, "student_id": student}


def fake_gateway(warnings: list[dict], classes=None, enrolled=None) -> tuple[list[str], object]:
    """The portal API as the script sees it; returns the calls made."""
    calls: list[str] = []
    classes = classes if classes is not None else [
        {"weekday": "wednesday", "start_time": "11:30"},
        {"weekday": "monday", "start_time": "15:00"},
    ]  # fmt: skip
    enrolled = enrolled if enrolled is not None else [{"student_id": "s-1"}]

    def call(method: str, path: str, body: dict | None) -> dict:
        calls.append(f"{method} {path}")
        if path == "/api/anomaly/runs":
            return {"id": "run-1"}
        if path.startswith("/api/anomaly/warnings"):
            return {"items": warnings}
        if path.startswith("/api/schedule/classes"):
            return {"items": classes}
        if path.startswith("/api/curriculum/course-enrolments"):
            return {"items": enrolled}
        if path.startswith("/api/people/teachers/"):
            return {"email": f"{path.rsplit('/', 1)[1]}@example.com"}
        if path.startswith("/api/people/students/"):
            return {"email": f"{path.rsplit('/', 1)[1]}@example.com"}
        raise AssertionError(f"unexpected call {method} {path}")

    return calls, call


def test_the_teacher_with_the_most_warnings_is_chosen_so_the_warnings_tab_is_not_empty():
    warnings = [warning(T1, "c-1"), warning(T2, "c-2"), warning(T2, "c-2", "s-y")]
    assert demo.pick_teacher(warnings) == (T2, "c-2")
    assert demo.pick_teacher([]) is None


def test_prepare_scans_first_then_picks_a_class_and_a_student_of_that_course():
    calls, api = fake_gateway([warning(T1, "c-1"), warning(T1, "c-1", "s-2")])
    picked = demo.prepare(api)
    assert calls[0] == "POST /api/anomaly/runs"  # fresh warnings before choosing
    assert "GET /api/schedule/classes?course_id=c-1&limit=50" in calls
    assert "GET /api/curriculum/course-enrolments?course_id=c-1&limit=50" in calls
    assert picked == {
        "teacher": f"{T1}@example.com",
        "student": "s-1@example.com",
        "class": "monday 15:00",  # the first class of the week, not the first in the list
        "warnings": 2,
    }


@pytest.mark.parametrize(
    ("warnings", "classes", "enrolled"),
    [([], None, None), ([warning(T1, "c-1")], [], None), ([warning(T1, "c-1")], None, [])],
)
def test_without_seed_data_it_says_what_to_do(warnings, classes, enrolled):
    _, api = fake_gateway(warnings, classes, enrolled)
    with pytest.raises(demo.DemoError, match="make seed"):
        demo.prepare(api)


def test_cheat_sheet_names_every_tab_and_login_but_no_password():
    picked = {"teacher": "t@example.com", "student": "s@example.com", "warnings": 3}
    sheet = demo.cheat_sheet({**picked, "class": "monday 08:00"})
    for url in demo.TABS.values():
        assert url in sheet
    assert "t@example.com" in sheet and "s@example.com" in sheet and demo.ADMIN_EMAIL in sheet
    assert "make passwords" in sheet


def test_no_password_reaches_a_command_line():
    """The seed password goes to the script in the environment only (CLAUDE.md rule 8)."""
    text = MAKEFILE.read_text(encoding="utf-8")
    recipe = text.split("\ndemo:", 1)[1].split("\n\n", 1)[0]
    assert 'DEMO_PASSWORD="$$(kubectl' in recipe
    assert "demo.py on" in recipe and "$(DEMO_PASSWORD)" not in recipe
    assert "MIN_STAY_SECONDS=60" in recipe
    off = text.split("\ndemo-off:", 1)[1].split("\n\n", 1)[0]
    assert "demo.py off" in off and "MIN_STAY_SECONDS=600" in off
