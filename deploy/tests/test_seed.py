"""`make seed` (decision 027): generated data, idempotent runs, error handling, the chart."""

import importlib.util
import re
import uuid
from collections import Counter
from datetime import date, datetime
from urllib.parse import urlsplit

import pytest

from helm import CHARTS_DIR, of_kind, pod_spec, render, secret_refs

SCRIPT = CHARTS_DIR / "seed" / "files" / "seed.py"
_spec = importlib.util.spec_from_file_location("seed_script", SCRIPT)
seed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed)

AUTH, PEOPLE, CLASS = "http://auth", "http://people", "http://class"
CURRICULUM = "http://curriculum"
ATTENDANCE = "http://attendance"
ADMIN = ("admin@example.com", "admin-password-1")
TODAY = date(2026, 11, 21)  # a Saturday: the 6 past weeks start on Monday 2026-10-05


def settings(password: str = "seed-password-1", **options) -> "seed.Settings":
    options = {"attendance_url": ATTENDANCE, "today": TODAY, **options}
    return seed.Settings(AUTH, PEOPLE, CLASS, *ADMIN, password, CURRICULUM, **options)


# What makes a row a duplicate (409) in each table; people, rooms and classes: e-mail or name.
KEYS = {
    "programmes": ("code",),
    "subjects": ("code",),
    "semesters": ("name",),
    "courses": ("subject_id", "semester_id"),
    "programme-enrolments": ("student_id",),
    "course-enrolments": ("student_id", "course_id"),
    "classes": ("course_id", "weekday", "start_time"),
}


