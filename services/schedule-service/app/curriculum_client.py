"""Looks up a course in curriculum-service (decision 032). Only creating a class calls it;
reading, changing and deleting classes never do."""

import logging
import uuid
from dataclasses import dataclass

import httpx

from app import config
from app.errors import ApiError, ErrorType

log = logging.getLogger("schedule-service")

# Tests put an httpx.MockTransport here; in the cluster it stays None (real network).
TRANSPORT: httpx.BaseTransport | None = None


@dataclass(frozen=True)
class Course:
    """What a class copies from its course."""

    id: uuid.UUID
    semester_id: uuid.UUID
    teacher_id: uuid.UUID


def get_course(course_id: uuid.UUID, token: str) -> Course:
    """The course, read with the caller's token (passed on as it is, decision 024, never logged).
    404 -> 422 unknown_course; 401 -> 401; anything else that is not a clean 200 with the fields
    we need (timeout, connection error, 5xx, odd body) -> 503, because retrying may help."""
    try:
        with httpx.Client(
            base_url=config.curriculum_service_url(),
            timeout=config.curriculum_timeout(),
            transport=TRANSPORT,
        ) as client:
            response = client.get(
                f"/courses/{course_id}", headers={"Authorization": f"Bearer {token}"}
            )
    except httpx.HTTPError as error:
        log.warning("curriculum-service not reachable: %s", error.__class__.__name__)
        raise _unavailable() from None
    if response.status_code == 404:
        raise ApiError(ErrorType.UNKNOWN_COURSE, 422, f"No course with id {course_id}.")
    if response.status_code == 401:  # the token ran out or was refused between the two checks
        raise ApiError(
            ErrorType.UNAUTHORIZED,
            401,
            "Missing or invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if response.status_code != 200:
        log.warning("curriculum-service answered %s", response.status_code)
        raise _unavailable()
    try:
        body = response.json()
        return Course(
            id=uuid.UUID(body["id"]),
            semester_id=uuid.UUID(body["semester_id"]),
            teacher_id=uuid.UUID(body["teacher_id"]),
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        log.warning("curriculum-service sent an unexpected course body")
        raise _unavailable() from None


def _unavailable() -> ApiError:
    return ApiError(ErrorType.SERVICE_UNAVAILABLE, 503, "The course lookup is not available.")
