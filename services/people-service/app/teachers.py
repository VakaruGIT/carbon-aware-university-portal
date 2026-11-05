"""Routes for /teachers (decision 017). Docs: services/people-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import WRITERS, require_login
from app.crud import commit, get_or_404, page
from app.db import SessionDep
from app.models import Teacher
from app.schemas import Page, TeacherIn, TeacherOut, TeacherPatch, teacher_out

router = APIRouter(prefix="/teachers", tags=["teachers"])


@router.get("", response_model=Page[TeacherOut], dependencies=[Depends(require_login)])
def list_teachers(
    session: SessionDep,
    department: str | None = None,
    # Repeat it for several teachers (?id=a&id=b), at most 50 (decision 035).
    id: Annotated[list[uuid.UUID] | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    conditions = [Teacher.department == department] if department is not None else []
    if id:
        conditions.append(Teacher.id.in_(id))
    rows, total = page(session, Teacher, limit, offset, *conditions)
    return Page(items=[teacher_out(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=TeacherOut, status_code=201, dependencies=[Depends(WRITERS)])
def create_teacher(body: TeacherIn, response: Response, session: SessionDep):
    teacher = Teacher(name=body.name, email=body.email, department=body.department)
    session.add(teacher)
    commit(session, "teacher", body.email)
    response.headers["Location"] = f"/teachers/{teacher.id}"
    return teacher_out(teacher)


@router.get("/{teacher_id}", response_model=TeacherOut, dependencies=[Depends(require_login)])
def read_teacher(teacher_id: uuid.UUID, session: SessionDep):
    return teacher_out(get_or_404(session, Teacher, teacher_id, "teacher"))


@router.patch("/{teacher_id}", response_model=TeacherOut, dependencies=[Depends(WRITERS)])
def change_teacher(teacher_id: uuid.UUID, body: TeacherPatch, session: SessionDep):
    teacher = get_or_404(session, Teacher, teacher_id, "teacher")
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(teacher, field, value)
    commit(session, "teacher", changes.get("email"))
    session.refresh(teacher)  # updated_at is set by the database
    return teacher_out(teacher)


@router.delete("/{teacher_id}", status_code=204, dependencies=[Depends(WRITERS)])
def delete_teacher(teacher_id: uuid.UUID, session: SessionDep):
    session.delete(get_or_404(session, Teacher, teacher_id, "teacher"))
    session.commit()
    return Response(status_code=204)
