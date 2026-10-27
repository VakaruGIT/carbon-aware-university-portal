"""Small helpers shared by the room and class routes."""

import uuid
from collections.abc import Sequence

from psycopg.errors import CheckViolation, ForeignKeyViolation, UniqueViolation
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


def commit(session: Session, on_foreign_key: ApiError | None = None) -> None:
    """Commit; a duplicate room name becomes 409, a failed CHECK (capacity, times) becomes 422
    and a foreign-key failure becomes `on_foreign_key`. Anything else is raised as it is."""
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", "") or ""
        if isinstance(error.orig, UniqueViolation) and constraint == "uq_rooms_name":
            detail = "A room with this name already exists."
            raise ApiError(ErrorType.ROOM_NAME_TAKEN, 409, detail) from error
        if isinstance(error.orig, CheckViolation):
            detail = "One or more fields are invalid."
            raise ApiError(ErrorType.VALIDATION_ERROR, 422, detail) from error
        if isinstance(error.orig, ForeignKeyViolation) and on_foreign_key is not None:
            raise on_foreign_key from error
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
