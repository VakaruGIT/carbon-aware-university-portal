"""Routes for /holidays (decision 052). Docs: services/schedule-service/README.md -> API."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select

from app.auth import ADMINS, require_login
from app.crud import commit, get_or_404
from app.db import SessionDep
from app.models import Holiday
from app.schemas import HolidayIn, HolidayOut, HolidayPatch, Page, holiday_out, last_day

router = APIRouter(prefix="/holidays", tags=["holidays"])


@router.get("", response_model=Page[HolidayOut], dependencies=[Depends(require_login)])
def list_holidays(
    session: SessionDep,
    # Only the holidays that cover this day (the check-in asks with today, decision 052).
    date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    query = select(Holiday)
    if date is not None:
        query = query.where(Holiday.start_date <= date, Holiday.end_date >= date)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(
        query.order_by(Holiday.start_date, Holiday.id).limit(limit).offset(offset)
    ).all()
    return Page(items=[holiday_out(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=HolidayOut, status_code=201, dependencies=[Depends(ADMINS)])
def create_holiday(body: HolidayIn, response: Response, session: SessionDep):
    row = Holiday(
        name=body.name, start_date=body.start_date, end_date=last_day(body.start_date, body.days)
    )
    session.add(row)
    commit(session)
    session.refresh(row)
    response.headers["Location"] = f"/holidays/{row.id}"
    return holiday_out(row)


@router.patch("/{holiday_id}", response_model=HolidayOut, dependencies=[Depends(ADMINS)])
def change_holiday(holiday_id: uuid.UUID, body: HolidayPatch, session: SessionDep):
    row = get_or_404(session, Holiday, holiday_id, "holiday")
    days = (row.end_date - row.start_date).days + 1
    if body.name is not None:
        row.name = body.name
    start = body.start_date or row.start_date
    row.start_date, row.end_date = start, last_day(start, body.days or days)
    commit(session)
    session.refresh(row)
    return holiday_out(row)


@router.delete("/{holiday_id}", status_code=204, dependencies=[Depends(ADMINS)])
def delete_holiday(holiday_id: uuid.UUID, session: SessionDep):
    session.delete(get_or_404(session, Holiday, holiday_id, "holiday"))
    session.commit()
    return Response(status_code=204)
