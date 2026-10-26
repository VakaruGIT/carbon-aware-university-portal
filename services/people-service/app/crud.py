"""Small helpers shared by the student and teacher routes."""

import uuid

from psycopg.errors import UniqueViolation
from sqlalchemy import and_, func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ApiError


def get_or_404(session: Session, model, item_id: uuid.UUID, what: str):
    item = session.get(model, item_id)
    if item is None:
        raise ApiError("not_found", 404, f"No {what} with id {item_id}.")
    return item


def commit(session: Session, what: str, email: str | None = None) -> None:
    """Commit; a duplicate e-mail becomes 409, anything else is raised as it is."""
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", "") or ""
        if isinstance(error.orig, UniqueViolation) and constraint.endswith("_email"):
            raise ApiError(
                "email_taken", 409, f"A {what} with email {email} already exists."
            ) from error
        raise


def page(session: Session, model, limit: int, offset: int, *conditions):
    """One page of rows (oldest first) and the total count for the same filter."""
    where = and_(*conditions) if conditions else true()
    total = session.scalar(select(func.count()).select_from(model).where(where))
    rows = session.scalars(
        select(model).where(where).order_by(model.created_at, model.id).limit(limit).offset(offset)
    ).all()
    return rows, total
