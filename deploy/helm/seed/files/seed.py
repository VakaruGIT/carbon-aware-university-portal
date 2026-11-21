"""Many test users through the service APIs (decision 027). Standard library only: it runs from a
ConfigMap on the plain python image.

Creates students and teachers (people-service), rooms and classes (schedule-service), programmes,
subjects, a semester, courses and enrolments (curriculum-service, decision 031) and one login per
person plus a few admins (auth-service), as the first admin. Last, past weeks of attendance with
a few planted patterns (attendance-service, decision 042). Only what is missing is added, so it
can run again. Settings come from the environment (see deploy/helm/seed/values.yaml).
"""

import json
import os
import random
import sys
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum


class SeedError(Exception):
    """The seed cannot go on (e.g. the admin login fails)."""


DOMAIN = "example.com"  # reserved for examples (RFC 2606): never a real mailbox
PAGE = 200  # the largest page every service accepts
SESSION_MINUTES = 15  # default; the chart passes attendance-service's sessionMinutes

# ASCII only, so e-mail addresses need no transliteration.
FIRST_NAMES = [
    "Ana", "Mihai", "Elena", "Andrei", "Maria", "Luca", "Ioana", "Radu", "Sofia", "Victor",
    "Irina", "Paul", "Diana", "Stefan", "Carmen", "Bogdan", "Alina", "Tudor", "Raluca", "Dan",
    "Bianca", "Cristian", "Oana", "Matei", "Laura",
]  # fmt: skip
LAST_NAMES = [
    "Popescu", "Ionescu", "Dumitru", "Stan", "Radu", "Marin", "Vasile", "Matei", "Neagu", "Dinu",
    "Florea", "Lungu", "Moldovan", "Barbu", "Toma", "Rusu", "Ilie", "Pavel", "Sandu", "Munteanu",
]  # fmt: skip
GROUPS = ["A1", "A2", "B1", "B2", "C1", "C2", "D1", "D2", "E1", "E2"]
BUILDINGS = ["Main building", "Science building", "North wing"]
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday"]
# 180-minute sessions in three daily slots (decision 032): 15 a week.
TIMES = [("08:00", "11:00"), ("11:30", "14:30"), ("15:00", "18:00")]
SLOTS = [(day, start, end) for day in WEEKDAYS for start, end in TIMES]
SESSIONS_PER_COURSE = 2


# --- curriculum (decision 031) -----------------------------------------------------------------

SUBJECTS_PER_SEMESTER = 6
ECTS = 5
SEMESTER = {"name": "Winter 2026/27", "start_date": "2026-10-01", "end_date": "2027-01-31"}


@dataclass(frozen=True)
class Programme:
    code: str
    name: str
    degree: str  # bachelor | master
    semesters: int

    @property
    def ects_total(self) -> int:
        return self.semesters * SUBJECTS_PER_SEMESTER * ECTS


PROGRAMMES = [
    Programme("BCS", "Computer Science", "bachelor", 6),
    Programme("BDS", "Data Science & AI", "bachelor", 6),
    Programme("BBI", "Business Informatics", "bachelor", 6),
    Programme("BEE", "Electrical Engineering", "bachelor", 6),
    Programme("BPH", "Physics", "bachelor", 6),
    Programme("MCC", "Cloud Computing", "master", 4),
    Programme("MAI", "Artificial Intelligence", "master", 4),
    Programme("MCS", "Cyber Security", "master", 4),
    Programme("MSE", "Sustainable Energy Systems", "master", 4),
    Programme("MDE", "Data Engineering", "master", 4),
]


@dataclass(frozen=True)
class FirstSemesterSubject:
    """A semester-1 subject name with the programmes that teach it. One teacher teaches it in
    all of them (decision 031): 10 names are in 3 programmes, 10 in 2 and 10 in 1, so 10 teachers
    have 3 courses, 10 have 2 and 10 have 1."""

    name: str
    department: str
    programmes: tuple[str, ...]