class FakeServices:
    """auth-, people-, schedule- and curriculum-service in memory: the routes the seed uses, with
    their 201/409 answers, paging, the admin-only token check, the strict course enrolment rule
    (422) and an optional failing route."""

    def __init__(self, fail: str | None = None):
        self.tables: dict[str, list[dict]] = {
            "users": [],
            "students": [],
            "teachers": [],
            "rooms": [],
            "classes": [],
            "sessions": [],  # attendance-service: past sessions from POST /history
            **{table: [] for table in KEYS},
        }
        self.fail = fail
        self.history_import = True  # ALLOW_HISTORY_IMPORT of attendance-service
        self.admin_password = ADMIN[1]
        self.patched: list[str] = []  # e-mails, in the order their password was changed
        self.posts = Counter()
        self.logins = 0

    def __call__(self, method, url, body, token):
        parts = urlsplit(url)
        path = parts.path.strip("/")
        if parts.netloc == "auth" and path == "login":
            self.logins += 1
            if (body["email"], body["password"]) != (ADMIN[0], self.admin_password):
                return 401, {"title": "Unauthorized"}
            return 200, {"access_token": f"token-{self.logins}"}
        if token != f"token-{self.logins}":  # only the newest token is valid
            return 401, None
        if path == self.fail:
            return 500, None
        if method == "PATCH":  # PATCH /users/{id}
            self.posts["patch"] += 1
            table, user_id = path.split("/")
            row = next(r for r in self.tables[table] if r["id"] == user_id)
            row.update(body)
            self.patched.append(row["email"])
            if row["email"] == ADMIN[0]:
                self.admin_password = body["password"]
            return 200, row
        if path == "history":
            return self.import_history(body)
        rows = self.tables[path]
        if method == "GET":
            query = dict(p.split("=") for p in parts.query.split("&"))
            limit, offset = int(query["limit"]), int(query["offset"])
            return 200, {
                "items": rows[offset : offset + limit],
                "total": len(rows),
                "limit": limit,
                "offset": offset,
            }
        self.posts[path] += 1
        keys = KEYS.get(path, ("email",) if "email" in body else ("name",))
        if any(all(str(row[k]).lower() == str(body[k]).lower() for k in keys) for row in rows):
            return 409, {"title": "Conflict"}
        if path == "course-enrolments" and not self.rule_holds(body):
            return 422, {"type": "not_in_programme"}
        if path == "classes":
            body = self.as_class(body)
            if body is None:
                return 422, {"type": "unknown_course"}
            if any(self.clash(row, body) for row in rows):
                return 409, {"type": "room_busy"}
        row = {**body, "id": str(uuid.uuid4())}
        rows.append(row)
        return 201, row

    def import_history(self, body: dict) -> tuple[int, object]:
        """attendance-service POST /history: off by default, at most 50, skips known ones."""
        self.posts["history"] += 1
        if not self.history_import:
            return 403, {"type": "history_import_off"}
        assert 1 <= len(body["sessions"]) <= 50
        known = {(s["class_id"], s["opened_at"]) for s in self.tables["sessions"]}
        added = 0
        for past in body["sessions"]:
            roster = set(past["roster"])
            assert all(c["student_id"] in roster for c in past["check_ins"])
            if (past["class_id"], past["opened_at"]) not in known:
                self.tables["sessions"].append({**past, "id": str(uuid.uuid4())})
                added += 1
        return 201, {"added": added, "existing": len(body["sessions"]) - added}

    def as_class(self, body: dict) -> dict | None:
        """schedule-service copies teacher and semester from the course (decision 032)."""
        assert "teacher_id" not in body and "name" not in body
        course = next((c for c in self.tables["courses"] if c["id"] == body["course_id"]), None)
        if course is None:
            return None
        return {**body, "teacher_id": course["teacher_id"], "semester_id": course["semester_id"]}

    @staticmethod
    def clash(row: dict, new: dict) -> bool:
        same_time = (row["semester_id"], row["weekday"], row["start_time"]) == (
            new["semester_id"],
            new["weekday"],
            new["start_time"],
        )
        return same_time and (
            row["room_id"] == new["room_id"] or row["teacher_id"] == new["teacher_id"]
        )

    def rule_holds(self, body: dict) -> bool:
        """curriculum-service's strict rule: the course's subject is in the student's programme
        and semester number (decision 031)."""
        tables = self.tables
        course = next(c for c in tables["courses"] if c["id"] == body["course_id"])
        subject = next(s for s in tables["subjects"] if s["id"] == course["subject_id"])
        enrolment = next(
            (e for e in tables["programme-enrolments"] if e["student_id"] == body["student_id"]),
            None,
        )
        return enrolment is not None and (
            subject["programme_id"],
            subject["semester_number"],
        ) == (enrolment["programme_id"], enrolment["semester_number"])


# --- the generated data ---


def test_generated_data_is_the_same_on_every_run_and_has_no_duplicate_emails():
    assert seed.students(300) == seed.students(300)
    emails = [p.email for p in seed.students(300) + seed.teachers(30)] + seed.admin_emails(3)
    assert len(emails) == len(set(emails)) == 333
    assert all(email.endswith("@example.com") and email.isascii() for email in emails)


def test_sessions_never_clash_for_a_room_a_teacher_or_a_programme():
    """Decision 032: 2 sessions per course, 180 minutes, in the three daily slots."""
    sessions = seed.sessions(seed.rooms(20))
    assert len(sessions) == 120
    for who in ("room_name", "teacher", "programme"):
        slots = [(getattr(c, who), c.weekday, c.start_time) for c in sessions]
        assert len(slots) == len(set(slots)), who
    assert {(c.start_time, c.end_time) for c in sessions} <= set(seed.TIMES)
    per_course = Counter(c.subject_code for c in sessions)
    assert set(per_course.values()) == {2}
    days = {}
    for c in sessions:
        days.setdefault(c.subject_code, set()).add(c.weekday)
    assert all(len(d) == 2 for d in days.values())  # the two sessions are on different days


def test_a_student_has_one_to_three_sessions_a_day():
    per_day = Counter((c.programme, c.weekday) for c in seed.sessions(seed.rooms(20)))
    assert set(per_day.values()) <= {1, 2, 3}
    assert len(per_day) == 10 * 5  # every programme has sessions every weekday


