"""Error responses: application/problem+json, a small subset of RFC 9457 (decision 017).
No SQL, driver text or stack trace ever reaches a response."""

import logging
from enum import StrEnum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("schedule-service")


class ErrorType(StrEnum):
    """The machine-readable `type` of an error body; UIs branch on it, never on the text."""

    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    MALFORMED_REQUEST = "malformed_request"
    VALIDATION_ERROR = "validation_error"
    UNAUTHORIZED = "unauthorized"
    FORBIDDEN = "forbidden"
    ROOM_NAME_TAKEN = "room_name_taken"
    ROOM_IN_USE = "room_in_use"
    UNKNOWN_COURSE = "unknown_course"
    ROOM_BUSY = "room_busy"
    TEACHER_BUSY = "teacher_busy"
    UNKNOWN_ROOM = "unknown_room"
    SERVICE_UNAVAILABLE = "service_unavailable"
    INTERNAL_ERROR = "internal_error"
    HTTP_ERROR = "http_error"


TITLES = {
    ErrorType.NOT_FOUND: "Not found",
    ErrorType.METHOD_NOT_ALLOWED: "Method not allowed",
    ErrorType.MALFORMED_REQUEST: "Malformed request",
    ErrorType.VALIDATION_ERROR: "Invalid request",
    ErrorType.UNAUTHORIZED: "Not logged in",
    ErrorType.FORBIDDEN: "Forbidden",
    ErrorType.ROOM_NAME_TAKEN: "Room name already used",
    ErrorType.ROOM_IN_USE: "Room is in use",
    ErrorType.UNKNOWN_COURSE: "Unknown course",
    ErrorType.ROOM_BUSY: "Room is busy",
    ErrorType.TEACHER_BUSY: "Teacher is busy",
    ErrorType.UNKNOWN_ROOM: "Unknown room",
    ErrorType.SERVICE_UNAVAILABLE: "Service unavailable",
    ErrorType.INTERNAL_ERROR: "Internal error",
    ErrorType.HTTP_ERROR: "Request failed",
}


class ApiError(Exception):
    """Raise in a route to answer with a problem+json body."""

    def __init__(
        self,
        type: ErrorType,
        status: int,
        detail: str,
        errors: list[dict] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.type, self.status, self.detail, self.errors = type, status, detail, errors
        self.headers = headers


def problem(error: ApiError) -> JSONResponse:
    body = {
        "type": error.type,
        "title": TITLES[error.type],
        "status": error.status,
        "detail": error.detail,
    }
    if error.errors:
        body["errors"] = error.errors
    return JSONResponse(
        body,
        status_code=error.status,
        media_type="application/problem+json",
        headers=error.headers,
    )


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, error: ApiError) -> JSONResponse:
        return problem(error)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        if any(item["type"] == "json_invalid" for item in error.errors()):
            detail = "The request body is not valid JSON."
            return problem(ApiError(ErrorType.MALFORMED_REQUEST, 400, detail))
        fields = [
            {
                "field": ".".join(str(part) for part in item["loc"][1:]),  # drop "body" / "query"
                "message": item["msg"],
            }
            for item in error.errors()
        ]
        detail = "One or more fields are invalid."
        return problem(ApiError(ErrorType.VALIDATION_ERROR, 422, detail, fields))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        kind = {404: ErrorType.NOT_FOUND, 405: ErrorType.METHOD_NOT_ALLOWED}.get(
            error.status_code, ErrorType.HTTP_ERROR
        )
        detail = "No such route." if error.status_code == 404 else str(error.detail)
        return problem(ApiError(kind, error.status_code, detail))

    @app.exception_handler(OperationalError)
    @app.exception_handler(InterfaceError)
    async def database_down(request: Request, error: Exception) -> JSONResponse:
        log.warning("database not reachable: %s", error.__class__.__name__)
        detail = "The database is not reachable."
        return problem(ApiError(ErrorType.SERVICE_UNAVAILABLE, 503, detail))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        log.exception("unexpected error")  # the cause goes to the log, not to the client
        return problem(ApiError(ErrorType.INTERNAL_ERROR, 500, "Something went wrong."))
