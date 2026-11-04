"""Routes for /courses (decisions 031, 032). Docs: services/curriculum-service/README.md -> API.

Writes ask other services first, so no database connection is held while we wait for them."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import ADMINS, Principal, require_login
from app.clients import Person, check_person, course_has_classes
from app.crud import commit, get_or_404, page
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.models import Course, Semester, Subject
from app.schemas import CourseIn, CourseOut, CoursePatch, Page

router = APIRouter(prefix="/courses", tags=["courses"])
Admin = Annotated[Principal, Depends(ADMINS)]


@router.get("", response_model=Page[CourseOut], dependencies=[Depends(require_login)])
def list_courses(
    session: SessionDep,
    semester_id: uuid.UUID | None = None,
    teacher_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    filters = {
        Course.semester_id: semester_id,
        Course.teacher_id: teacher_id,
        Course.subject_id: subject_id,
    }
    conditions = [column == value for column, value in filters.items() if value is not None]
    rows, total = page(session, Course, Course.created_at, limit, offset, *conditions)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.post("", response_model=CourseOut, status_code=201)
def create_course(body: CourseIn, response: Response, session: SessionDep, user: Admin):
    check_person(Person.TEACHER, body.teacher_id, user.token)
    if session.get(Subject, body.subject_id) is None:
        raise ApiError(ErrorType.UNKNOWN_SUBJECT, 422, f"No subject with id {body.subject_id}.")
    if session.get(Semester, body.semester_id) is None:
        detail = f"No semester with id {body.semester_id}."
        raise ApiError(ErrorType.UNKNOWN_SEMESTER, 422, detail)

    course = Course(**body.model_dump())
    session.add(course)
    commit(session)  # a second course of the subject in the semester -> 409 course_exists
    response.headers["Location"] = f"/courses/{course.id}"
    return course


@router.get("/{course_id}", response_model=CourseOut, dependencies=[Depends(require_login)])
def read_course(course_id: uuid.UUID, session: SessionDep):
    return get_or_404(session, Course, course_id, "course")


@router.patch("/{course_id}", response_model=CourseOut)
def change_teacher(course_id: uuid.UUID, body: CoursePatch, session: SessionDep, user: Admin):
    """schedule-service keeps a copy of the teacher in each class (decision 032), so the teacher
    may change only while the course has no classes; otherwise the copy would be wrong."""
    check_person(Person.TEACHER, body.teacher_id, user.token)
    if course_has_classes(course_id, user.token):
        detail = "The course has weekly classes; delete them in schedule-service first."
        raise ApiError(ErrorType.COURSE_HAS_CLASSES, 409, detail)

    course = get_or_404(session, Course, course_id, "course")
    course.teacher_id = body.teacher_id
    commit(session)
    session.refresh(course)  # updated_at is set by the database
    return course