def test_too_few_rooms_stop_with_a_message():
    with pytest.raises(seed.SeedError, match="not enough rooms"):
        seed.sessions(seed.rooms(1))


# --- creating ---


def test_409_counts_as_already_there_and_is_not_retried():
    calls = []

    def create(body):
        calls.append(body)
        return (409, None) if body["n"] == 2 else (201, body)

    counts = Counter()
    wanted = [("a", {"n": 1}), ("b", {"n": 2}), ("c", {"n": 3}), ("known", {"n": 4})]
    seed.ensure(wanted, {"known"}, create, counts)
    assert counts == {seed.Outcome.ADDED: 2, seed.Outcome.EXISTS: 2}
    assert [c["n"] for c in calls] == [1, 2, 3]  # "known" not sent, nothing sent twice


def test_a_full_run_creates_everything_and_a_second_run_adds_nothing():
    services = FakeServices()
    first = seed.run(settings(), services)
    assert first[seed.Kind.STUDENT][seed.Outcome.ADDED] == 300
    assert first[seed.Kind.TEACHER][seed.Outcome.ADDED] == 30
    assert first[seed.Kind.ROOM][seed.Outcome.ADDED] == 20
    assert first[seed.Kind.CLASS][seed.Outcome.ADDED] == 120  # none refused as a clash
    assert first[seed.Kind.LOGIN][seed.Outcome.ADDED] == 333
    curriculum = {
        seed.Kind.PROGRAMME: 10,
        seed.Kind.SUBJECT: 300,
        seed.Kind.SEMESTER: 1,
        seed.Kind.COURSE: 60,
        seed.Kind.PROGRAMME_ENROLMENT: 300,
        seed.Kind.COURSE_ENROLMENT: 1800,  # every one accepted by the strict rule
        seed.Kind.HISTORY: 720,  # 120 classes x 6 past weeks (decision 042)
    }
    assert {kind: first[kind][seed.Outcome.ADDED] for kind in curriculum} == curriculum
    assert not any(c[seed.Outcome.FAILED] for c in first.values())

    users = services.tables["users"]
    student_ids = {s["id"] for s in services.tables["students"]}
    assert all(u["person_id"] in student_ids for u in users if u["role"] == "student")
    assert sum(u["role"] == "admin" and u["person_id"] is None for u in users) == 3
    assert {u["password"] for u in users} == {"seed-password-1"}

    posts = sum(services.posts.values())
    second = seed.run(settings(), services)
    assert all(c[seed.Outcome.ADDED] == 0 for c in second.values())
    assert sum(services.posts.values()) == posts  # nothing was sent again


def test_a_failing_list_call_stops_with_a_message_and_keeps_what_was_added():
    services = FakeServices(fail="rooms")
    with pytest.raises(seed.SeedError, match="GET .*rooms"):
        seed.run(settings(), services)
    assert len(services.tables["students"]) == 300  # people were added before the failure


def test_wrong_admin_password_stops_before_any_write():
    services = FakeServices()
    bad = seed.Settings(AUTH, PEOPLE, CLASS, ADMIN[0], "wrong-password", "seed-password-1")
    with pytest.raises(seed.SeedError, match="admin login failed"):
        seed.run(bad, services)
    assert sum(services.posts.values()) == 0


def test_an_expired_token_logs_in_again_once():
    services = FakeServices()
    api = seed.Api(services, AUTH, ADMIN[0], [ADMIN[1]])
    services.logins += 1  # the current token is no longer valid
    status, _ = api.call("GET", f"{PEOPLE}/students?limit=1&offset=0")
    assert status == 200
    assert api.token == f"token-{services.logins}"


def test_missing_settings_and_a_short_password_are_refused():
    with pytest.raises(seed.SeedError, match="AUTH_SERVICE_URL"):
        seed.Settings.from_env({})
    with pytest.raises(seed.SeedError, match="10 characters"):
        seed.run(seed.Settings(AUTH, PEOPLE, CLASS, *ADMIN, "short"), FakeServices())


