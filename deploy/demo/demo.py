"""make demo / make demo-off (services/demo/README.md -> Demo mode). Python standard library only.

on   runs the AI scan, picks a teacher with warnings and a student of one of their classes, sets
     a one-day "Demo holiday" in the week the student timetable opens on (not today, so the
     check-in still works), prints the logins and passwords to use and opens the demo tabs in the
     browser, each UI with its e-mail already filled in (`?email=`).
off  sends Back to live to the showcase page and removes the demo holiday.

Everything goes through the gateway on 127.0.0.1, with the host name in the Host header, so it
works on every OS whether or not `*.localhost` resolves. The password comes from the environment
(DEMO_PASSWORD, GRAFANA_PASSWORD), never from the command line, and is printed in this terminal
only. A tab gets the e-mail in its address, never a password.
"""

import http.client
import json
import os
import ssl
import sys
import webbrowser
from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from urllib.parse import quote, urlencode

ADMIN_EMAIL = "admin.1@example.com"  # a seed admin: it has the seed password (decision 030)
GATEWAY = ("127.0.0.1", 8443)  # k3d load balancer, HTTPS (decision 025)
WEB = ("127.0.0.1", 8080)  # plain HTTP: the showcase page
SCAN_PATH = "/api/anomaly/runs"
SCAN_TIMEOUT = 300  # seconds: each Groq batch may wait up to 60 s after a 429
ADMIN_HOST = "admin.localhost"
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DEMO_HOLIDAY = "Demo holiday"  # decision 052; make demo-off removes every holiday of this name
HOLIDAYS = "/api/schedule/holidays"

# Grafana Explore on the Tempo data source (decision 049): the traces of the last 15 minutes.
_TEMPO_PANE = {
    "a": {
        "datasource": "tempo",
        "queries": [
            {
                "refId": "A",
                "datasource": {"type": "tempo", "uid": "tempo"},
                "queryType": "traceqlSearch",
                "limit": 20,
            }
        ],
        "range": {"from": "now-15m", "to": "now"},
    }
}
TRACES = "http://grafana.localhost:8080/explore?schemaVersion=1&panes=" + quote(
    json.dumps(_TEMPO_PANE, separators=(",", ":"))
)

TABS = {
    "Showcase": "http://demo.localhost:8080",
    "Grafana": "http://grafana.localhost:8080/d/carbon-portal",
    "Traces": TRACES,
    "Admin": "https://admin.localhost:8443",
    "Teacher": "https://teacher.localhost:8443",
    "Student": "https://student.localhost:8443",
}

Api = Callable[[str, str, dict | None], dict]


class DemoError(Exception):
    """Something the presenter must fix first; the message says what."""


