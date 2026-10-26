"""Demo data: python -m app.seed. Inserts only the e-mails that are missing, so it can run on
every upgrade and never overwrites edits. Invented people, @example.org addresses."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Student, Teacher

STUDENTS = [
    ("Ana Popescu", "ana.popescu@example.org", "A1"),
    ("Mihai Ionescu", "mihai.ionescu@example.org", "A1"),
    ("Elena Dumitru", "elena.dumitru@example.org", "A2"),
    ("Andrei Stan", "andrei.stan@example.org", "B1"),
    ("Maria Radu", "maria.radu@example.org", "B1"),
    ("Luca Marin", "luca.marin@example.org", "B2"),
]
TEACHERS = [
    ("Dr. Irina Vasile", "irina.vasile@example.org", "Computer Science"),
    ("Prof. Victor Matei", "victor.matei@example.org", "Physics"),
    ("Dr. Sofia Neagu", "sofia.neagu@example.org", "Mathematics"),
]


def seed(session: Session) -> dict[str, int]:
    """Add the missing demo rows; returns how many were added per table."""
    added = {"students": 0, "teachers": 0}
    for name, email, group in STUDENTS:
        if session.scalar(select(Student.id).where(func.lower(Student.email) == email)) is None:
            session.add(Student(name=name, email=email, group_name=group))
            added["students"] += 1
    for name, email, department in TEACHERS:
        if session.scalar(select(Teacher.id).where(func.lower(Teacher.email) == email)) is None:
            session.add(Teacher(name=name, email=email, department=department))
            added["teachers"] += 1
    session.commit()
    return added


if __name__ == "__main__":
    with Session(get_engine()) as session:
        print(f"seeded: {seed(session)}")
