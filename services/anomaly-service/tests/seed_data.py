"""The seed's planted attendance (deploy/helm/seed, decision 042) as anomaly-service records, so
a test can check the model on the data the demo really uses. No cluster: the seed's own plan."""

import importlib.util
import uuid
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from app.features import Record

SEED = Path(__file__).resolve().parents[3] / "deploy" / "helm" / "seed" / "files" / "seed.py"


def load_seed():
    spec = importlib.util.spec_from_file_location("seed_script", SEED)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


seed = load_seed()


def planted(today: date, namespace: uuid.UUID) -> tuple[list[Record], dict[str, object]]:
    """Records of the 720 past sessions `make seed` writes on `today`, and the pattern of each
    student id. `namespace` makes the ids: another namespace is another cluster."""

    def make_id(name: str) -> str:
        return str(uuid.uuid5(namespace, name))

    students = seed.students(300)
    ids = {p.email: make_id(p.email) for p in students}
    plans = [p for p in seed.subjects() if p.semester_number == 1]
    rosters: dict[str, list[str]] = defaultdict(list)
    for index, person in enumerate(students):
        programme = seed.programme_of(index, len(students))
        for plan in plans:
            if plan.programme == programme:
                rosters[make_id(plan.code)].append(ids[person.email])
    classes = [
        {"id": make_id(f"{s.subject_code}/{s.weekday}"), "course_id": make_id(s.subject_code),
         "teacher_id": make_id(f"teacher-{s.teacher}"), "weekday": s.weekday,
         "start_time": s.start_time}
        for s in seed.sessions(seed.rooms(20))
    ]  # fmt: skip
    email_of = {v: k for k, v in ids.items()}
    pattern = {ids[p.email]: seed.pattern_of(i) for i, p in enumerate(students)}
    records = []
    for past in seed.plan_history(classes, rosters, email_of, pattern, 6, today):
        opened = datetime.fromisoformat(past["opened_at"])
        late = {
            c["student_id"]: (datetime.fromisoformat(c["checked_at"]) - opened).total_seconds() / 60
            for c in past["check_ins"]
        }
        session = uuid.uuid4()
        for student in past["roster"]:
            records.append(
                Record(session, uuid.UUID(past["course_id"]), uuid.UUID(past["teacher_id"]),
                       opened, uuid.UUID(student), student in late,
                       round(late[student], 1) if student in late else None)
            )  # fmt: skip
    return records, pattern