def gateway(token: str | None = None) -> Api:
    """Calls the portal API as one caller, through the gateway, on the admin host."""
    context = ssl._create_unverified_context()  # Traefik's self-signed certificate, local only

    def call(method: str, path: str, body: dict | None = None) -> dict:
        # The AI scan answers when it is done: Groq batches with a rate-limit wait take minutes.
        timeout = SCAN_TIMEOUT if path == SCAN_PATH else 60
        connection = http.client.HTTPSConnection(*GATEWAY, timeout=timeout, context=context)
        headers = {"Host": ADMIN_HOST, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            connection.request(method, path, json.dumps(body) if body else None, headers)
            response = connection.getresponse()
            data = response.read()
        except TimeoutError as error:
            raise DemoError(
                f"{method} {path} took longer than {timeout} s; it may still finish, try again"
            ) from error
        except OSError as error:
            raise DemoError(f"the gateway does not answer ({error}); is the cluster up?") from error
        finally:
            connection.close()
        if response.status >= 400:
            raise DemoError(f"{method} {path} answered {response.status}")
        return json.loads(data) if data else {}

    return call


def pick_teacher(warnings: list[dict]) -> tuple[str, str] | None:
    """(teacher id, course id) with the most warnings, so the Warnings tab has something to show."""
    if not warnings:
        return None
    (teacher, course), _ = Counter((w["teacher_id"], w["course_id"]) for w in warnings).most_common(
        1
    )[0]
    return teacher, course


def prepare(api: Api) -> dict:
    """Scan, then choose who to log in as. Returns what the cheat sheet prints."""
    api("POST", SCAN_PATH, None)
    warnings = api("GET", "/api/anomaly/warnings?limit=200", None)["items"]
    picked = pick_teacher(warnings)
    if picked is None:
        raise DemoError("the AI scan found no warnings; run make seed first")
    teacher_id, course_id = picked
    classes = api("GET", f"/api/schedule/classes?course_id={course_id}&limit=50", None)["items"]
    enrolled = api(
        "GET", f"/api/curriculum/course-enrolments?course_id={course_id}&limit=50", None
    )["items"]
    if not classes or not enrolled:
        raise DemoError("the course with warnings has no class or no students; run make seed")
    first = min(classes, key=lambda c: (WEEKDAYS.index(c["weekday"]), c["start_time"]))
    teacher = api("GET", f"/api/people/teachers/{teacher_id}", None)
    student = api("GET", f"/api/people/students/{enrolled[0]['student_id']}", None)
    return {
        "teacher": teacher["email"],
        "student": student["email"],
        "class": f"{first['weekday']} {first['start_time']}",
        "warnings": sum(1 for w in warnings if w["teacher_id"] == teacher_id),
    }


def demo_holiday_day(today: date) -> date:
    """A weekday of the week the student timetable opens on, never today: a holiday today would
    refuse the teacher's check-in in the same demo. Mon-Thu: tomorrow; Fri-Sun: that Monday."""
    if today.weekday() <= 3:
        return today + timedelta(days=1)
    return today - timedelta(days=today.weekday())


def remove_demo_holiday(api: Api) -> int:
    """Deletes every holiday named DEMO_HOLIDAY; returns how many."""
    old = [
        h for h in api("GET", f"{HOLIDAYS}?limit=200", None)["items"] if h["name"] == DEMO_HOLIDAY
    ]
    for holiday in old:
        api("DELETE", f"{HOLIDAYS}/{holiday['id']}", None)
    return len(old)


def set_demo_holiday(api: Api, today: date) -> date:
    """One demo holiday (an old one is replaced), so the student week shows one."""
    remove_demo_holiday(api)
    day = demo_holiday_day(today)
    api("POST", HOLIDAYS, {"name": DEMO_HOLIDAY, "start_date": day.isoformat(), "days": 1})
    return day


def tab_urls(picked: dict) -> dict[str, str]:
    """The tabs to open; each UI with the e-mail of its demo login filled in."""
    emails = {"Admin": ADMIN_EMAIL, "Teacher": picked["teacher"], "Student": picked["student"]}
    return {
        name: f"{url}/?{urlencode({'email': emails[name]})}" if name in emails else url
        for name, url in TABS.items()
    }


def cheat_sheet(picked: dict, password: str = "", grafana_password: str = "") -> str:
    lines = [
        "Demo ready. The e-mails are filled in; type the password and log in once in each tab.",
        f"  Password  {password or '(make passwords)'}  (Admin, Teacher, Student)",
        f"  Showcase  {TABS['Showcase']:<47} press Enter demo",
        f"  Grafana   {TABS['Grafana']:<47} admin  {grafana_password or '(make passwords)'}",
        "  Traces    Grafana Explore, data source Tempo (the last 15 minutes)",
        f"  Admin     {TABS['Admin']:<47} {ADMIN_EMAIL}",
        f"  Teacher   {TABS['Teacher']:<47} {picked['teacher']}"
        f"  ({picked['warnings']} warnings; class {picked['class']})",
        f"  Student   {TABS['Student']:<47} {picked['student']}  (in that class)",
    ]
    if picked.get("holiday"):
        lines.append(f"  Holiday   {picked['holiday']} ({DEMO_HOLIDAY}): in the student week")
    return "\n".join(lines)


def back_to_live() -> None:
    connection = http.client.HTTPConnection(*WEB, timeout=10)
    try:
        connection.request("POST", "/api/scenario/live", headers={"Host": "demo.localhost"})
        if connection.getresponse().status >= 400:
            raise DemoError("the showcase could not go back to live data")
    except OSError as error:
        raise DemoError(f"the showcase does not answer ({error})") from error
    finally:
        connection.close()


def admin_api() -> Api:
    password = os.environ.get("DEMO_PASSWORD", "")
    if not password:
        raise DemoError("no seed password; run make seed first")
    login = gateway()("POST", "/api/auth/login", {"email": ADMIN_EMAIL, "password": password})
    return gateway(login["access_token"])


def main(command: str) -> None:
    if command == "off":
        back_to_live()
        print("Showcase: back to live data.")
        if remove_demo_holiday(admin_api()):
            print(f"{DEMO_HOLIDAY}: removed.")
        return
    api = admin_api()
    print("Running the AI scan and choosing the logins (about half a minute) ...")
    picked = prepare(api)
    picked["holiday"] = set_demo_holiday(api, date.today()).isoformat()
    password = os.environ.get("DEMO_PASSWORD", "")
    print(cheat_sheet(picked, password, os.environ.get("GRAFANA_PASSWORD", "")))
    if not os.environ.get("DEMO_NO_BROWSER"):
        for url in tab_urls(picked).values():
            webbrowser.open_new_tab(url)


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "on")
    except DemoError as error:
        sys.exit(f"make demo: {error}")
