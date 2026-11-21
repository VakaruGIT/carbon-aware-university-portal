"""Attendance records -> one feature row per (student, course) (decision 042). Pure functions:
no network, no database. Docs: services/anomaly-service/README.md -> How a scan works."""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean

MIN_SESSIONS = 4  # fewer: too little to tell anything, the row is not scored
RECENT = timedelta(weeks=2)  # "recent" for the drop: the 2 weeks up to the newest session
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

# The order of the model's input columns.
COLUMNS = ["rate", "rate_vs_class", "drop", "streak", "weekday_gap", "late"]


@dataclass(frozen=True)
class Record:
    """One row of attendance-service GET /records."""

    session_id: uuid.UUID
    course_id: uuid.UUID
    teacher_id: uuid.UUID
    opened_at: datetime
    student_id: uuid.UUID
    present: bool
    minutes_late: float | None

    @classmethod
    def parse(cls, item: dict) -> "Record":
        return cls(
            session_id=uuid.UUID(item["session_id"]),
            course_id=uuid.UUID(item["course_id"]),
            teacher_id=uuid.UUID(item["teacher_id"]),
            opened_at=datetime.fromisoformat(item["opened_at"]),
            student_id=uuid.UUID(item["student_id"]),
            present=bool(item["present"]),
            minutes_late=item.get("minutes_late"),
        )


@dataclass(frozen=True)
class Row:
    """The features of one student in one course, plus what the reason text needs."""

    student_id: uuid.UUID
    course_id: uuid.UUID
    teacher_id: uuid.UUID
    sessions: int
    rate: float  # share of sessions attended
    rate_vs_class: float  # rate minus the course average
    drop: float  # recent rate minus the rate before (negative = worse lately)
    streak: int  # sessions missed in a row, up to the last one
    weekday_gap: float  # absence rate on the worst weekday minus on the other days
    late: float  # average minutes after opening, over attended sessions
    class_rate: float
    recent_rate: float | None
    before_rate: float | None
    worst_weekday: str | None

    def vector(self) -> list[float]:
        return [float(getattr(self, column)) for column in COLUMNS]

    def numbers(self) -> dict:
        """What may leave the cluster (decision 042): numbers and a weekday, no id."""
        return {
            "sessions": self.sessions,
            "rate": round(self.rate, 2),
            "class_rate": round(self.class_rate, 2),
            "rate_vs_class": round(self.rate_vs_class, 2),
            "recent_rate": None if self.recent_rate is None else round(self.recent_rate, 2),
            "before_rate": None if self.before_rate is None else round(self.before_rate, 2),
            "drop": round(self.drop, 2),
            "streak": self.streak,
            "worst_weekday": self.worst_weekday,
            "weekday_gap": round(self.weekday_gap, 2),
            "late": round(self.late, 1),
        }


def share(records: list[Record]) -> float | None:
    return sum(r.present for r in records) / len(records) if records else None


def trailing_absences(records: list[Record]) -> int:
    streak = 0
    for record in reversed(records):  # newest first
        if record.present:
            break
        streak += 1
    return streak


def weekday_gap(records: list[Record]) -> tuple[float, str | None]:
    """The weekday with the highest absence rate, and how much higher it is than the others."""
    by_day: dict[str, list[Record]] = defaultdict(list)
    for record in records:
        by_day[WEEKDAYS[record.opened_at.weekday()]].append(record)
    if len(by_day) < 2:
        return 0.0, None
    absence = {day: 1 - share(rows) for day, rows in by_day.items()}
    worst = max(absence, key=lambda day: (absence[day], -WEEKDAYS.index(day)))
    others = [r for day, rows in by_day.items() if day != worst for r in rows]
    return absence[worst] - (1 - share(others)), worst


def build_rows(records: list[Record]) -> list[Row]:
    """One row per (student, course) with at least MIN_SESSIONS sessions. "Recent" counts back
    from the newest session in the data, so a week without sessions does not look like a drop."""
    groups: dict[tuple[uuid.UUID, uuid.UUID], list[Record]] = defaultdict(list)
    for record in records:
        groups[(record.student_id, record.course_id)].append(record)
    for rows in groups.values():
        rows.sort(key=lambda r: r.opened_at)

    scored = {key: rows for key, rows in groups.items() if len(rows) >= MIN_SESSIONS}
    per_course: dict[uuid.UUID, list[float]] = defaultdict(list)
    for (_, course), rows in scored.items():
        per_course[course].append(share(rows))
    class_rate = {course: mean(rates) for course, rates in per_course.items()}

    if not scored:
        return []
    since = max(r.opened_at for rows in scored.values() for r in rows) - RECENT
    result = []
    for (student, course), rows in sorted(scored.items(), key=lambda item: str(item[0])):
        rate = share(rows)
        recent = [r for r in rows if r.opened_at > since]
        before = [r for r in rows if r.opened_at <= since]
        recent_rate, before_rate = share(recent), share(before)
        drop = recent_rate - before_rate if recent and before else 0.0
        gap, worst = weekday_gap(rows)
        late = [r.minutes_late for r in rows if r.present and r.minutes_late is not None]
        result.append(
            Row(
                student_id=student,
                course_id=course,
                teacher_id=rows[-1].teacher_id,  # the course's teacher at the last session
                sessions=len(rows),
                rate=rate,
                rate_vs_class=rate - class_rate[course],
                drop=drop,
                streak=trailing_absences(rows),
                weekday_gap=gap,
                late=mean(late) if late else 0.0,
                class_rate=class_rate[course],
                recent_rate=recent_rate,
                before_rate=before_rate,
                worst_weekday=worst,
            )
        )
    return result
