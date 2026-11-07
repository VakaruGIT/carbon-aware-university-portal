"""Small helpers shared by the session and check-in routes."""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, func, select, true
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorType
from app.models import Base


def get_or_404[T: Base](session: Session, model: type[T], item_id: uuid.UUID, what: str) -> T:
    item = session.get(model, item_id)
    if item is None:
        raise ApiError(ErrorType.NOT_FOUND, 404, f"No {what} with id {item_id}.")
    return item


def page[T: Base](
    session: Session,
    model: type[T],
    order: Any,
    limit: int,
    offset: int,
    *conditions: ColumnElement[bool],
) -> tuple[Sequence[T], int]:
    """One page of rows in `order` (then by id) and the total count for the same filter."""
    where = and_(*conditions) if conditions else true()
    total = session.scalar(select(func.count()).select_from(model).where(where))
    tie = getattr(model, "id", None)  # the roster has no id: its key is (session, student)
    order_by = (order,) if tie is None else (order, tie)
    query: Select = select(model).where(where).order_by(*order_by).limit(limit).offset(offset)
    return session.scalars(query).all(), total