CS, MATH, PHYS, EE = "Computer Science", "Mathematics", "Physics", "Electrical Engineering"
BUS, DATA, SEC, ENERGY = "Business", "Data Science", "Security", "Energy"
FIRST_SEMESTER = [
    FirstSemesterSubject("Programming 1", CS, ("BCS", "BDS", "BBI")),
    FirstSemesterSubject("Calculus 1", MATH, ("BCS", "BEE", "BPH")),
    FirstSemesterSubject("Linear Algebra", MATH, ("BDS", "BEE", "BPH")),
    FirstSemesterSubject("Academic Writing", BUS, ("BCS", "BDS", "BBI")),
    FirstSemesterSubject("Statistics 1", MATH, ("BDS", "BBI", "BPH")),
    FirstSemesterSubject("Research Methods", DATA, ("MCC", "MAI", "MSE")),
    FirstSemesterSubject("Advanced Machine Learning", DATA, ("MAI", "MDE", "MCS")),
    FirstSemesterSubject("Distributed Systems", CS, ("MCC", "MDE", "MCS")),
    FirstSemesterSubject("Scientific Computing", CS, ("MSE", "MAI", "MDE")),
    FirstSemesterSubject("Cloud Security", SEC, ("MCC", "MCS", "MSE")),
    FirstSemesterSubject("Physics 1", PHYS, ("BEE", "BPH")),
    FirstSemesterSubject("Discrete Mathematics", MATH, ("BCS", "BBI")),
    FirstSemesterSubject("Databases", CS, ("BCS", "BBI")),
    FirstSemesterSubject("Computer Architecture", EE, ("BCS", "BEE")),
    FirstSemesterSubject("Introduction to Data Science", DATA, ("BDS", "BBI")),
    FirstSemesterSubject("Electronics", EE, ("BEE", "BPH")),
    FirstSemesterSubject("Big Data Platforms", DATA, ("MCC", "MDE")),
    FirstSemesterSubject("Deep Learning", DATA, ("MAI", "MDE")),
    FirstSemesterSubject("Optimisation", MATH, ("MAI", "MSE")),
    FirstSemesterSubject("Network Security", SEC, ("MCS", "MCC")),
    FirstSemesterSubject("Data Visualisation", DATA, ("BDS",)),
    FirstSemesterSubject("Circuit Theory", EE, ("BEE",)),
    FirstSemesterSubject("Mechanics", PHYS, ("BPH",)),
    FirstSemesterSubject("Container Orchestration", CS, ("MCC",)),
    FirstSemesterSubject("Knowledge Representation", CS, ("MAI",)),
    FirstSemesterSubject("Data Pipelines", DATA, ("MDE",)),
    FirstSemesterSubject("Cryptography", SEC, ("MCS",)),
    FirstSemesterSubject("Penetration Testing", SEC, ("MCS",)),
    FirstSemesterSubject("Renewable Energy Systems", ENERGY, ("MSE",)),
    FirstSemesterSubject("Power Grids", ENERGY, ("MSE",)),
]
DEPARTMENTS = list(dict.fromkeys(subject.department for subject in FIRST_SEMESTER))

# Later semester numbers take names from a pool per programme ("Algorithms 2" ...).
LATER_TOPICS = {
    "BCS": ["Algorithms", "Operating Systems", "Networks", "Software Engineering", "Compilers",
            "Web Development", "Computer Graphics", "Security", "Theory of Computation",
            "Project"],
    "BDS": ["Machine Learning", "Data Mining", "Probability", "Optimisation", "Data Ethics",
            "Big Data", "Natural Language Processing", "Computer Vision", "Time Series",
            "Project"],
    "BBI": ["Business Processes", "ERP Systems", "Marketing", "Finance", "IT Management",
            "E-Business", "Operations Research", "Law", "Project Management", "Project"],
    "BEE": ["Signals and Systems", "Control Engineering", "Power Electronics", "Machines",
            "Measurement", "Embedded Systems", "Communications", "Electromagnetics",
            "Power Systems", "Project"],
    "BPH": ["Electrodynamics", "Quantum Mechanics", "Thermodynamics", "Optics",
            "Solid State Physics", "Nuclear Physics", "Astrophysics", "Mathematical Physics",
            "Computational Physics", "Project"],
    "MCC": ["Serverless Computing", "Edge Computing", "Cloud Economics", "Site Reliability",
            "Green Computing", "Virtualisation", "Cloud Storage", "Seminar", "Lab", "Thesis"],
    "MAI": ["Reinforcement Learning", "Probabilistic Models", "Robotics", "Explainable AI",
            "Generative Models", "Planning", "AI Ethics", "Seminar", "Lab", "Thesis"],
    "MCS": ["Malware Analysis", "Digital Forensics", "Secure Software", "Security Management",
            "Privacy", "Intrusion Detection", "Applied Cryptography", "Seminar", "Lab", "Thesis"],
    "MSE": ["Energy Storage", "Smart Grids", "Energy Markets", "Wind Energy", "Solar Energy",
            "Energy Policy", "Grid Integration", "Seminar", "Lab", "Thesis"],
    "MDE": ["Data Warehousing", "Stream Processing", "Data Governance", "Data Lakes",
            "Query Processing", "Data Quality", "MLOps", "Seminar", "Lab", "Thesis"],
}  # fmt: skip


@dataclass(frozen=True)
class SubjectPlan:
    code: str  # BCS-1-03
    name: str
    programme: str
    semester_number: int
    teacher: int | None  # index into the teacher list; semester-1 subjects only


