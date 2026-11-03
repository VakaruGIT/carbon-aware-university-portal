"""Asks people-service whether a teacher exists (decision 021). Only writes to /classes call
it; reading classes never does."""

import logging
import uuid

import httpx

from app import config
from app.errors import ApiError, ErrorType

log = logging.getLogger("schedule-service")

# Tests put an httpx.MockTransport here; in the cluster it stays None (real network).
TRANSPORT: httpx.BaseTransport | None = None


def check_teacher(teacher_id: uuid.UUID, token: str) -> None:
    """Return when the teacher exists. 404 -> 422 unknown_teacher; anything else that is not
    a clean 200 (timeout, connection error, 5xx) -> 503, because retrying may help. The caller's
    token is passed on as it is (decision 024) and is never logged."""
    try:
        with httpx.Client(
            base_url=config.people_service_url(),
            timeout=config.people_timeout(),
            transport=TRANSPORT,
        ) as client:
            response = client.get(
                f"/teachers/{teacher_id}", headers={"Authorization": f"Bearer {token}"}
            )
    except httpx.HTTPError as error:
        log.warning("people-service not reachable: %s", error.__class__.__name__)
        raise _unavailable() from None
    if response.status_code == 404:
        detail = f"No teacher with id {teacher_id}."
        raise ApiError(ErrorType.UNKNOWN_TEACHER, 422, detail)
    if response.status_code == 401:  # the token ran out or was refused between the two checks
        raise ApiError(
            ErrorType.UNAUTHORIZED,
            401,
            "Missing or invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if response.status_code != 200:
        log.warning("people-service answered %s", response.status_code)
        raise _unavailable()


def _unavailable() -> ApiError:
    return ApiError(ErrorType.SERVICE_UNAVAILABLE, 503, "The teacher check is not available.")