# --- the chart ---


@pytest.fixture(scope="module")
def objects() -> list[dict]:
    return render("seed")


def test_job_runs_the_script_from_the_configmap_as_non_root_on_the_platform_node(objects):
    (job,) = of_kind(objects, "Job")
    pod = pod_spec(job)
    assert pod["nodeSelector"] == {"role": "platform"}
    assert pod["securityContext"]["runAsNonRoot"] is True
    assert pod["automountServiceAccountToken"] is False
    assert job["spec"]["backoffLimit"] == 0  # a failed run is reported, not repeated
    (configmap,) = of_kind(objects, "ConfigMap")
    assert configmap["data"]["seed.py"].strip() == SCRIPT.read_text(encoding="utf-8").strip()


def test_job_reads_the_admin_login_and_the_seed_password_from_secrets(objects):
    (job,) = of_kind(objects, "Job")
    assert secret_refs(job) == {"auth-admin", "seed-users"}


# --- decision 028: SEED_PASSWORD resets the existing seed logins ---


def test_a_new_seed_password_reaches_existing_seed_logins_only():
    services = FakeServices()
    seed.run(settings(), services)
    services.tables["users"].append(
        {"id": "real", "email": "irina@uni.example", "password": "her-own-pass", "role": "teacher"}
    )
    report = seed.run(settings("adminadmin", reset_passwords=True), services)
    assert report[seed.Kind.LOGIN][seed.Outcome.UPDATED] == 333
    assert report[seed.Kind.LOGIN][seed.Outcome.ADDED] == 0
    passwords = {u["email"]: u["password"] for u in services.tables["users"]}
    assert passwords.pop("irina@uni.example") == "her-own-pass"  # not a seed login: untouched
    assert set(passwords.values()) == {"adminadmin"}


def test_without_a_new_password_no_login_is_changed():
    services = FakeServices()
    seed.run(settings(), services)
    seed.run(settings(), services)
    assert services.posts["patch"] == 0


def test_reset_flag_comes_from_the_environment():
    env = {
        "AUTH_SERVICE_URL": AUTH,
        "PEOPLE_SERVICE_URL": PEOPLE,
        "SCHEDULE_SERVICE_URL": CLASS,
        "CURRICULUM_SERVICE_URL": CURRICULUM,
        "AUTH_ADMIN_EMAIL": ADMIN[0],
        "AUTH_ADMIN_PASSWORD": ADMIN[1],
        "SEED_PASSWORD": "adminadmin",
    }
    assert seed.Settings.from_env(env).reset_passwords is False
    assert seed.Settings.from_env({**env, "SEED_RESET_PASSWORDS": "1"}).reset_passwords is True


def test_chart_passes_the_reset_flag_only_when_asked():
    def flag(*args) -> str:
        (job,) = of_kind(render("seed", *args), "Job")
        env = pod_spec(job)["containers"][0]["env"]
        return next(e["value"] for e in env if e["name"] == "SEED_RESET_PASSWORDS")

    assert flag() == "0"
    assert flag("--set", "resetPasswords=true") == "1"


# --- decision 030: unique names, example.com, the first admin ---


def test_every_student_and_teacher_has_a_different_full_name():
    people = seed.students(300) + seed.teachers(30, after_students=300)
    assert len({p.name.removeprefix("Dr. ") for p in people}) == 330
    assert all(p.email.count(".") == 2 for p in people)  # firstname.lastname@example.com
    with pytest.raises(seed.SeedError, match="unique names"):
        seed.students(501)


def test_the_first_admin_gets_the_seed_password_last():
    services = FakeServices()
    services.tables["users"].append(
        {"id": "first", "email": ADMIN[0], "password": ADMIN[1], "role": "admin"}
    )
    seed.run(settings("adminadmin"), services)
    assert services.patched == []  # without the flag nobody's password changes
    report = seed.run(settings("adminadmin", reset_passwords=True), services)
    assert services.patched[-1] == ADMIN[0]
    assert services.admin_password == "adminadmin"
    assert report[seed.Kind.LOGIN][seed.Outcome.UPDATED] == 334  # 333 seed logins + first admin


