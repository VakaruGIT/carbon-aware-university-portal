"""Engine and sessions. Connections are made on demand, so the service starts even when
PostgreSQL is down and recovers by itself when it is back (decision 018)."""

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app import config


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        config.database_url(),
        pool_pre_ping=True,  # drop connections that died with a restarted database
        connect_args={"connect_timeout": 5},
    )


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
