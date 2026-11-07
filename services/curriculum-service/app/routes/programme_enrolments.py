"""Routes for /programme-enrolments (decision 031): the programme and current semester number of
each student, one per student. Docs: services/curriculum-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import ADMINS, Principal, check_own_student, own_student_filter, require_login
from app.clients import Person, check_person
from app.crud import check_semester_number, commit, get_or_404, page, programme_or_422
from app.db import SessionDep
from app.models import ProgrammeEnrolment
from app.schemas import (
    Page,
    ProgrammeEnrolmentIn,
    ProgrammeEnrolmentOut,
    ProgrammeEnrolmentPatch,
)

router = APIRouter(prefix="/programme-enrolments", tags=["programme enrolments"])
Admin = Annotated[Principal, Depends(ADMINS)]
Reader = Annotated[Principal, Depends(require_login)]


@router.get("", response_model=Page[ProgrammeEnrolmentOut])
def list_programme_enrolments(
    session: SessionDep,
    user: Reader,
    programme_id: uuid.UUID | None = None,
    semester_number: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    filters = {
        ProgrammeEnrolment.programme_id: programme_id,
        ProgrammeEnrolment.semester_number: semester_number,
    }
    conditions = [column == value for column, value in filters.items() if value is not None]
    if (own := own_student_filter(user)) is not None:  # a student sees only their row (036)
        conditions.append(ProgrammeEnrolment.student_id.in_(own))
    order = ProgrammeEnrolment.created_at
    rows, total = page(session, ProgrammeEnrolment, order, limit, offset, *conditions)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.post("", response_model=ProgrammeEnrolmentOut, status_code=201)
def create_programme_enrolment(
    body: ProgrammeEnrolmentIn, response: Response, session: SessionDep, user: Admin
):
    check_person(Person.STUDENT, body.student_id, user.token)  # before the database is touched
    check_semester_number(programme_or_422(session, body.programme_id), body.semester_number)

    enrolment = ProgrammeEnrolment(**body.model_dump())
    session.add(enrolment)
    commit(session, str(body.student_id))  # a second one for the student -> 409
    response.headers["Location"] = f"/programme-enrolments/{enrolment.student_id}"
    return enrolment


@router.get("/{student_id}", response_model=ProgrammeEnrolmentOut)
def read_programme_enrolment(student_id: uuid.UUID, session: SessionDep, user: Reader):
    check_own_student(user, student_id)  # before the database: same 403 for unknown ids (036)
    return get_or_404(session, ProgrammeEnrolment, student_id, "programme enrolment for student")


@router.patch("/{student_id}", response_model=ProgrammeEnrolmentOut, dependencies=[Depends(ADMINS)])
def change_programme_enrolment(
    student_id: uuid.UUID, body: ProgrammeEnrolmentPatch, session: SessionDep
):
    """No people-service call: the student was checked when the enrolment was created.
    Course enrolments made before the change stay (not yet: moving them)."""
    enrolment = get_or_404(
        session, ProgrammeEnrolment, student_id, "programme enrolment for student"
    )
    programme_id = body.programme_id or enrolment.programme_id
    semester_number = body.semester_number or enrolment.semester_number
    check_semester_number(programme_or_422(session, programme_id), semester_number)

    enrolment.programme_id, enrolment.semester_number = programme_id, semester_number
    commit(session)
    session.refresh(enrolment)  # updated_at is set by the database
    return enrolment
