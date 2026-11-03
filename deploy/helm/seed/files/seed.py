"""Many test users through the service APIs (decision 027). Standard library only: it runs from a
ConfigMap on the plain python image.

Creates students and teachers (people-service), rooms and classes (schedule-service) and one login
per person plus a few admins (auth-service), as the first admin. Only what is missing is added,
so it can run again. Settings come from the environment (see deploy/helm/seed/values.yaml).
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
from enum import StrEnum

DOMAIN = "example.com"  # reserved for examples (RFC 2606): never a real mailbox
PAGE = 200  # the largest page every service accepts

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
DEPARTMENTS = ["Computer Science", "Mathematics", "Physics", "Chemistry", "Economics", "Languages"]
SUBJECTS = [
    "Algorithms", "Databases", "Networks", "Operating Systems", "Calculus", "Linear Algebra",
    "Statistics", "Mechanics", "Optics", "Organic Chemistry", "Microeconomics", "English",
]  # fmt: skip
BUILDINGS = ["Main building", "Science building", "North wing"]
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday"]
TIMES = [("08:00", "09:30"), ("10:00", "11:30"), ("12:00", "13:30"), ("14:00", "15:30")]
SLOTS = [(day, start, end) for day in WEEKDAYS for start, end in TIMES]  # 20 per week


class Kind(StrEnum):
    STUDENT = "students"
    TEACHER = "teachers"
    ROOM = "rooms"
    CLASS = "classes"
    LOGIN = "logins"


class Outcome(StrEnum):
    ADDED = "added"
    UPDATED = "updated"  # an existing seed login got the new password (decision 028)
    EXISTS = "already there"
    FAILED = "failed"


class Role(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"


class SeedError(Exception):
    """The seed cannot go on (e.g. the admin login fails)."""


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
class Lesson:
    name: str
    teacher_email: str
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
    """Names after the first `after_students` pairs, so teachers never share a student's name."""
    return [
        Person(f"Dr. {first} {last}", _email(first, last), DEPARTMENTS[i % len(DEPARTMENTS)])
        for i, (first, last) in enumerate(_people(count, after_students))
    ]


def admin_emails(count: int) -> list[str]:
    return [f"admin.{i + 1}@{DOMAIN}" for i in range(count)]


def rooms(count: int) -> list[Room]:
    return [
        Room(f"S{101 + i}", BUILDINGS[i % len(BUILDINGS)], 24 + (i % 5) * 24) for i in range(count)
    ]


def lessons(count: int, teacher_list: list[Person], room_list: list[Room]) -> list[Lesson]:
    """Weekly classes that never overlap in a room or for a teacher.

    Class k uses room k mod R in time slot k div R, so a room has at most one class per slot.
    Its teacher is the next one whose week is still free in that slot.
    """
    if count > len(room_list) * len(SLOTS):
        raise SeedError(
            f"{count} classes do not fit in {len(room_list)} rooms x {len(SLOTS)} slots"
        )
    busy: set[tuple[str, int]] = set()  # (teacher e-mail, slot)
    result = []
    next_teacher = 0
    for k in range(count):
        room, slot = room_list[k % len(room_list)], k // len(room_list)
        for step in range(len(teacher_list)):
            teacher = teacher_list[(next_teacher + step) % len(teacher_list)]
            if (teacher.email, slot) not in busy:
                break
        else:
            raise SeedError(f"not enough teachers for {count} classes")
        next_teacher = (next_teacher + step + 1) % len(teacher_list)
        busy.add((teacher.email, slot))
        weekday, start, end = SLOTS[slot]
        subject = SUBJECTS[k % len(SUBJECTS)]
        name = f"{subject} {k // len(SUBJECTS) + 1}"
        result.append(Lesson(name, teacher.email, room.name, weekday, start, end))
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
    students: int = 300
    teachers: int = 30
    admins: int = 3
    rooms: int = 20
    classes: int = 60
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
                students=number("SEED_STUDENTS", 300),
                teachers=number("SEED_TEACHERS", 30),
                admins=number("SEED_ADMINS", 3),
                rooms=number("SEED_ROOMS", 20),
                classes=number("SEED_CLASSES", 60),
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
    lesson_list = lessons(settings.classes, teacher_list, room_list)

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

    print("classes ...", flush=True)
    existing = {c["name"] for c in api.all_items(f"{klass}/classes")}
    wanted = []
    for lesson in lesson_list:
        teacher_id, room_id = (
            teacher_ids.get(lesson.teacher_email),
            room_ids.get(lesson.room_name.lower()),
        )
        if teacher_id is None or room_id is None:
            report[Kind.CLASS][Outcome.FAILED] += 1  # its teacher or room could not be created
            continue
        body = {
            "name": lesson.name,
            "teacher_id": teacher_id,
            "room_id": room_id,
            "weekday": lesson.weekday,
            "start_time": lesson.start_time,
            "end_time": lesson.end_time,
        }
        wanted.append((lesson.name, body))
    ensure(wanted, existing, lambda b: api.call("POST", f"{klass}/classes", b), report[Kind.CLASS])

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
    return report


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
        print(f"  {kind:9} " + ", ".join(f"{o}: {counts[o]}" for o in Outcome))
    print(f"logins: firstname.lastname@{DOMAIN}, password in Secret seed-users (make passwords)")
    return 1 if any(counts[Outcome.FAILED] for counts in report.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
