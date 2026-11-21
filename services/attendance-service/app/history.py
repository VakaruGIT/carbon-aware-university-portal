"""Attendance history for the AI scan (decision 042): one bulk read, and the import of past
sessions that `make seed` uses. Both admin only. Docs: services/attendance-service/README.md."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock, config
from app.auth import ADMINS, Principal
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.models import CheckIn, ClassSession, RosterEntry
from app.schemas import HistoryIn, HistoryOut, Page, PastSession, RecordOut
from app.sessions import open_condition

router = APIRouter(tags=["history"])
Admin = Annotated[Principal, Depends(ADMINS)]


def utc(moment: datetime) -> datetime:
    """A time without a zone is read as UTC (decision 017)."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


@router.get("/records", response_model=Page[RecordOut])
def list_records(
    session: SessionDep,
    user: Admin,
    from_: Annotated[datetime, Query(alias="from")],
    to: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """One row per roster entry of the finished sessions opened in [from, to), oldest first.
    `to` defaults to now. Present = the student has a check-in for that session."""
    start, end = utc(from_), utc(to) if to else clock.now()
    joined = (
        select(RosterEntry.student_id, ClassSession, CheckIn.checked_at)
        .join(ClassSession, ClassSession.id == RosterEntry.session_id)
        .outerjoin(
            CheckIn,
            and_(
                CheckIn.session_id == RosterEntry.session_id,
                CheckIn.student_id == RosterEntry.student_id,
            ),
        )
        .where(ClassSession.opened_at >= start, ClassSession.opened_at < end)
        # Finished sessions only: during an open one, students who have not checked in yet
        # would look absent.
        .where(~open_condition())
    )
    total = session.scalar(select(func.count()).select_from(joined.subquery()))
    order = (ClassSession.opened_at, RosterEntry.session_id, RosterEntry.student_id)
    rows = session.execute(joined.order_by(*order).limit(limit).offset(offset)).all()
    items = [
        RecordOut(
            session_id=row.id,
            course_id=row.course_id,
            teacher_id=row.teacher_id,
            opened_at=row.opened_at,
            student_id=student_id,
            present=checked_at is not None,
            minutes_late=None
            if checked_at is None
            else round((checked_at - row.opened_at).total_seconds() / 60, 1),
        )
        for student_id, row, checked_at in rows
    ]
    return Page(items=items, total=total, limit=limit, offset=offset)


def check_past(past: PastSession, minutes: int, now: datetime) -> None:
    """The rules a real session follows: over before now, check-ins only of roster students and
    only while it was open, one per student."""
    closes_at = past.opened_at + timedelta(minutes=minutes)
    if closes_at > now:
        raise ApiError(ErrorType.VALIDATION_ERROR, 422, "A past session must be over before now.")
    roster = set(past.roster)
    seen = set()
    for entry in past.check_ins:
        if entry.student_id not in roster:
            raise ApiError(ErrorType.NOT_ON_ROSTER, 422, "A check-in is not on the roster.")
        if entry.student_id in seen:
            detail = "A student checks in at most once per session."
            raise ApiError(ErrorType.ALREADY_CHECKED_IN, 422, detail)
        if not past.opened_at <= entry.checked_at < closes_at:
            detail = "A check-in must be inside its session's open time."
            raise ApiError(ErrorType.VALIDATION_ERROR, 422, detail)
        seen.add(entry.student_id)


def store(session: Session, sessions: list[PastSession], stored: set, minutes: int) -> int:
    """Add the sessions not in `stored`, with roster and check-ins; returns how many."""
    added = 0
    for past in sessions:
        key = (past.class_id, past.opened_at)
        if key in stored:
            continue
        stored.add(key)  # the same session twice in one body counts once
        closes_at = past.opened_at + timedelta(minutes=minutes)
        row = ClassSession(
            class_id=past.class_id,
            course_id=past.course_id,
            teacher_id=past.teacher_id,
            opened_at=past.opened_at,
            closes_at=closes_at,
            closed_at=closes_at,
        )
        session.add(row)
        session.flush()  # gives row.id; a duplicate fails here
        session.add_all(
            RosterEntry(session_id=row.id, student_id=s) for s in dict.fromkeys(past.roster)
        )
        session.flush()  # the check-ins point to the roster
        session.add_all(
            CheckIn(session_id=row.id, student_id=c.student_id, checked_at=c.checked_at)
            for c in past.check_ins
        )
        added += 1
    return added


@router.post("/history", response_model=HistoryOut, status_code=201)
def import_history(body: HistoryIn, session: SessionDep, user: Admin):
    """Store past sessions with their roster and check-ins, in one transaction. A session with
    the same class and start time is skipped, so the seed can run again. Off unless
    ALLOW_HISTORY_IMPORT=true: real check-ins use the QR path only."""
    if not config.history_import():
        detail = "The history import is off (ALLOW_HISTORY_IMPORT); make seed turns it on."
        raise ApiError(ErrorType.HISTORY_IMPORT_OFF, 403, detail)
    minutes, now = config.session_minutes(), clock.now()
    for past in body.sessions:
        check_past(past, minutes, now)

    keys = {(past.class_id, past.opened_at) for past in body.sessions}
    stored = set(
        session.execute(
            select(ClassSession.class_id, ClassSession.opened_at).where(
                tuple_(ClassSession.class_id, ClassSession.opened_at).in_(keys)
            )
        ).all()
    )
    try:
        added = store(session, body.sessions, stored, minutes)
        session.commit()
    except IntegrityError as error:  # another import stored the same session meanwhile
        session.rollback()
        detail = "Another import stored some of these sessions at the same time. Send them again."
        raise ApiError(ErrorType.HISTORY_CONFLICT, 409, detail) from error
    return HistoryOut(added=added, existing=len(body.sessions) - added)
