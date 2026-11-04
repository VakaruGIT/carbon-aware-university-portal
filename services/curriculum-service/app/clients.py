"""Calls to people-service and schedule-service (decision 031). Only writes call them; reading
courses never does. The caller's token is passed on as it is (decision 024) and never logged."""

import logging
import uuid
from enum import StrEnum

import httpx

from app import config
from app.errors import ApiError, ErrorType

log = logging.getLogger("curriculum-service")

# Tests put an httpx.MockTransport here; in the cluster it stays None (real network).
TRANSPORT: httpx.BaseTransport | None = None


class Person(StrEnum):
    """The people-service collections we check ids against."""

    TEACHER = "teacher"
    STUDENT = "student"


UNKNOWN = {Person.TEACHER: ErrorType.UNKNOWN_TEACHER, Person.STUDENT: ErrorType.UNKNOWN_STUDENT}


def _get(service: str, base_url: str, timeout: float, path: str, token: str) -> httpx.Response:
    """GET with the caller's token. No answer (timeout, connection error) -> 503."""
    try:
        with httpx.Client(base_url=base_url, timeout=timeout, transport=TRANSPORT) as client:
            return client.get(path, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as error:
        log.warning("%s not reachable: %s", service, error.__class__.__name__)
        raise unavailable(service) from None


def _refused_token(response: httpx.Response) -> None:
    """The token ran out or was refused between our check and theirs."""
    if response.status_code == 401:
        raise ApiError(
            ErrorType.UNAUTHORIZED,
            401,
            "Missing or invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def check_person(kind: Person, person_id: uuid.UUID, token: str) -> None:
    """Return when the teacher or student exists. 404 -> 422 unknown_teacher / unknown_student;
    anything else that is not a clean 200 -> 503, because retrying may help."""
    response = _get(
        "people-service",
        config.people_service_url(),
        config.people_timeout(),
        f"/{kind}s/{person_id}",
        token,
    )
    if response.status_code == 404:
        raise ApiError(UNKNOWN[kind], 422, f"No {kind} with id {person_id}.")
    _refused_token(response)
    if response.status_code != 200:
        log.warning("people-service answered %s", response.status_code)
        raise unavailable("people-service")


def course_has_classes(course_id: uuid.UUID, token: str) -> bool:
    """Ask schedule-service whether any weekly class belongs to the course (decision 032).

    Only items whose `course_id` matches count: a schedule-service from before step 26 ignores
    the filter and returns classes without `course_id`, which must not block a teacher change."""
    response = _get(
        "schedule-service",
        config.schedule_service_url(),
        config.schedule_timeout(),
        f"/classes?course_id={course_id}&limit=1",
        token,
    )
    _refused_token(response)
    if response.status_code != 200:
        log.warning("schedule-service answered %s", response.status_code)
        raise unavailable("schedule-service")
    try:
        items = response.json()["items"]
        return any(item.get("course_id") == str(course_id) for item in items)
    except (ValueError, KeyError, TypeError, AttributeError):
        log.warning("schedule-service sent an unexpected body")
        raise unavailable("schedule-service") from None


def unavailable(service: str) -> ApiError:
    return ApiError(ErrorType.SERVICE_UNAVAILABLE, 503, f"{service} is not available.")