def test_admin_login_falls_back_to_the_seed_password():
    """A run that changed the first admin's password but ended before the Secret was updated."""
    services = FakeServices()
    services.admin_password = "adminadmin"
    api = seed.Api(services, AUTH, ADMIN[0], ["old-secret-pass", "adminadmin"])
    assert api.token == f"token-{services.logins}"


# --- decision 031: the curriculum ---


def test_curricula_are_complete_with_unique_codes():
    plans = seed.subjects()
    assert len(plans) == 300 == len({p.code.lower() for p in plans})
    for programme in seed.PROGRAMMES:
        own = [p for p in plans if p.programme == programme.code]
        assert len(own) * seed.ECTS == programme.ects_total  # 180 for a bachelor, 120 for a master
        for number in range(1, programme.semesters + 1):
            assert sum(p.semester_number == number for p in own) == 6
    assert all(len(p.code) <= 20 and len(p.name) <= 200 for p in plans)  # curriculum-service limits


def test_ten_teachers_teach_three_courses_ten_two_and_ten_one():
    courses_per_teacher = Counter(p.teacher for p in seed.subjects() if p.semester_number == 1)
    assert sorted(Counter(courses_per_teacher.values()).items()) == [(1, 10), (2, 10), (3, 10)]
    teachers = seed.teachers(30)
    assert teachers[0].extra == "Computer Science"  # teacher 0 teaches Programming 1


def test_a_bachelor_gets_40_students_and_a_master_20():
    per_programme = Counter(seed.programme_of(i, 300) for i in range(300))
    for programme in seed.PROGRAMMES:
        assert per_programme[programme.code] == (40 if programme.degree == "bachelor" else 20)


def test_same_subject_name_in_several_programmes_has_one_teacher():
    teacher_of: dict[str, set] = {}
    for plan in seed.subjects():
        if plan.semester_number == 1:
            teacher_of.setdefault(plan.name, set()).add(plan.teacher)
    assert all(len(teachers) == 1 for teachers in teacher_of.values())


# --- decision 042: past attendance for the AI scan ---


def attendance(services: FakeServices) -> dict[str, list[tuple[datetime, str, str, int | None]]]:
    """Per student e-mail: (opened_at, course_id, weekday, seconds late or None) per session."""
    email_of = {s["id"]: s["email"] for s in services.tables["students"]}
    result: dict[str, list] = {}
    for past in services.tables["sessions"]:
        opened = datetime.fromisoformat(past["opened_at"])
        present = {
            c["student_id"]: (datetime.fromisoformat(c["checked_at"]) - opened).seconds
            for c in past["check_ins"]
        }
        for student in past["roster"]:
            row = (opened, past["course_id"], opened.strftime("%A").lower(), present.get(student))
            result.setdefault(email_of[student], []).append(row)
    return result


def rate(rows: list) -> float:
    return sum(r[3] is not None for r in rows) / len(rows)


def test_history_has_six_past_weeks_inside_the_session_time():
    services = FakeServices()
    seed.run(settings(), services)
    opened = sorted({datetime.fromisoformat(s["opened_at"]) for s in services.tables["sessions"]})
    assert opened[0].date() == date(2026, 10, 5) and opened[-1].date() < date(2026, 11, 16)
    assert all(t.tzinfo is not None for t in opened)
    lateness = [r[3] for rows in attendance(services).values() for r in rows if r[3] is not None]
    assert 0 <= min(lateness) and max(lateness) < seed.SESSION_MINUTES * 60


