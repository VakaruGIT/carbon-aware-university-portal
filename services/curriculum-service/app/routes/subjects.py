"""Routes for /subjects (decision 031). Docs: services/curriculum-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import ADMINS, require_login
from app.crud import check_semester_number, commit, get_or_404, page, programme_or_422
from app.db import SessionDep
from app.models import Subject
from app.schemas import Page, SubjectIn, SubjectOut

router = APIRouter(prefix="/subjects", tags=["subjects"])


@router.get("", response_model=Page[SubjectOut], dependencies=[Depends(require_login)])
def list_subjects(
    session: SessionDep,
    programme_id: uuid.UUID | None = None,
    semester_number: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    conditions = []
    if programme_id is not None:
        conditions.append(Subject.programme_id == programme_id)
    if semester_number is not None:
        conditions.append(Subject.semester_number == semester_number)
    rows, total = page(session, Subject, Subject.code, limit, offset, *conditions)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.post("", response_model=SubjectOut, status_code=201, dependencies=[Depends(ADMINS)])
def create_subject(body: SubjectIn, response: Response, session: SessionDep):
    check_semester_number(programme_or_422(session, body.programme_id), body.semester_number)

    subject = Subject(**body.model_dump())
    session.add(subject)
    commit(session, body.code)
    response.headers["Location"] = f"/subjects/{subject.id}"
    return subject


@router.get("/{subject_id}", response_model=SubjectOut, dependencies=[Depends(require_login)])
def read_subject(subject_id: uuid.UUID, session: SessionDep):
    return get_or_404(session, Subject, subject_id, "subject")
