"""Routes for /sessions (decision 038): a teacher opens a sitting of a class, shows the rotating
code and sees who checked in. Docs: services/attendance-service/README.md -> API."""

import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select

from app import clients, clock, codes, config
from app.auth import TEACHERS, Principal, Role
from app.crud import get_or_404, page
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.metrics import SESSIONS_OPENED
from app.models import CheckIn, ClassSession, RosterEntry
from app.schemas import CheckInOut, CodeOut, Page, RosterOut, SessionIn, SessionOut

router = APIRouter(prefix="/sessions", tags=["sessions"])
Teacher = Annotated[Principal, Depends(TEACHERS)]


def is_open(row: ClassSession) -> bool:
    return row.closed_at is None and clock.now() < row.closes_at


def open_condition():
    return (ClassSession.closed_at.is_(None)) & (ClassSession.closes_at > clock.now())


def check_teaches(user: Principal, teacher_id: uuid.UUID) -> None:
    """A teacher acts only on their own classes and sessions; an admin on any."""
    if user.role == Role.TEACHER and user.person_id != teacher_id:
        raise ApiError(ErrorType.FORBIDDEN, 403, "You do not teach this class.")


def own_session(session: SessionDep, session_id: uuid.UUID, user: Principal) -> ClassSession:
    row = get_or_404(session, ClassSession, session_id, "session")
    check_teaches(user, row.teacher_id)
    return row


def counts(session: SessionDep, model, column, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Rows per session for a whole page, in one grouped query."""
    query = select(column, func.count()).where(column.in_(ids)).group_by(column)
    return {session_id: count for session_id, count in session.execute(query)}


def sessions_out(session: SessionDep, rows: list[ClassSession]) -> list[SessionOut]:
    ids = [row.id for row in rows]
    roster = counts(session, RosterEntry, RosterEntry.session_id, ids)
    present = counts(session, CheckIn, CheckIn.session_id, ids)
    return [
        SessionOut(
            id=row.id,
            class_id=row.class_id,
            course_id=row.course_id,
            teacher_id=row.teacher_id,
            opened_at=row.opened_at,
            closes_at=row.closes_at,
            closed_at=row.closed_at,
            roster_size=roster.get(row.id, 0),
            check_in_count=present.get(row.id, 0),
        )
        for row in rows
    ]


def session_out(session: SessionDep, row: ClassSession) -> SessionOut:
    return sessions_out(session, [row])[0]


@router.post("", response_model=SessionOut, status_code=201)
def open_session(body: SessionIn, response: Response, session: SessionDep, user: Teacher):
    """Read the class, check the caller teaches it and that today is no holiday, copy the roster,
    then store everything in one transaction. Any failure before the commit stores nothing."""
    info = clients.get_class(body.class_id, user.token)
    check_teaches(user, info.teacher_id)
    # The UTC date: classes run 08:00-18:00, when it is the campus date too (decision 052).
    today = clock.now().date()
    if (holiday := clients.holiday_on(today, user.token)) is not None:
        detail = f"{today.isoformat()} is a holiday ({holiday}): no check-in today."
        raise ApiError(ErrorType.HOLIDAY, 409, detail)
    roster = clients.get_roster(info.course_id, user.token)

    # One open session per class: a lock per class, so two opens at once cannot both pass.
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(info.id), 0))))
    already = session.scalar(
        select(ClassSession.id).where(ClassSession.class_id == info.id, open_condition())
    )
    if already is not None:
        detail = f"Class {info.id} already has the open session {already}."
        raise ApiError(ErrorType.SESSION_ALREADY_OPEN, 409, detail)

    opened_at = clock.now()
    row = ClassSession(
        class_id=info.id,
        course_id=info.course_id,
        teacher_id=info.teacher_id,
        opened_at=opened_at,
        closes_at=opened_at + timedelta(minutes=config.session_minutes()),
    )
    session.add(row)
    session.flush()  # gives row.id for the roster
    session.add_all(RosterEntry(session_id=row.id, student_id=student) for student in roster)
    session.commit()
    SESSIONS_OPENED.inc()
    response.headers["Location"] = f"/sessions/{row.id}"
    return session_out(session, row)


@router.get("", response_model=Page[SessionOut])
def list_sessions(
    session: SessionDep,
    user: Teacher,
    class_id: uuid.UUID | None = None,
    open: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """A teacher sees their own sessions, an admin all; newest first."""
    conditions = []
    if user.role == Role.TEACHER:
        conditions.append(ClassSession.teacher_id == user.person_id)  # None matches nothing
    if class_id is not None:
        conditions.append(ClassSession.class_id == class_id)
    if open is True:
        conditions.append(open_condition())
    elif open is False:
        conditions.append(or_(ClassSession.closed_at.is_not(None), ~open_condition()))
    order = ClassSession.opened_at.desc()
    rows, total = page(session, ClassSession, order, limit, offset, *conditions)
    items = sessions_out(session, list(rows))
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{session_id}", response_model=SessionOut)
def read_session(session_id: uuid.UUID, session: SessionDep, user: Teacher):
    return session_out(session, own_session(session, session_id, user))


@router.get("/{session_id}/code", response_model=CodeOut)
def current_code(session_id: uuid.UUID, session: SessionDep, user: Teacher):
    row = own_session(session, session_id, user)
    if not is_open(row):
        raise ApiError(ErrorType.SESSION_CLOSED, 409, f"Session {row.id} is closed.")
    code, expires_in = codes.current(row.id)
    return CodeOut(code=code, expires_in=expires_in)


@router.post("/{session_id}/close", response_model=SessionOut)
def close_session(session_id: uuid.UUID, session: SessionDep, user: Teacher):
    """Close now. Closing a closed or expired session changes nothing (safe to repeat)."""
    row = own_session(session, session_id, user)
    if row.closed_at is None:
        row.closed_at = min(clock.now(), row.closes_at)
        session.commit()
    return session_out(session, row)


@router.get("/{session_id}/check-ins", response_model=Page[CheckInOut])
def session_check_ins(
    session_id: uuid.UUID,
    session: SessionDep,
    user: Teacher,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    own_session(session, session_id, user)
    condition = CheckIn.session_id == session_id
    rows, total = page(session, CheckIn, CheckIn.checked_at, limit, offset, condition)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.get("/{session_id}/roster", response_model=Page[RosterOut])
def session_roster(
    session_id: uuid.UUID,
    session: SessionDep,
    user: Teacher,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """The students copied at open: the list check-ins are checked against (decision 041)."""
    own_session(session, session_id, user)
    condition = RosterEntry.session_id == session_id
    rows, total = page(session, RosterEntry, RosterEntry.student_id, limit, offset, condition)
    return Page(items=rows, total=total, limit=limit, offset=offset)
