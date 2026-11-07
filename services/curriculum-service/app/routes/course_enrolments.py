"""Routes for /course-enrolments (decision 031): a student attending a course.
Docs: services/curriculum-service/README.md -> Course enrolment rule."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.auth import ADMINS, Principal, check_own_student, own_student_filter, require_login
from app.crud import commit, get_or_404, page
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.models import Course, CourseEnrolment, ProgrammeEnrolment, Subject
from app.schemas import CourseEnrolmentIn, CourseEnrolmentOut, Page

router = APIRouter(prefix="/course-enrolments", tags=["course enrolments"])
Reader = Annotated[Principal, Depends(require_login)]


def check_rule(session: Session, student_id: uuid.UUID, course_id: uuid.UUID) -> None:
    """The strict rule: the course's subject is in the student's programme and in the student's
    current semester number. All local: no other service is asked (the student was checked in
    people-service when the programme enrolment was made)."""
    course = session.get(Course, course_id)
    if course is None:
        raise ApiError(ErrorType.UNKNOWN_COURSE, 422, f"No course with id {course_id}.")
    enrolment = session.get(ProgrammeEnrolment, student_id)
    if enrolment is None:
        detail = f"Student {student_id} is not enrolled in any programme."
        raise ApiError(ErrorType.NO_PROGRAMME_ENROLMENT, 422, detail)
    subject = session.get(Subject, course.subject_id)
    if subject.programme_id != enrolment.programme_id:
        detail = "The course belongs to another programme than the student's."
        raise ApiError(ErrorType.NOT_IN_PROGRAMME, 422, detail)
    if subject.semester_number != enrolment.semester_number:
        detail = (
            f"The course is for semester number {subject.semester_number}; "
            f"the student is in semester number {enrolment.semester_number}."
        )
        raise ApiError(ErrorType.WRONG_SEMESTER_NUMBER, 422, detail)


@router.get("", response_model=Page[CourseEnrolmentOut])
def list_course_enrolments(
    session: SessionDep,
    user: Reader,
    course_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    filters = {CourseEnrolment.course_id: course_id, CourseEnrolment.student_id: student_id}
    conditions = [column == value for column, value in filters.items() if value is not None]
    if (own := own_student_filter(user)) is not None:  # a student sees only their rows (036)
        conditions.append(CourseEnrolment.student_id.in_(own))
    order = CourseEnrolment.created_at
    rows, total = page(session, CourseEnrolment, order, limit, offset, *conditions)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.post("", response_model=CourseEnrolmentOut, status_code=201, dependencies=[Depends(ADMINS)])
def create_course_enrolment(body: CourseEnrolmentIn, response: Response, session: SessionDep):
    check_rule(session, body.student_id, body.course_id)
    enrolment = CourseEnrolment(**body.model_dump())
    session.add(enrolment)
    commit(session)  # the same student and course twice -> 409 already_enrolled
    response.headers["Location"] = f"/course-enrolments/{enrolment.id}"
    return enrolment


@router.get("/{enrolment_id}", response_model=CourseEnrolmentOut)
def read_course_enrolment(enrolment_id: uuid.UUID, session: SessionDep, user: Reader):
    enrolment = get_or_404(session, CourseEnrolment, enrolment_id, "course enrolment")
    check_own_student(user, enrolment.student_id)  # the path holds no student id (036)
    return enrolment
