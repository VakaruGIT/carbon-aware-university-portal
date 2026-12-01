"""anomaly-service HTTP API and the scan loop (decisions 042, 048).
Docs: services/anomaly-service/README.md."""

import logging
import os
import threading
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select, text
from starlette.middleware.base import RequestResponseEndpoint

from app import clients, errors, scan, tracing
from app.auth import ADMINS, TEACHERS, Principal, Role
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.metrics import REQUESTS, SCAN_FAILURES, UP
from app.models import Flag, Run
from app.schemas import Page, RunOut, WarningOut
from app.window import Trigger

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

Teacher = Annotated[Principal, Depends(TEACHERS)]
Admin = Annotated[Principal, Depends(ADMINS)]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start the scan loop; LOOP=off (tests) leaves it out."""
    stop = threading.Event()
    if os.getenv("LOOP", "on") != "off":
        threading.Thread(target=scan.run_forever, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="anomaly-service", lifespan=lifespan)
tracing.setup(app, "anomaly-service")  # decision 049
errors.install(app)


@app.middleware("http")
async def count_requests(request: Request, call_next: RequestResponseEndpoint) -> Response:
    def count(status: int) -> None:
        route = request.scope.get("route")
        REQUESTS.labels(
            method=request.method, route=route.path if route else "other", status=str(status)
        ).inc()

    try:
        response = await call_next(request)
    except Exception:
        count(500)
        raise
    count(response.status_code)
    return response


def latest_run_id(session: SessionDep) -> uuid.UUID | None:
    return session.scalar(select(Run.id).order_by(Run.started_at.desc(), Run.id).limit(1))


@app.get("/warnings", response_model=Page[WarningOut])
def list_warnings(
    session: SessionDep,
    user: Teacher,
    course_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[WarningOut]:
    """The warnings of the latest scan, strangest first. A teacher sees only their own courses
    (the teacher copied from attendance), an admin all."""
    run_id = latest_run_id(session)
    if run_id is None:
        return Page(items=[], total=0, limit=limit, offset=offset)
    conditions = [Flag.run_id == run_id]
    if user.role == Role.TEACHER:
        conditions.append(Flag.teacher_id == user.person_id)  # no person_id: matches nothing
    if course_id is not None:
        conditions.append(Flag.course_id == course_id)
    total = session.scalar(select(func.count()).select_from(Flag).where(*conditions))
    rows = session.scalars(
        select(Flag).where(*conditions).order_by(Flag.score, Flag.id).limit(limit).offset(offset)
    ).all()
    return Page(items=rows, total=total, limit=limit, offset=offset)


@app.get("/runs", response_model=Page[RunOut])
def list_runs(
    session: SessionDep,
    user: Admin,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[RunOut]:
    """Past scans, newest first: when, where the grid was greenest, why, how much was found."""
    total = session.scalar(select(func.count()).select_from(Run))
    rows = session.scalars(
        select(Run).order_by(Run.started_at.desc(), Run.id).limit(limit).offset(offset)
    ).all()
    return Page(items=rows, total=total, limit=limit, offset=offset)


@app.post("/runs", response_model=RunOut, status_code=201)
def start_run(user: Admin) -> Run:
    """Scan now, whatever the clock and the grid (demo). Counts for no automatic rule (048)."""
    region, carbon = clients.best_region()
    try:
        return scan.run_scan(Trigger.MANUAL, region, carbon)
    except scan.ScanBusy:
        raise ApiError(ErrorType.SCAN_RUNNING, 409, "A scan is running. Try again soon.") from None
    except clients.ServiceError as error:
        SCAN_FAILURES.inc()
        detail = "Attendance could not be read; nothing was stored."
        raise ApiError(ErrorType.SERVICE_UNAVAILABLE, 503, detail) from error


@app.get("/health")
def health() -> dict:
    """The process is alive. Does not look at the database: an outage must not restart pods."""
    return {"status": "ok"}


@app.get("/ready")
def ready(session: SessionDep) -> dict:
    """The database answers. Kubernetes stops sending traffic otherwise."""
    try:
        session.execute(text("select 1"))
    except Exception:
        UP.set(0)
        raise ApiError(
            ErrorType.SERVICE_UNAVAILABLE, 503, "The database is not reachable."
        ) from None
    UP.set(1)
    return {"status": "ready"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
