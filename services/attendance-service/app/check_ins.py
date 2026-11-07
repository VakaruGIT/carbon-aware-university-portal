"""Routes for /check-ins (decision 038): a student checks in with the code on the teacher's
screen. Needs only the token, the code and this service's database: no other service.
Docs: services/attendance-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import codes
from app.auth import Principal, Role, own_student_filter, require_login
from app.crud import page
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.metrics import CHECK_INS, CheckInResult
from app.models import CheckIn, ClassSession, RosterEntry
from app.schemas import CheckInIn, CheckInOut, Page
from app.sessions import is_open

router = APIRouter(prefix="/check-ins", tags=["check-ins"])
Reader = Annotated[Principal, Depends(require_login)]

RESULTS = {
    ErrorType.FORBIDDEN: CheckInResult.FORBIDDEN,
    ErrorType.INVALID_CODE: CheckInResult.INVALID_CODE,
    ErrorType.SESSION_CLOSED: CheckInResult.SESSION_CLOSED,
    ErrorType.NOT_ON_ROSTER: CheckInResult.NOT_ON_ROSTER,
    ErrorType.ALREADY_CHECKED_IN: CheckInResult.ALREADY_CHECKED_IN,
}


def not_on_roster() -> ApiError:
    detail = "You are not on the roster of this session (not enrolled when it opened)."
    return ApiError(ErrorType.NOT_ON_ROSTER, 403, detail)


def check_in(code: str, session: SessionDep, user: Principal) -> CheckIn:
    """The rules of decision 038, in order; the code is checked before the database is read."""
    if user.role != Role.STUDENT or user.person_id is None:
        raise ApiError(ErrorType.FORBIDDEN, 403, "Only a student account can check in.")
    session_id = codes.verify(code)
    if session_id is None:
        raise ApiError(ErrorType.INVALID_CODE, 422, "The code is not valid. Scan it again.")
    row = session.get(ClassSession, session_id)
    if row is None:  # a valid signature for a session that is gone
        raise ApiError(ErrorType.INVALID_CODE, 422, "The code is not valid. Scan it again.")
    if not is_open(row):
        raise ApiError(ErrorType.SESSION_CLOSED, 409, "This session is closed.")
    on_roster = session.scalar(
        select(RosterEntry.student_id).where(
            RosterEntry.session_id == row.id, RosterEntry.student_id == user.person_id
        )
    )
    if on_roster is None:
        raise not_on_roster()

    entry = CheckIn(session_id=row.id, student_id=user.person_id)
    session.add(entry)
    try:
        session.commit()
    except IntegrityError as error:  # the database rules, also for two requests at once
        session.rollback()
        if isinstance(error.orig, UniqueViolation):
            detail = "You are already checked in to this session."
            raise ApiError(ErrorType.ALREADY_CHECKED_IN, 409, detail) from error
        if isinstance(error.orig, ForeignKeyViolation):
            raise not_on_roster() from error
        raise
    session.refresh(entry)  # checked_at is set by the database
    return entry


@router.post("", response_model=CheckInOut, status_code=201)
def create_check_in(body: CheckInIn, response: Response, session: SessionDep, user: Reader):
    try:
        entry = check_in(body.code, session, user)
    except ApiError as error:
        if error.type in RESULTS:
            CHECK_INS.labels(result=RESULTS[error.type]).inc()
        raise
    CHECK_INS.labels(result=CheckInResult.OK).inc()
    response.headers["Location"] = f"/check-ins/{entry.id}"
    return entry


@router.get("", response_model=Page[CheckInOut])
def list_check_ins(
    session: SessionDep,
    user: Reader,
    session_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """A student sees only their own check-ins (decision 036), a teacher only those of their own
    sessions (decision 041), an admin all. Lists are narrowed, never refused."""
    filters = {CheckIn.session_id: session_id, CheckIn.student_id: student_id}
    conditions = [column == value for column, value in filters.items() if value is not None]
    if (own := own_student_filter(user)) is not None:
        conditions.append(CheckIn.student_id.in_(own))
    if user.role == Role.TEACHER:
        taught = select(ClassSession.id).where(ClassSession.teacher_id == user.person_id)
        conditions.append(CheckIn.session_id.in_(taught))  # no person_id: matches nothing
    order = CheckIn.checked_at.desc()
    rows, total = page(session, CheckIn, order, limit, offset, *conditions)
    return Page(items=rows, total=total, limit=limit, offset=offset)
