"""Reads from schedule-service and curriculum-service, only when a session opens (decision 038).
A check-in never calls another service."""

import logging
import uuid
from dataclasses import dataclass
from datetime import date

import httpx

from app import config
from app.errors import ApiError, ErrorType

log = logging.getLogger("attendance-service")

# Tests put an httpx.MockTransport here; in the cluster it stays None (real network).
TRANSPORT: httpx.BaseTransport | None = None
PAGE_SIZE = 200  # the maximum curriculum-service allows (decision 017)
MAX_PAGES = 50  # 10 000 students per course: anything more is a broken answer


@dataclass(frozen=True)
class ClassInfo:
    """What a session copies from its class."""

    id: uuid.UUID
    course_id: uuid.UUID
    teacher_id: uuid.UUID


def _get(base_url: str, path: str, token: str, params: dict | None = None) -> httpx.Response:
    """GET with the caller's token (passed on as it is, decision 024, never logged). A failed
    connection or timeout -> 503; a refused token -> 401, so the UI asks for a new login."""
    try:
        with httpx.Client(
            base_url=base_url, timeout=config.service_timeout(), transport=TRANSPORT
        ) as client:
            response = client.get(path, params=params, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as error:
        log.warning("%s not reachable: %s", base_url, error.__class__.__name__)
        raise unavailable() from None
    if response.status_code == 401:
        raise ApiError(
            ErrorType.UNAUTHORIZED,
            401,
            "Missing or invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return response


def get_class(class_id: uuid.UUID, token: str) -> ClassInfo:
    """The class from schedule-service; 404 -> 422 unknown_class; any other odd answer -> 503."""
    response = _get(config.schedule_service_url(), f"/classes/{class_id}", token)
    if response.status_code == 404:
        raise ApiError(ErrorType.UNKNOWN_CLASS, 422, f"No class with id {class_id}.")
    if response.status_code != 200:
        log.warning("schedule-service answered %s", response.status_code)
        raise unavailable()
    try:
        body = response.json()
        return ClassInfo(
            id=uuid.UUID(body["id"]),
            course_id=uuid.UUID(body["course_id"]),
            teacher_id=uuid.UUID(body["teacher_id"]),
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        log.warning("schedule-service sent an unexpected class body")
        raise unavailable() from None


def holiday_on(day: date, token: str) -> str | None:
    """The name of a holiday that covers `day`, from schedule-service (decision 052), or None.
    Any odd answer -> 503, like the class lookup: no check-in on a day we cannot check."""
    response = _get(config.schedule_service_url(), "/holidays", token, {"date": day.isoformat()})
    if response.status_code != 200:
        log.warning("schedule-service answered %s for holidays", response.status_code)
        raise unavailable()
    try:
        items = response.json()["items"]
        return str(items[0]["name"]) if items else None
    except (ValueError, KeyError, TypeError, IndexError):
        log.warning("schedule-service sent an unexpected holiday page")
        raise unavailable() from None


def get_roster(course_id: uuid.UUID, token: str) -> set[uuid.UUID]:
    """Ids of all students enrolled in the course, read page by page from curriculum-service.
    Any odd answer -> 503: a half roster would refuse students who are enrolled."""
    students: set[uuid.UUID] = set()
    for page in range(MAX_PAGES):
        params = {"course_id": str(course_id), "limit": PAGE_SIZE, "offset": page * PAGE_SIZE}
        response = _get(config.curriculum_service_url(), "/course-enrolments", token, params)
        if response.status_code != 200:
            log.warning("curriculum-service answered %s", response.status_code)
            raise unavailable()
        try:
            body = response.json()
            items, total = body["items"], int(body["total"])
            students.update(uuid.UUID(item["student_id"]) for item in items)
        except (ValueError, KeyError, TypeError, AttributeError):
            log.warning("curriculum-service sent an unexpected enrolment page")
            raise unavailable() from None
        if not items or (page + 1) * PAGE_SIZE >= total:
            return students
    log.warning("curriculum-service roster longer than %s pages", MAX_PAGES)
    raise unavailable()


def unavailable() -> ApiError:
    return ApiError(
        ErrorType.SERVICE_UNAVAILABLE, 503, "The class or the roster cannot be read right now."
    )
