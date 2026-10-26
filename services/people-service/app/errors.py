"""Error responses: application/problem+json, a small subset of RFC 9457 (decision 017).
No SQL, driver text or stack trace ever reaches a response."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("people-service")

TITLES = {
    "not_found": "Not found",
    "method_not_allowed": "Method not allowed",
    "malformed_request": "Malformed request",
    "validation_error": "Invalid request",
    "email_taken": "Email already used",
    "service_unavailable": "Service unavailable",
    "internal_error": "Internal error",
}


class ApiError(Exception):
    """Raise in a route to answer with a problem+json body."""

    def __init__(self, type: str, status: int, detail: str, errors: list[dict] | None = None):
        self.type, self.status, self.detail, self.errors = type, status, detail, errors


def problem(error: ApiError) -> JSONResponse:
    body = {
        "type": error.type,
        "title": TITLES.get(error.type, error.type),
        "status": error.status,
        "detail": error.detail,
    }
    if error.errors:
        body["errors"] = error.errors
    return JSONResponse(body, status_code=error.status, media_type="application/problem+json")


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, error: ApiError):
        return problem(error)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        if any(item["type"] == "json_invalid" for item in error.errors()):
            return problem(
                ApiError("malformed_request", 400, "The request body is not valid JSON.")
            )
        fields = [
            {
                "field": ".".join(str(part) for part in item["loc"][1:]),  # drop "body" / "query"
                "message": item["msg"],
            }
            for item in error.errors()
        ]
        return problem(ApiError("validation_error", 422, "One or more fields are invalid.", fields))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException):
        kind = {404: "not_found", 405: "method_not_allowed"}.get(error.status_code, "http_error")
        detail = "No such route." if error.status_code == 404 else str(error.detail)
        return problem(ApiError(kind, error.status_code, detail))

    @app.exception_handler(OperationalError)
    @app.exception_handler(InterfaceError)
    async def database_down(request: Request, error: Exception):
        log.warning("database not reachable: %s", error.__class__.__name__)
        return problem(ApiError("service_unavailable", 503, "The database is not reachable."))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception):
        log.exception("unexpected error")  # the cause goes to the log, not to the client
        return problem(ApiError("internal_error", 500, "Something went wrong."))