def subjects() -> list[SubjectPlan]:
    """Every subject of every programme: 6 per semester number, 5 ECTS each."""
    result = []
    for programme in PROGRAMMES:
        first = [(i, s) for i, s in enumerate(FIRST_SEMESTER) if programme.code in s.programmes]
        if len(first) != SUBJECTS_PER_SEMESTER:
            raise SeedError(f"{programme.code} has {len(first)} semester-1 subjects, not 6")
        for slot, (teacher, subject) in enumerate(first):
            code = f"{programme.code}-1-{slot + 1:02d}"
            result.append(SubjectPlan(code, subject.name, programme.code, 1, teacher))
        pool = LATER_TOPICS[programme.code]
        for n in range(SUBJECTS_PER_SEMESTER * (programme.semesters - 1)):
            number, slot = 2 + n // SUBJECTS_PER_SEMESTER, n % SUBJECTS_PER_SEMESTER
            name = f"{pool[n % len(pool)]} {n // len(pool) + 1}"
            code = f"{programme.code}-{number}-{slot + 1:02d}"
            result.append(SubjectPlan(code, name, programme.code, number, None))
    return result


def programme_of(index: int, count: int) -> str:
    """Programme of student `index` of `count`: a bachelor gets twice the students of a master
    (300 students: 40 per bachelor, 20 per master)."""
    buckets = [p.code for p in PROGRAMMES for _ in range(2 if p.degree == "bachelor" else 1)]
    return buckets[index * len(buckets) // count]


class Kind(StrEnum):
    STUDENT = "students"
    TEACHER = "teachers"
    ROOM = "rooms"
    CLASS = "classes"
    PROGRAMME = "programmes"
    SUBJECT = "subjects"
    SEMESTER = "semesters"
    COURSE = "courses"
    PROGRAMME_ENROLMENT = "programme enrolments"
    COURSE_ENROLMENT = "course enrolments"
    LOGIN = "logins"
    HISTORY = "past sessions"


class Outcome(StrEnum):
    ADDED = "added"
    UPDATED = "updated"  # an existing seed login got the new password (decision 028)
    EXISTS = "already there"
    FAILED = "failed"


class Role(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"


# --- the data: the same on every run --------------------------------------------------------


@dataclass(frozen=True)
class Person:
    name: str
    email: str
    extra: str  # group of a student, department of a teacher


@dataclass(frozen=True)
class Room:
    name: str
    building: str
    capacity: int


@dataclass(frozen=True)
class Session:
    """One weekly class of the course of a semester-1 subject (decision 032)."""

    subject_code: str  # the course is found by its subject
    programme: str
    teacher: int  # index into the teacher list
    room_name: str
    weekday: str
    start_time: str
    end_time: str


def name_pairs() -> list[tuple[str, str]]:
    """Every (first, last) combination once, in a fixed shuffled order: the same on every run
    and in every Python version (seeded `random.Random`). Students take the first ones,
    teachers the next, so no two people share a full name (decision 030)."""
    pairs = [(first, last) for last in LAST_NAMES for first in FIRST_NAMES]
    random.Random(2026).shuffle(pairs)
    return pairs


def _email(first: str, last: str) -> str:
    return f"{first}.{last}@{DOMAIN}".lower()


def _people(count: int, skip: int) -> list[tuple[str, str]]:
    pairs = name_pairs()
    if skip + count > len(pairs):
        raise SeedError(f"only {len(pairs)} unique names: add first or last names for more people")
    return pairs[skip : skip + count]


def students(count: int) -> list[Person]:
    return [
        Person(f"{first} {last}", _email(first, last), GROUPS[i % len(GROUPS)])
        for i, (first, last) in enumerate(_people(count, 0))
    ]


def teachers(count: int, after_students: int = 300) -> list[Person]:
    """Names after the first `after_students` pairs, so teachers never share a student's name.
    Teacher i teaches semester-1 subject i (FIRST_SEMESTER) and is in its department."""

    def department(i: int) -> str:
        if i < len(FIRST_SEMESTER):
            return FIRST_SEMESTER[i].department
        return DEPARTMENTS[i % len(DEPARTMENTS)]

    return [
        Person(f"Dr. {first} {last}", _email(first, last), department(i))
        for i, (first, last) in enumerate(_people(count, after_students))
    ]


def admin_emails(count: int) -> list[str]:
    return [f"admin.{i + 1}@{DOMAIN}" for i in range(count)]


def rooms(count: int) -> list[Room]:
    return [
        Room(f"S{101 + i}", BUILDINGS[i % len(BUILDINGS)], 24 + (i % 5) * 24) for i in range(count)
    ]


def sessions(room_list: list[Room]) -> list[Session]:
    """Two sessions for every semester-1 course, with no clash for a room, a teacher or a
    programme (its students attend all its semester-1 courses), the two on different days.

    Greedy, busiest teachers first: each session takes the slot on the day where its programme
    has the fewest sessions so far, then the first free room. A programme has at most one session
    per slot, so 10 programmes need at most 10 rooms at once."""
    plans = [p for p in subjects() if p.semester_number == 1]
    load = Counter(p.teacher for p in plans)
    busy: set[tuple[str, object, int]] = set()  # ("programme" | "teacher" | "room", who, slot)
    per_day: Counter = Counter()  # (programme, weekday) -> sessions
    result = []
    for plan in sorted(plans, key=lambda p: (-load[p.teacher], p.code)):
        days: set[str] = set()
        for _ in range(SESSIONS_PER_COURSE):
            free = [
                slot
                for slot, (day, _, _) in enumerate(SLOTS)
                if day not in days
                and ("programme", plan.programme, slot) not in busy
                and ("teacher", plan.teacher, slot) not in busy
            ]
            if not free:
                raise SeedError(f"no free slot for {plan.code}: too many sessions in one week")
            slot = min(free, key=lambda i: (per_day[(plan.programme, SLOTS[i][0])], i))
            room = next((r for r in room_list if ("room", r.name, slot) not in busy), None)
            if room is None:
                raise SeedError(f"not enough rooms for {plan.code}")
            day, start_time, end_time = SLOTS[slot]
            busy |= {("programme", plan.programme, slot), ("teacher", plan.teacher, slot),
                     ("room", room.name, slot)}  # fmt: skip
            days.add(day)
            per_day[(plan.programme, day)] += 1
            result.append(
                Session(plan.code, plan.programme, plan.teacher, room.name, day, start_time,
                        end_time)
            )  # fmt: skip
    return result


# --- talking to the services ----------------------------------------------------------------

Send = Callable[[str, str, dict | None, str | None], tuple[int, object]]


def urllib_send(method: str, url: str, body: dict | None, token: str | None) -> tuple[int, object]:
    """One HTTP call; returns (status, parsed JSON or None). Network errors are status 0."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Accept", "application/json")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    except (urllib.error.URLError, TimeoutError) as error:
        return 0, str(error)
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, None


class Api:
    """Calls as the first admin. A 401 (the 15 min token expired) logs in again once.

    `passwords` are tried in order: the one from the Secret `auth-admin`, then the seed
    password, which a previous `make seed SEED_PASSWORD=...` may have given the first admin
    before the Secret was updated (decision 030)."""

    def __init__(self, send: Send, auth_url: str, email: str, passwords: list[str]):
        self.send, self.auth_url, self.email = send, auth_url, email
        self.passwords = [p for p in dict.fromkeys(passwords) if p]
        self.token = self.login()

    def login(self) -> str:
        status = 0
        for password in self.passwords:
            credentials = {"email": self.email, "password": password}
            status, body = self.send("POST", f"{self.auth_url}/login", credentials, None)
            if status == 200 and isinstance(body, dict) and "access_token" in body:
                self.passwords.remove(password)
                self.passwords.insert(0, password)  # the next login tries the working one first
                return body["access_token"]
        raise SeedError(f"admin login failed (status {status}): check the Secret auth-admin")

    def call(self, method: str, url: str, body: dict | None = None) -> tuple[int, object]:
        status, data = self.send(method, url, body, self.token)
        if status == 401:
            self.token = self.login()
            status, data = self.send(method, url, body, self.token)
        return status, data

    def all_items(self, url: str) -> list[dict]:
        """Every item of a paged list (`items`, `total`, `limit`, `offset`)."""
        items: list[dict] = []
        while True:
            status, page = self.call("GET", f"{url}?limit={PAGE}&offset={len(items)}")
            if status != 200 or not isinstance(page, dict):
                raise SeedError(f"GET {url} answered {status}")
            items.extend(page["items"])
            if not page["items"] or len(items) >= page["total"]:
                return items


def ensure(
    wanted: Iterable[tuple[str, dict]],
    existing: set[str],
    create: Callable[[dict], tuple[int, object]],
    counts: Counter,
) -> list[object]:
    """Create every (key, body) whose key is not in `existing`. 201 = added, 409 = already there
    (never retried), anything else = failed. Returns the bodies of the created items."""
    created = []
    for key, body in wanted:
        if key in existing:
            counts[Outcome.EXISTS] += 1
            continue
        status, answer = create(body)
        if status == 201:
            counts[Outcome.ADDED] += 1
            created.append(answer)
        elif status == 409:
            counts[Outcome.EXISTS] += 1
        else:
            counts[Outcome.FAILED] += 1
            print(f"  failed ({status}): {key}", flush=True)
        existing.add(key)
    return created


# --- the run --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Settings:
    auth_url: str
    people_url: str
    schedule_url: str
    admin_email: str
    admin_password: str
    seed_password: str
    curriculum_url: str = "http://curriculum-service:8000"
    attendance_url: str = "http://attendance-service:8000"
    history_weeks: int = 6  # decision 042; 0 = no attendance history
    session_minutes: int = SESSION_MINUTES  # check-ins must fall inside the open time
    today: date | None = None  # tests fix it; else the current UTC date
    students: int = 300
    teachers: int = 30
    admins: int = 3
    rooms: int = 20
    reset_passwords: bool = False  # decision 028: set by make seed SEED_PASSWORD=...

    @classmethod
    def from_env(cls, env: dict[str, str]) -> "Settings":
        def number(name: str, default: int) -> int:
            return int(env.get(name, default))

        try:
            return cls(
                auth_url=env["AUTH_SERVICE_URL"].rstrip("/"),
                people_url=env["PEOPLE_SERVICE_URL"].rstrip("/"),
                schedule_url=env["SCHEDULE_SERVICE_URL"].rstrip("/"),
                admin_email=env["AUTH_ADMIN_EMAIL"],
                admin_password=env["AUTH_ADMIN_PASSWORD"],
                seed_password=env["SEED_PASSWORD"],
                curriculum_url=env["CURRICULUM_SERVICE_URL"].rstrip("/"),
                attendance_url=env.get(
                    "ATTENDANCE_SERVICE_URL", "http://attendance-service:8000"
                ).rstrip("/"),
                history_weeks=number("SEED_HISTORY_WEEKS", 6),
                session_minutes=number("SEED_SESSION_MINUTES", SESSION_MINUTES),
                students=number("SEED_STUDENTS", 300),
                teachers=number("SEED_TEACHERS", 30),
                admins=number("SEED_ADMINS", 3),
                rooms=number("SEED_ROOMS", 20),
                reset_passwords=env.get("SEED_RESET_PASSWORDS", "") == "1",
            )
        except KeyError as missing:
            raise SeedError(f"setting {missing} is missing") from None


def by_email(items: list[dict]) -> dict[str, str]:
    return {item["email"].lower(): item["id"] for item in items}


def run(settings: Settings, send: Send = urllib_send) -> dict[Kind, Counter]:
    """Seed everything; returns the outcome counts per kind."""
    if len(settings.seed_password) < 10:
        raise SeedError("SEED_PASSWORD must have at least 10 characters (auth-service rule)")
    api = Api(
        send,
        settings.auth_url,
        settings.admin_email,
        [settings.admin_password, settings.seed_password],
    )
    report = {kind: Counter() for kind in Kind}
    people, klass = settings.people_url, settings.schedule_url
    student_list = students(settings.students)
    teacher_list = teachers(settings.teachers, after_students=settings.students)
    room_list = rooms(settings.rooms)
    session_list = sessions(room_list)  # before any write: a plan that does not fit stops here

    for kind, path, people_list, field in (
        (Kind.STUDENT, "students", student_list, "group"),
        (Kind.TEACHER, "teachers", teacher_list, "department"),
    ):
        print(f"{kind} ...", flush=True)
        existing = set(by_email(api.all_items(f"{people}/{path}")))
        wanted = [
            (p.email, {"name": p.name, "email": p.email, field: p.extra}) for p in people_list
        ]
        ensure(
            wanted, existing, lambda b, p=path: api.call("POST", f"{people}/{p}", b), report[kind]
        )
    student_ids = by_email(api.all_items(f"{people}/students"))
    teacher_ids = by_email(api.all_items(f"{people}/teachers"))

    print("rooms ...", flush=True)
    existing = {r["name"].lower() for r in api.all_items(f"{klass}/rooms")}
    wanted = [(r.name.lower(), vars(r)) for r in room_list]
    ensure(wanted, existing, lambda b: api.call("POST", f"{klass}/rooms", b), report[Kind.ROOM])
    room_ids = {r["name"].lower(): r["id"] for r in api.all_items(f"{klass}/rooms")}

    course_ids = seed_curriculum(
        api, settings, student_list, teacher_list, student_ids, teacher_ids, report
    )
    seed_classes(api, klass, session_list, course_ids, room_ids, report[Kind.CLASS])

    # One login per person, one after the other: each costs auth-service an argon2 hash.
    print("logins (slow: one password hash each) ...", flush=True)
    known_users = by_email(api.all_items(f"{settings.auth_url}/users"))
    existing = set(known_users)
    wanted = []
    for role, people_list, ids in (
        (Role.STUDENT, student_list, student_ids),
        (Role.TEACHER, teacher_list, teacher_ids),
    ):
        for p in people_list:
            if p.email not in ids:
                report[Kind.LOGIN][Outcome.FAILED] += 1  # no person to link the login to
                continue
            wanted.append(
                (p.email, login_body(p.email, settings.seed_password, role, ids[p.email]))
            )
    for email in admin_emails(settings.admins):
        wanted.append((email, login_body(email, settings.seed_password, Role.ADMIN, None)))
    users = f"{settings.auth_url}/users"
    ensure(wanted, existing, lambda b: api.call("POST", users, b), report[Kind.LOGIN])
    if settings.reset_passwords:
        print("resetting the password of existing seed logins ...", flush=True)
        reset_passwords(
            api,
            users,
            known_users,
            settings.seed_password,
            settings.admin_email,
            report[Kind.LOGIN],
        )
    if settings.history_weeks > 0:
        seed_history(api, settings, student_list, student_ids, report[Kind.HISTORY])
    return report


def seed_curriculum(
    api: Api,
    settings: Settings,
    student_list: list[Person],
    teacher_list: list[Person],
    student_ids: dict[str, str],
    teacher_ids: dict[str, str],
    report: dict[Kind, Counter],
) -> dict[str, str]:
    """Programmes to course enrolments (decision 031); returns the course id per subject code.
    Every course enrolment follows the strict rule: a course of the student's programme in
    semester number 1."""
    url = settings.curriculum_url

    def poster(path: str) -> Callable[[dict], tuple[int, object]]:
        return lambda body: api.call("POST", f"{url}/{path}", body)

    def failed(kind: Kind) -> None:
        report[kind][Outcome.FAILED] += 1  # something it points to could not be created

    print("programmes, subjects, semester ...", flush=True)
    existing = {p["code"].lower() for p in api.all_items(f"{url}/programmes")}
    wanted = [
        (p.code.lower(), {"code": p.code, "name": p.name, "degree": p.degree,
                          "semesters": p.semesters, "ects_total": p.ects_total})
        for p in PROGRAMMES
    ]  # fmt: skip
    ensure(wanted, existing, poster("programmes"), report[Kind.PROGRAMME])
    programme_ids = {p["code"].lower(): p["id"] for p in api.all_items(f"{url}/programmes")}

    plans = subjects()
    existing = {s["code"].lower() for s in api.all_items(f"{url}/subjects")}
    wanted = []
    for plan in plans:
        programme_id = programme_ids.get(plan.programme.lower())
        if programme_id is None:
            failed(Kind.SUBJECT)
            continue
        body = {"code": plan.code, "name": plan.name, "ects": ECTS,
                "programme_id": programme_id, "semester_number": plan.semester_number}  # fmt: skip
        wanted.append((plan.code.lower(), body))
    ensure(wanted, existing, poster("subjects"), report[Kind.SUBJECT])
    subject_ids = {s["code"].lower(): s["id"] for s in api.all_items(f"{url}/subjects")}

    semester_key = SEMESTER["name"].lower()
    existing = {s["name"].lower() for s in api.all_items(f"{url}/semesters")}
    ensure([(semester_key, SEMESTER)], existing, poster("semesters"), report[Kind.SEMESTER])
    semester_ids = {s["name"].lower(): s["id"] for s in api.all_items(f"{url}/semesters")}
    semester_id = semester_ids.get(semester_key)

    print("courses ...", flush=True)
    existing = {f"{c['subject_id']}/{c['semester_id']}" for c in api.all_items(f"{url}/courses")}
    wanted = []
    for plan in (p for p in plans if p.semester_number == 1):
        subject_id = subject_ids.get(plan.code.lower())
        teacher = teacher_list[plan.teacher % len(teacher_list)] if teacher_list else None
        teacher_id = teacher_ids.get(teacher.email) if teacher else None
        if None in (subject_id, semester_id, teacher_id):
            failed(Kind.COURSE)
            continue
        body = {"subject_id": subject_id, "semester_id": semester_id, "teacher_id": teacher_id}
        wanted.append((f"{subject_id}/{semester_id}", body))
    ensure(wanted, existing, poster("courses"), report[Kind.COURSE])
    course_of_subject = {
        c["subject_id"]: c["id"]
        for c in api.all_items(f"{url}/courses")
        if c["semester_id"] == semester_id
    }

    print("programme enrolments ...", flush=True)
    existing = {e["student_id"] for e in api.all_items(f"{url}/programme-enrolments")}
    wanted, first_courses = [], {}
    for index, student in enumerate(student_list):
        code = programme_of(index, len(student_list))
        student_id, programme_id = student_ids.get(student.email), programme_ids.get(code.lower())
        if student_id is None or programme_id is None:
            failed(Kind.PROGRAMME_ENROLMENT)
            continue
        body = {"student_id": student_id, "programme_id": programme_id, "semester_number": 1}
        wanted.append((student_id, body))
        first_courses[student_id] = [
            course_of_subject.get(subject_ids.get(p.code.lower()))
            for p in plans
            if p.programme == code and p.semester_number == 1
        ]
    ensure(wanted, existing, poster("programme-enrolments"), report[Kind.PROGRAMME_ENROLMENT])

    print("course enrolments ...", flush=True)
    existing = {
        f"{e['student_id']}/{e['course_id']}" for e in api.all_items(f"{url}/course-enrolments")
    }
    wanted = []
    for student_id, course_ids in first_courses.items():
        for course_id in course_ids:
            if course_id is None:
                failed(Kind.COURSE_ENROLMENT)
                continue
            body = {"student_id": student_id, "course_id": course_id}
            wanted.append((f"{student_id}/{course_id}", body))
    ensure(wanted, existing, poster("course-enrolments"), report[Kind.COURSE_ENROLMENT])
    return {
        code: course_of_subject[subject_id]
        for code, subject_id in subject_ids.items()
        if subject_id in course_of_subject
    }


def seed_classes(
    api: Api,
    schedule_url: str,
    session_list: list[Session],
    course_ids: dict[str, str],
    room_ids: dict[str, str],
    counts: Counter,
) -> None:
    """The weekly sessions of the courses (decision 032). schedule-service copies the teacher
    from the course and refuses clashes (409), so a session already there counts as such."""
    print("classes ...", flush=True)
    existing = {
        f"{c['course_id']}/{c['weekday']}/{c['start_time']}"
        for c in api.all_items(f"{schedule_url}/classes")
    }
    wanted = []
    for session in session_list:
        course_id = course_ids.get(session.subject_code.lower())
        room_id = room_ids.get(session.room_name.lower())
        if course_id is None or room_id is None:
            counts[Outcome.FAILED] += 1  # its course or room could not be created
            continue
        body = {"course_id": course_id, "room_id": room_id, "weekday": session.weekday,
                "start_time": session.start_time, "end_time": session.end_time}  # fmt: skip
        wanted.append((f"{course_id}/{session.weekday}/{session.start_time}", body))
    ensure(wanted, existing, lambda b: api.call("POST", f"{schedule_url}/classes", b), counts)


# --- decision 042: past weeks of attendance for the AI scan -----------------------------------

HISTORY_BATCH = 50  # past sessions per POST /history (the service's limit)
PLANTED_EVERY = 25  # every 25th student gets a pattern the anomaly scan should find


class Pattern(StrEnum):
    """What a planted student does (decision 042); everyone else attends 80-95%."""

    NORMAL = "normal"
    FADE_OUT = "fade-out"  # attends well, then almost never in the last 2 weeks
    WEEKDAY = "weekday"  # always absent on one weekday
    STREAK = "streak"  # misses every session of one course in the last 2 weeks
    LATE = "late"  # attends, but always 9-13 minutes late


PLANTED = [Pattern.FADE_OUT, Pattern.WEEKDAY, Pattern.STREAK, Pattern.LATE]


def pattern_of(index: int) -> Pattern:
    """Students 7, 32, 57 ... get the planted patterns in turn: 12 of 300."""
    if index % PLANTED_EVERY != 7:
        return Pattern.NORMAL
    return PLANTED[(index // PLANTED_EVERY) % len(PLANTED)]


def past_dates(weekday: str, weeks: int, today: date, first_day: date) -> list[date]:
    """The `weekday` of each of the last `weeks` full weeks before this one, oldest first, from
    the semester start on."""
    this_monday = today - timedelta(days=today.weekday())
    days = [
        this_monday - timedelta(weeks=back) + timedelta(days=WEEKDAYS.index(weekday))
        for back in range(weeks, 0, -1)
    ]
    return [day for day in days if day >= first_day]


def attends(
    email: str, pattern: Pattern, course_id: str, weekday: str, week: int, weeks: int,
    first_course: str, skip_day: str, draw: random.Random,
) -> int | None:  # fmt: skip
    """Seconds after opening the student checks in, or None when absent. `week` counts from 0
    (oldest); `draw` is seeded per student, day and start time (never by an id, which differs per
    cluster), so every run plans the same."""
    recent = week >= weeks - 2
    rate = random.Random(email).uniform(0.80, 0.95)  # the student's own habit
    late = (0, 4)
    if pattern == Pattern.FADE_OUT:
        rate = 0.1 if recent else 0.95
    elif pattern == Pattern.WEEKDAY:
        rate = 0.0 if weekday == skip_day else 0.95
    elif pattern == Pattern.STREAK:
        rate = 0.0 if recent and course_id == first_course else 0.95
    elif pattern == Pattern.LATE:
        rate, late = 0.95, (9, 13)
    if draw.random() >= rate:
        return None
    return draw.randint(*late) * 60 + draw.randint(0, 59)


def plan_history(
    classes: list[dict],
    rosters: dict[str, list[str]],
    email_of: dict[str, str],
    pattern_by_id: dict[str, Pattern],
    weeks: int,
    today: date,
    session_minutes: int = SESSION_MINUTES,
) -> list[dict]:
    """The past sessions to send: one per class and past week, with roster and check-ins."""
    first_day = date.fromisoformat(SEMESTER["start_date"])
    classes = sorted(classes, key=lambda c: (WEEKDAYS.index(c["weekday"]), c["start_time"]))
    first_course: dict[str, str] = {}  # student -> the course of their first class in the week
    first_day_of: dict[str, str] = {}  # student -> the weekday of that class
    for klass in classes:
        for student in rosters.get(klass["course_id"], []):
            first_course.setdefault(student, klass["course_id"])
            first_day_of.setdefault(student, klass["weekday"])
    result = []
    for klass in classes:
        roster = sorted(rosters.get(klass["course_id"], []))
        if not roster:
            continue
        days = past_dates(klass["weekday"], weeks, today, first_day)
        offset = weeks - len(days)  # weeks before the semester start are left out
        for week, day in enumerate(days, start=offset):
            opened = datetime.combine(day, time.fromisoformat(klass["start_time"]), UTC)
            check_ins = []
            for student in roster:
                email = email_of.get(student, student)
                draw = random.Random(f"{email}/{day.isoformat()}/{klass['start_time']}")
                seconds = attends(
                    email, pattern_by_id.get(student, Pattern.NORMAL), klass["course_id"],
                    klass["weekday"], week, weeks, first_course[student], first_day_of[student],
                    draw,
                )  # fmt: skip
                if seconds is not None:
                    at = opened + timedelta(seconds=min(seconds, session_minutes * 60 - 1))
                    check_ins.append({"student_id": student, "checked_at": at.isoformat()})
            result.append(
                {"class_id": klass["id"], "course_id": klass["course_id"],
                 "teacher_id": klass["teacher_id"], "opened_at": opened.isoformat(),
                 "roster": roster, "check_ins": check_ins}
            )  # fmt: skip
    return result


def seed_history(
    api: Api,
    settings: Settings,
    student_list: list[Person],
    student_ids: dict[str, str],
    counts: Counter,
) -> None:
    """Send the planned past sessions that attendance-service does not have yet. `make seed`
    opens POST /history only while it runs (ALLOW_HISTORY_IMPORT, decision 042)."""
    print("past attendance (decision 042) ...", flush=True)
    url = settings.attendance_url
    try:
        stored = {
            (s["class_id"], datetime.fromisoformat(s["opened_at"]))
            for s in api.all_items(f"{url}/sessions")
        }
        classes = api.all_items(f"{settings.schedule_url}/classes")
        enrolments = api.all_items(f"{settings.curriculum_url}/course-enrolments")
    except SeedError as error:  # attendance-service missing: the rest of the seed still counts
        counts[Outcome.FAILED] += 1
        print(f"  no attendance history: {error}", flush=True)
        return
    rosters: dict[str, list[str]] = {}
    for enrolment in enrolments:
        rosters.setdefault(enrolment["course_id"], []).append(enrolment["student_id"])
    email_of = {student_ids[p.email]: p.email for p in student_list if p.email in student_ids}
    pattern_by_id = {
        student_ids[p.email]: pattern_of(i)
        for i, p in enumerate(student_list)
        if p.email in student_ids
    }
    today = settings.today or datetime.now(UTC).date()
    planned = plan_history(
        classes, rosters, email_of, pattern_by_id, settings.history_weeks, today,
        settings.session_minutes,
    )  # fmt: skip
    missing = []
    for past in planned:
        if (past["class_id"], datetime.fromisoformat(past["opened_at"])) in stored:
            counts[Outcome.EXISTS] += 1
        else:
            missing.append(past)
    for start in range(0, len(missing), HISTORY_BATCH):
        batch = missing[start : start + HISTORY_BATCH]
        status, answer = api.call("POST", f"{url}/history", {"sessions": batch})
        if status == 201 and isinstance(answer, dict):
            counts[Outcome.ADDED] += answer["added"]
            counts[Outcome.EXISTS] += answer["existing"]
            continue
        counts[Outcome.FAILED] += len(batch)
        kind = answer.get("type") if isinstance(answer, dict) else None
        print(f"  failed ({status} {kind or ''}): {len(batch)} past sessions", flush=True)
        if kind == "history_import_off":
            print("  the import is off: run it with make seed, which turns it on", flush=True)
            counts[Outcome.FAILED] += len(missing) - start - len(batch)
            return


def reset_passwords(
    api: Api,
    users_url: str,
    known: dict[str, str],
    password: str,
    first_admin: str,
    counts: Counter,
) -> None:
    """Give the new password to every login of the seed domain that existed before this run,
    and to the first admin, last (decisions 028, 030). Nobody else is touched."""
    first_admin = first_admin.lower()
    targets = sorted(
        (email for email in known if email.endswith(f"@{DOMAIN}") or email == first_admin),
        key=lambda email: email == first_admin,  # the seed's own login changes last
    )
    for email in targets:
        status, _ = api.call("PATCH", f"{users_url}/{known[email]}", {"password": password})
        if status == 200:
            counts[Outcome.UPDATED] += 1
            if email == first_admin:
                api.passwords.insert(0, password)  # later re-logins use the new password
        else:
            counts[Outcome.FAILED] += 1
            print(f"  failed ({status}): new password for {email}", flush=True)


def login_body(email: str, password: str, role: Role, person_id: str | None) -> dict:
    return {"email": email, "password": password, "role": str(role), "person_id": person_id}


def main() -> int:
    try:
        report = run(Settings.from_env(dict(os.environ)))
    except SeedError as error:
        print(f"seed stopped: {error}", file=sys.stderr, flush=True)
        return 2
    print("summary:")
    for kind, counts in report.items():
        print(f"  {kind:20} " + ", ".join(f"{o}: {counts[o]}" for o in Outcome))
    print(f"logins: firstname.lastname@{DOMAIN}, password in Secret seed-users (make passwords)")
    return 1 if any(counts[Outcome.FAILED] for counts in report.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
