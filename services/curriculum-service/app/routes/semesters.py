"""Routes for /semesters (decision 031). Docs: services/curriculum-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import ADMINS, require_login
from app.crud import commit, get_or_404, page
from app.db import SessionDep
from app.models import Semester
from app.schemas import Page, SemesterIn, SemesterOut

router = APIRouter(prefix="/semesters", tags=["semesters"])


@router.get("", response_model=Page[SemesterOut], dependencies=[Depends(require_login)])
def list_semesters(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    rows, total = page(session, Semester, Semester.start_date, limit, offset)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.post("", response_model=SemesterOut, status_code=201, dependencies=[Depends(ADMINS)])
def create_semester(body: SemesterIn, response: Response, session: SessionDep):
    semester = Semester(**body.model_dump())
    session.add(semester)
    commit(session, body.name)
    response.headers["Location"] = f"/semesters/{semester.id}"
    return semester


@router.get("/{semester_id}", response_model=SemesterOut, dependencies=[Depends(require_login)])
def read_semester(semester_id: uuid.UUID, session: SessionDep):
    return get_or_404(session, Semester, semester_id, "semester")
