"""Routes for /students (decision 017). Docs: services/people-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import WRITERS, require_login
from app.crud import commit, get_or_404, page
from app.db import SessionDep
from app.models import Student
from app.schemas import Page, StudentIn, StudentOut, StudentPatch, student_out

router = APIRouter(prefix="/students", tags=["students"])


@router.get("", response_model=Page[StudentOut], dependencies=[Depends(require_login)])
def list_students(
    session: SessionDep,
    group: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    conditions = [Student.group_name == group] if group is not None else []
    rows, total = page(session, Student, limit, offset, *conditions)
    return Page(items=[student_out(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=StudentOut, status_code=201, dependencies=[Depends(WRITERS)])
def create_student(body: StudentIn, response: Response, session: SessionDep):
    student = Student(name=body.name, email=body.email, group_name=body.group)
    session.add(student)
    commit(session, "student", body.email)
    response.headers["Location"] = f"/students/{student.id}"
    return student_out(student)


@router.get("/{student_id}", response_model=StudentOut, dependencies=[Depends(require_login)])
def read_student(student_id: uuid.UUID, session: SessionDep):
    return student_out(get_or_404(session, Student, student_id, "student"))


@router.patch("/{student_id}", response_model=StudentOut, dependencies=[Depends(WRITERS)])
def change_student(student_id: uuid.UUID, body: StudentPatch, session: SessionDep):
    student = get_or_404(session, Student, student_id, "student")
    changes = body.model_dump(exclude_unset=True)
    if "group" in changes:
        changes["group_name"] = changes.pop("group")
    for field, value in changes.items():
        setattr(student, field, value)
    commit(session, "student", changes.get("email"))
    session.refresh(student)  # updated_at is set by the database
    return student_out(student)


@router.delete("/{student_id}", status_code=204, dependencies=[Depends(WRITERS)])
def delete_student(student_id: uuid.UUID, session: SessionDep):
    session.delete(get_or_404(session, Student, student_id, "student"))
    session.commit()
    return Response(status_code=204)
