"""make demo / make demo-off (services/demo/README.md -> Demo mode). Python standard library only.

on   runs the AI scan, picks a teacher with warnings and a student of one of their classes,
     prints the logins to use and opens the demo tabs in the browser.
off  sends Back to live to the showcase page.

Everything goes through the gateway on 127.0.0.1, with the host name in the Host header, so it
works on every OS whether or not `*.localhost` resolves. The password comes from the environment
(DEMO_PASSWORD), never from the command line.
"""

import http.client
import json
import os
import ssl
import sys
import webbrowser
from collections import Counter
from collections.abc import Callable

ADMIN_EMAIL = "admin.1@example.com"  # a seed admin: it has the seed password (decision 030)
GATEWAY = ("127.0.0.1", 8443)  # k3d load balancer, HTTPS (decision 025)
WEB = ("127.0.0.1", 8080)  # plain HTTP: the showcase page
ADMIN_HOST = "admin.localhost"
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

TABS = {
    "Showcase": "http://demo.localhost:8080",
    "Grafana": "http://grafana.localhost:8080/d/carbon-portal",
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
        connection = http.client.HTTPSConnection(*GATEWAY, timeout=60, context=context)
        headers = {"Host": ADMIN_HOST, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            connection.request(method, path, json.dumps(body) if body else None, headers)
            response = connection.getresponse()
            data = response.read()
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
    api("POST", "/api/anomaly/runs", None)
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


def cheat_sheet(picked: dict) -> str:
    return "\n".join(
        [
            "Demo ready. Log in once in each tab; password: the seed password (make passwords).",
            f"  Showcase  {TABS['Showcase']:<47} press Enter demo",
            f"  Grafana   {TABS['Grafana']:<47} admin (make passwords)",
            f"  Admin     {TABS['Admin']:<47} {ADMIN_EMAIL}",
            f"  Teacher   {TABS['Teacher']:<47} {picked['teacher']}"
            f"  ({picked['warnings']} warnings; class {picked['class']})",
            f"  Student   {TABS['Student']:<47} {picked['student']}  (in that class)",
        ]
    )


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


def main(command: str) -> None:
    if command == "off":
        back_to_live()
        print("Showcase: back to live data.")
        return
    password = os.environ.get("DEMO_PASSWORD", "")
    if not password:
        raise DemoError("no seed password; run make seed first")
    login = gateway()("POST", "/api/auth/login", {"email": ADMIN_EMAIL, "password": password})
    print("Running the AI scan and choosing the logins (about half a minute) ...")
    print(cheat_sheet(prepare(gateway(login["access_token"]))))
    if not os.environ.get("DEMO_NO_BROWSER"):
        for url in TABS.values():
            webbrowser.open_new_tab(url)


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "on")
    except DemoError as error:
        sys.exit(f"make demo: {error}")
