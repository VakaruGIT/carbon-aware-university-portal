"""Route for /students/{student_id}/overview (decision 035): everything the student pages need
from this service in one read. Docs: services/curriculum-service/README.md -> API."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Principal, check_own_student, require_login
from app.crud import get_or_404
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.models import Course, CourseEnrolment, Programme, ProgrammeEnrolment, Semester, Subject
from app.schemas import OverviewCourse, OverviewOut, OverviewSubject, ProgrammeOut, SemesterOut

router = APIRouter(prefix="/students", tags=["students"])


def today() -> date:
    """The campus day; tests replace it."""
    return datetime.now(UTC).date()


def current_semester(session: Session, day: date) -> Semester | None:
    """The semester whose dates contain `day`; otherwise the next one to start; otherwise the
    latest one (decision 035). None while no semester exists."""
    semesters = session.scalars(select(Semester).order_by(Semester.start_date)).all()
    running = [s for s in semesters if s.start_date <= day <= s.end_date]
    upcoming = [s for s in semesters if s.start_date > day]
    if running:
        return running[0]
    if upcoming:
        return upcoming[0]
    return semesters[-1] if semesters else None


@router.get("/{student_id}/overview", response_model=OverviewOut)
def overview(
    student_id: uuid.UUID,
    session: SessionDep,
    user: Annotated[Principal, Depends(require_login)],
    semester_id: uuid.UUID | None = None,
):
    """Programme, semester number, the current (or given) semester and the student's courses in
    it, each with its subject. A student reads only their own (decision 036)."""
    check_own_student(user, student_id)  # before the database: same 403 for unknown ids
    enrolment = get_or_404(
        session, ProgrammeEnrolment, student_id, "programme enrolment for student"
    )
    programme = session.get(Programme, enrolment.programme_id)
    if semester_id is not None:
        semester = session.get(Semester, semester_id)
        if semester is None:
            raise ApiError(ErrorType.UNKNOWN_SEMESTER, 422, f"No semester with id {semester_id}.")
    else:
        semester = current_semester(session, today())

    courses: list[OverviewCourse] = []
    if semester is not None:
        rows = session.execute(
            select(Course, Subject)
            .join(CourseEnrolment, CourseEnrolment.course_id == Course.id)
            .join(Subject, Subject.id == Course.subject_id)
            .where(CourseEnrolment.student_id == student_id, Course.semester_id == semester.id)
            .order_by(Subject.code)
        ).all()
        courses = [
            OverviewCourse(
                id=course.id,
                teacher_id=course.teacher_id,
                subject=OverviewSubject.model_validate(subject),
            )
            for course, subject in rows
        ]
    return OverviewOut(
        student_id=student_id,
        semester_number=enrolment.semester_number,
        programme=ProgrammeOut.model_validate(programme),
        semester=SemesterOut.model_validate(semester) if semester else None,
        courses=courses,
    )
