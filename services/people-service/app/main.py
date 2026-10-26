"""people-service HTTP API. Docs: services/people-service/README.md."""

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from app import errors, students, teachers
from app.db import SessionDep
from app.errors import ApiError
from app.metrics import REQUESTS, UP

app = FastAPI(title="people-service")
errors.install(app)
app.include_router(students.router)
app.include_router(teachers.router)


@app.middleware("http")
async def count_requests(request: Request, call_next):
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
        raise ApiError("service_unavailable", 503, "The database is not reachable.") from None
    UP.set(1)
    return {"status": "ready"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
