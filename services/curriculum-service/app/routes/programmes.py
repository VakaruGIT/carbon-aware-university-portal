"""Routes for /programmes (decision 031). Docs: services/curriculum-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import ADMINS, require_login
from app.crud import commit, get_or_404, page
from app.db import SessionDep
from app.models import Degree, Programme
from app.schemas import Page, ProgrammeIn, ProgrammeOut

router = APIRouter(prefix="/programmes", tags=["programmes"])


@router.get("", response_model=Page[ProgrammeOut], dependencies=[Depends(require_login)])
def list_programmes(
    session: SessionDep,
    degree: Degree | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    conditions = [Programme.degree == degree] if degree is not None else []
    rows, total = page(session, Programme, Programme.code, limit, offset, *conditions)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.post("", response_model=ProgrammeOut, status_code=201, dependencies=[Depends(ADMINS)])
def create_programme(body: ProgrammeIn, response: Response, session: SessionDep):
    programme = Programme(**body.model_dump())
    session.add(programme)
    commit(session, body.code)
    response.headers["Location"] = f"/programmes/{programme.id}"
    return programme


@router.get("/{programme_id}", response_model=ProgrammeOut, dependencies=[Depends(require_login)])
def read_programme(programme_id: uuid.UUID, session: SessionDep):
    return get_or_404(session, Programme, programme_id, "programme")
