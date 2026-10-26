"""Admin routes for /users (decisions 017 and 019). Docs: README.md -> API."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from psycopg.errors import UniqueViolation
from pydantic import AfterValidator, BaseModel, EmailStr, Field, model_validator
from sqlalchemy import delete, func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import passwords
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.models import RefreshToken, Role, User
from app.routes import current_claims

# Stored in lower case: Ana@x.org and ana@x.org are the same mailbox.
Email = Annotated[EmailStr, AfterValidator(str.lower)]
Password = Annotated[str, Field(min_length=10, max_length=1024)]


class UserIn(BaseModel):
    email: Email
    password: Password
    role: Role
    person_id: uuid.UUID | None = None


class UserPatch(BaseModel):
    """Send only what changes. person_id may be null (unlink); the others may not."""

    email: Email | None = None
    password: Password | None = None
    role: Role | None = None
    person_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def sent_fields_are_not_null(self):
        for field in self.model_fields_set - {"person_id"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class UserOut(BaseModel):
    """Never contains the password hash."""

    id: uuid.UUID
    email: str
    role: Role
    person_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class Page(BaseModel):
    items: list[UserOut]
    total: int
    limit: int
    offset: int


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        role=Role(user.role),
        person_id=user.person_id,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def require_admin(claims: Annotated[dict, Depends(current_claims)], session: SessionDep) -> User:
    """The caller, if they are an admin **now**. The role is read from the database, not
    the token: a demoted admin loses these routes at once, not 15 minutes later."""
    caller = session.get(User, uuid.UUID(claims["sub"]))
    if caller is None or caller.role != Role.ADMIN:
        raise ApiError(ErrorType.FORBIDDEN, 403, "Only an admin can manage users.")
    return caller


router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(require_admin)])


def get_or_404(session: Session, user_id: uuid.UUID) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise ApiError(ErrorType.NOT_FOUND, 404, f"No user with id {user_id}.")
    return user


def commit(session: Session, email: str | None) -> None:
    """Commit; a duplicate e-mail becomes 409, anything else is raised as it is."""
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", "") or ""
        if isinstance(error.orig, UniqueViolation) and constraint == "uq_users_email":
            detail = f"A user with email {email} already exists."
            raise ApiError(ErrorType.EMAIL_TAKEN, 409, detail) from error
        raise


def keep_one_admin(session: Session, user: User) -> None:
    """409 if `user` is the last admin: nobody could manage users any more.
    The admin rows are locked, so two requests cannot remove the last two admins at once."""
    admins = session.scalars(select(User.id).where(User.role == Role.ADMIN).with_for_update())
    if user.role == Role.ADMIN and set(admins) == {user.id}:
        raise ApiError(ErrorType.LAST_ADMIN, 409, "The last admin cannot be removed or demoted.")


def log_out_everywhere(session: Session, user: User) -> None:
    session.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))


@router.get("", response_model=Page)
def list_users(
    session: SessionDep,
    role: Role | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    where = User.role == role if role is not None else true()
    total = session.scalar(select(func.count()).select_from(User).where(where))
    rows = session.scalars(
        select(User).where(where).order_by(User.created_at, User.id).limit(limit).offset(offset)
    ).all()
    return Page(items=[user_out(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserIn, response: Response, session: SessionDep):
    user = User(
        email=body.email,
        password_hash=passwords.hash_password(body.password),
        role=body.role,
        person_id=body.person_id,
    )
    session.add(user)
    commit(session, body.email)
    response.headers["Location"] = f"/users/{user.id}"
    return user_out(user)


@router.get("/{user_id}", response_model=UserOut)
def read_user(user_id: uuid.UUID, session: SessionDep):
    return user_out(get_or_404(session, user_id))


@router.patch("/{user_id}", response_model=UserOut)
def change_user(user_id: uuid.UUID, body: UserPatch, session: SessionDep):
    user = get_or_404(session, user_id)
    changes = body.model_dump(exclude_unset=True)
    if "role" in changes and changes["role"] != Role.ADMIN:
        keep_one_admin(session, user)
    if "password" in changes:
        user.password_hash = passwords.hash_password(changes.pop("password"))
    for field, value in changes.items():
        setattr(user, field, value)
    # New password or new role: old sessions end, the next login gets a fresh token.
    if {"password", "role"} & body.model_fields_set:
        log_out_everywhere(session, user)
    commit(session, changes.get("email"))
    session.refresh(user)  # updated_at is set by the database
    return user_out(user)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: uuid.UUID, session: SessionDep):
    user = get_or_404(session, user_id)
    keep_one_admin(session, user)
    session.delete(user)  # refresh tokens go with it (ON DELETE CASCADE)
    session.commit()
    return Response(status_code=204)
