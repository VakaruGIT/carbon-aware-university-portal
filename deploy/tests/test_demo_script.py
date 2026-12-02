"""make demo (services/demo/README.md -> Demo mode): it finds logins that make the demo work."""

import importlib.util
import json
from datetime import date
from urllib.parse import unquote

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


def test_cheat_sheet_names_every_tab_login_and_the_passwords():
    """The presenter asked for the passwords in the terminal that runs make demo."""
    picked = {"teacher": "t@example.com", "student": "s@example.com", "warnings": 3}
    sheet = demo.cheat_sheet({**picked, "class": "monday 08:00"}, "seed-pw-1", "grafana-pw-2")
    for name, url in demo.TABS.items():
        assert (url if name != "Traces" else "Explore, data source Tempo") in sheet
    assert "t@example.com" in sheet and "s@example.com" in sheet and demo.ADMIN_EMAIL in sheet
    assert "seed-pw-1" in sheet and "grafana-pw-2" in sheet
    assert "make passwords" in demo.cheat_sheet({**picked, "class": "monday 08:00"})  # unknown


def test_each_ui_tab_has_its_email_filled_in_and_never_a_password():
    picked = {"teacher": "t.one@example.com", "student": "s.two@example.com"}
    urls = demo.tab_urls(picked)
    assert urls["Teacher"] == "https://teacher.localhost:8443/?email=t.one%40example.com"
    assert urls["Student"] == "https://student.localhost:8443/?email=s.two%40example.com"
    assert urls["Admin"].endswith("/?email=" + demo.ADMIN_EMAIL.replace("@", "%40"))
    assert urls["Showcase"] == demo.TABS["Showcase"] and urls["Traces"] == demo.TABS["Traces"]
    assert all("password" not in url for url in urls.values())


def test_no_password_reaches_a_command_line():
    """The seed password goes to the script in the environment only (CLAUDE.md rule 8)."""
    text = MAKEFILE.read_text(encoding="utf-8")
    recipe = text.split("\ndemo:", 1)[1].split("\n\n", 1)[0]
    assert 'DEMO_PASSWORD="$$(kubectl' in recipe
    assert "demo.py on" in recipe and "$(DEMO_PASSWORD)" not in recipe
    assert "MIN_STAY_SECONDS=10$(comma)env.MAX_MOVES_PER_ROUND=4)" in recipe
    off = text.split("\ndemo-off:", 1)[1].split("\n\n", 1)[0]
    assert "demo.py off" in off and "MIN_STAY_SECONDS=600$(comma)env.MAX_MOVES_PER_ROUND=2)" in off


def test_a_slow_scan_is_not_reported_as_a_cluster_that_is_down(monkeypatch):
    """The scan waits for Groq (up to 60 s a batch): it gets SCAN_TIMEOUT; a timeout says so."""
    timeouts: list[float] = []

    class SlowConnection:
        def __init__(self, host, port, timeout, context):
            timeouts.append(timeout)

        def request(self, *args):
            raise TimeoutError("timed out")

        def close(self):
            pass

    monkeypatch.setattr(demo.http.client, "HTTPSConnection", SlowConnection)
    with pytest.raises(demo.DemoError, match="took longer than 300 s"):
        demo.gateway("token")("POST", demo.SCAN_PATH, None)
    with pytest.raises(demo.DemoError, match="took longer than 60 s"):
        demo.gateway("token")("GET", "/api/anomaly/warnings", None)
    assert timeouts == [demo.SCAN_TIMEOUT, 60]


# --- demo holiday (decision 052) and the traces tab (decision 049) ---


@pytest.mark.parametrize(
    ("today", "day"),
    [
        (date(2026, 11, 30), date(2026, 12, 1)),  # Monday -> Tuesday
        (date(2026, 12, 3), date(2026, 12, 4)),  # Thursday -> Friday
        (date(2026, 12, 4), date(2026, 11, 30)),  # Friday -> that Monday
        (date(2026, 12, 6), date(2026, 11, 30)),  # Sunday -> that Monday
    ],
)
def test_the_demo_holiday_is_in_this_week_but_never_today(today, day):
    """A holiday today would refuse the teacher's check-in in the same demo."""
    assert demo.demo_holiday_day(today) == day
    assert demo.demo_holiday_day(today) != today


def holiday_gateway(names: list[str]) -> tuple[list[str], list[dict], object]:
    calls: list[str] = []
    posted: list[dict] = []
    stored = [{"id": f"h-{n}", "name": name} for n, name in enumerate(names)]

    def call(method: str, path: str, body: dict | None) -> dict:
        calls.append(f"{method} {path}")
        if method == "GET" and path.startswith(demo.HOLIDAYS):
            return {"items": stored}
        if method == "POST" and path == demo.HOLIDAYS:
            posted.append(body)
            return {"id": "h-new", **body}
        if method == "DELETE":
            return {}
        raise AssertionError(f"unexpected call {method} {path}")

    return calls, posted, call


def test_make_demo_replaces_its_own_holiday_and_leaves_the_others():
    calls, posted, api = holiday_gateway(["Winter break", demo.DEMO_HOLIDAY])
    day = demo.set_demo_holiday(api, date(2026, 12, 1))
    assert day == date(2026, 12, 2)
    assert "DELETE /api/schedule/holidays/h-1" in calls  # the old demo holiday
    assert "DELETE /api/schedule/holidays/h-0" not in calls  # the admin's own holiday stays
    assert posted == [{"name": demo.DEMO_HOLIDAY, "start_date": "2026-12-02", "days": 1}]


def test_make_demo_off_removes_only_the_demo_holiday():
    calls, _, api = holiday_gateway(["Winter break", demo.DEMO_HOLIDAY])
    assert demo.remove_demo_holiday(api) == 1
    assert [c for c in calls if c.startswith("DELETE")] == ["DELETE /api/schedule/holidays/h-1"]


def test_the_traces_tab_opens_grafana_explore_on_tempo():
    url = demo.TABS["Traces"]
    assert url.startswith("http://grafana.localhost:8080/explore?")
    pane = json.loads(unquote(url.split("panes=", 1)[1]))["a"]
    assert pane["datasource"] == "tempo" and pane["queries"][0]["datasource"]["uid"] == "tempo"


def test_make_demo_off_gets_the_password_from_the_environment_too():
    off = MAKEFILE.read_text(encoding="utf-8").split("\ndemo-off:", 1)[1].split("\n\n", 1)[0]
    assert 'DEMO_PASSWORD="$$(kubectl' in off and "$(DEMO_PASSWORD)" not in off
