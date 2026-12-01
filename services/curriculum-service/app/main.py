"""curriculum-service HTTP API. Docs: services/curriculum-service/README.md."""

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from starlette.middleware.base import RequestResponseEndpoint

from app import errors, tracing
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.metrics import REQUESTS, UP
from app.routes import (
    course_enrolments,
    courses,
    programme_enrolments,
    programmes,
    semesters,
    students,
    subjects,
)

app = FastAPI(title="curriculum-service")
tracing.setup(app, "curriculum-service")  # decision 049
errors.install(app)
app.include_router(programmes.router)
app.include_router(subjects.router)
app.include_router(semesters.router)
app.include_router(courses.router)
app.include_router(programme_enrolments.router)
app.include_router(course_enrolments.router)
app.include_router(students.router)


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
        count(500)  # the 500 body is built by errors.py; here we only count it
        raise
    count(response.status_code)
    return response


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
