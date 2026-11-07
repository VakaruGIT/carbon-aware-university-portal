"""Routes for /students (decision 017). Docs: services/people-service/README.md -> API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth import WRITERS, Principal, check_own_student, own_student_filter, require_login
from app.crud import commit, get_or_404, page
from app.db import SessionDep
from app.models import Student
from app.schemas import Page, StudentIn, StudentOut, StudentPatch, student_out

router = APIRouter(prefix="/students", tags=["students"])
Reader = Annotated[Principal, Depends(require_login)]


@router.get("", response_model=Page[StudentOut])
def list_students(
    session: SessionDep,
    user: Reader,
    group: str | None = None,
    # Repeat it for several students (?id=a&id=b), at most 50 (decision 041).
    id: Annotated[list[uuid.UUID] | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    conditions = [Student.group_name == group] if group is not None else []
    if id:
        conditions.append(Student.id.in_(id))
    if (own := own_student_filter(user)) is not None:  # a student sees only their row (036)
        conditions.append(Student.id.in_(own))
    rows, total = page(session, Student, limit, offset, *conditions)
    return Page(items=[student_out(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=StudentOut, status_code=201, dependencies=[Depends(WRITERS)])
def create_student(body: StudentIn, response: Response, session: SessionDep):
    student = Student(name=body.name, email=body.email, group_name=body.group)
    session.add(student)
    commit(session, "student", body.email)
    response.headers["Location"] = f"/students/{student.id}"
    return student_out(student)


@router.get("/{student_id}", response_model=StudentOut)
def read_student(student_id: uuid.UUID, session: SessionDep, user: Reader):
    check_own_student(user, student_id)  # before the database: same 403 for unknown ids (036)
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
