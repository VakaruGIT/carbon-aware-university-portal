"""Small helpers shared by the student and teacher routes."""

import uuid
from collections.abc import Sequence

from psycopg.errors import UniqueViolation
from sqlalchemy import ColumnElement, and_, func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorType
from app.models import Base


def get_or_404[T: Base](session: Session, model: type[T], item_id: uuid.UUID, what: str) -> T:
    item = session.get(model, item_id)
    if item is None:
        raise ApiError(ErrorType.NOT_FOUND, 404, f"No {what} with id {item_id}.")
    return item


def commit(session: Session, what: str, email: str | None = None) -> None:
    """Commit; a duplicate e-mail becomes 409, anything else is raised as it is."""
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", "") or ""
        if isinstance(error.orig, UniqueViolation) and constraint.endswith("_email"):
            detail = f"A {what} with email {email} already exists."
            raise ApiError(ErrorType.EMAIL_TAKEN, 409, detail) from error
        raise


def page[T: Base](
    session: Session, model: type[T], limit: int, offset: int, *conditions: ColumnElement[bool]
) -> tuple[Sequence[T], int]:
    """One page of rows (oldest first) and the total count for the same filter."""
    where = and_(*conditions) if conditions else true()
    total = session.scalar(select(func.count()).select_from(model).where(where))
    rows = session.scalars(
        select(model).where(where).order_by(model.created_at, model.id).limit(limit).offset(offset)
    ).all()
    return rows, total