def test_planted_patterns_stand_out_and_the_rest_attend_well():
    services = FakeServices()
    seed.run(settings(), services)
    rows = attendance(services)
    students = seed.students(300)
    recent = datetime(2026, 11, 2, tzinfo=opened_zone(services))  # the last 2 weeks start here
    seen = Counter()
    for index, person in enumerate(students):
        mine = rows[person.email]
        pattern = seed.pattern_of(index)
        seen[pattern] += 1
        if pattern == seed.Pattern.NORMAL:
            assert 0.6 <= rate(mine) <= 1.0, person.email
        elif pattern == seed.Pattern.FADE_OUT:
            assert rate([r for r in mine if r[0] >= recent]) < 0.35
            assert rate([r for r in mine if r[0] < recent]) > 0.8
        elif pattern == seed.Pattern.WEEKDAY:
            first = min(mine, key=lambda r: (seed.WEEKDAYS.index(r[2]), r[0].time()))[2]
            assert rate([r for r in mine if r[2] == first]) == 0
        elif pattern == seed.Pattern.STREAK:
            # The course of the student's first class in the week: all recent sessions missed;
            # the other courses go on as usual.
            first = min(mine, key=lambda r: (seed.WEEKDAYS.index(r[2]), r[0].time()))[1]
            assert rate([r for r in mine if r[1] == first and r[0] >= recent]) == 0
            others = {r[1] for r in mine} - {first}
            assert all(rate([r for r in mine if r[1] == c and r[0] >= recent]) > 0 for c in others)
        else:
            late = [r[3] for r in mine if r[3] is not None]
            assert sum(late) / len(late) >= 9 * 60
    assert {p: seen[p] for p in seed.PLANTED} == {p: 3 for p in seed.PLANTED}  # 12 of 300


def opened_zone(services: FakeServices):
    return datetime.fromisoformat(services.tables["sessions"][0]["opened_at"]).tzinfo


def test_history_plan_is_the_same_on_every_run():
    first, second = FakeServices(), FakeServices()
    seed.run(settings(), first)
    seed.run(settings(), second)

    def shape(services: FakeServices) -> list:
        email_of = {s["id"]: s["email"] for s in services.tables["students"]}
        return sorted(
            (s["opened_at"], sorted(email_of[c["student_id"]] for c in s["check_ins"]))
            for s in services.tables["sessions"]
        )

    assert shape(first) == shape(second)


def test_import_off_is_reported_and_the_rest_of_the_seed_stands():
    services = FakeServices()
    services.history_import = False
    report = seed.run(settings(), services)
    assert report[seed.Kind.HISTORY][seed.Outcome.FAILED] == 720
    assert services.posts["history"] == 1  # stops after the first refusal
    assert report[seed.Kind.LOGIN][seed.Outcome.ADDED] == 333


def test_no_history_when_weeks_is_zero():
    services = FakeServices()
    seed.run(settings(history_weeks=0), services)
    assert services.posts["history"] == 0


def test_chart_passes_the_attendance_settings():
    (job,) = of_kind(render("seed"), "Job")
    env = {e["name"]: e.get("value") for e in pod_spec(job)["containers"][0]["env"]}
    assert env["ATTENDANCE_SERVICE_URL"] == "http://attendance-service:8000"
    assert env["SEED_HISTORY_WEEKS"] == "6"
    # The seed's session length is attendance-service's, or POST /history refuses late check-ins.
    attendance = (CHARTS_DIR / "attendance-service" / "values.yaml").read_text(encoding="utf-8")
    minutes = re.search(r"^sessionMinutes:\s*(\d+)", attendance, re.M).group(1)
    assert env["SEED_SESSION_MINUTES"] == minutes


def test_check_ins_stay_inside_a_shorter_session():
    services = FakeServices()
    seed.run(settings(session_minutes=10), services)
    for past in services.tables["sessions"]:
        opened = datetime.fromisoformat(past["opened_at"])
        assert all(
            (datetime.fromisoformat(c["checked_at"]) - opened).total_seconds() < 600
            for c in past["check_ins"]
        )
