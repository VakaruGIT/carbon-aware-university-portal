"""Checks the access token of auth-service on every data route (decisions 019, 024).

Same file in every portal service (copied, not shared). The public key comes from
GET /.well-known/jwks.json of auth-service, is cached, and a token is then checked without
any network call. Docs: services/attendance-service/README.md -> API."""

import json
import logging
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Annotated, Any

import httpx
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.algorithms import RSAAlgorithm

from app import config
from app.errors import ApiError, ErrorType

log = logging.getLogger("attendance-service")

ALGORITHM = "RS256"  # the only algorithm accepted, whatever the token header says
ISSUER = "auth-service"
AUDIENCE = "carbon-portal"
# Seconds before the key set is fetched again after an unknown `kid` or a failed fetch, so a
# flood of bad tokens cannot turn into a flood of requests to auth-service.
REFETCH_SECONDS = 30.0
RETRY_SECONDS = 5.0
MAX_JWKS_BYTES = 64 * 1024

# Tests put an httpx.MockTransport here; in the cluster it stays None (real network).
TRANSPORT: httpx.BaseTransport | None = None

bearer = HTTPBearer(auto_error=False)  # also gives Swagger UI its "Authorize" button


class Role(StrEnum):
    """Copy of the roles of auth-service (decision 019)."""

    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"


@dataclass(frozen=True)
class Principal:
    """The caller, read from a valid token."""

    user_id: uuid.UUID
    role: Role
    person_id: uuid.UUID | None
    token: str = field(repr=False)  # raw token, only to pass on to another service (never log)


class KeyStore:
    """Public keys of auth-service by `kid`, fetched on demand."""

    def __init__(self) -> None:
        self.keys: dict[str, Any] = {}
        self.last_attempt: float | None = None
        self.failed = False  # the last fetch did not work
        self.lock = threading.Lock()

    def key_for(self, kid: str) -> Any | None:
        """The key for `kid`, or None when auth-service does not know it. Raises ApiError 503
        when the keys are needed and cannot be fetched."""
        key = self.keys.get(kid)
        if key is not None:
            return key
        with self.lock:
            if kid in self.keys:
                return self.keys[kid]
            recent = (
                self.last_attempt is not None
                and time.monotonic() - self.last_attempt < REFETCH_SECONDS
            )
            if recent and self.keys:
                if self.failed:
                    raise unavailable()  # the kid may be a new key we could not fetch
                return None  # a known set, fetched a moment ago: this kid is unknown
            if recent and time.monotonic() - self.last_attempt < RETRY_SECONDS:
                raise unavailable()  # no keys yet and a fetch just failed: do not retry now
            self.fetch()
            return self.keys.get(kid)

    def fetch(self) -> None:
        self.last_attempt = time.monotonic()
        try:
            with httpx.Client(
                base_url=config.auth_service_url(),
                timeout=config.auth_timeout(),
                transport=TRANSPORT,
            ) as client:
                body = read_limited(client)
            keys = {
                item["kid"]: RSAAlgorithm.from_jwk(item)
                for item in json.loads(body)["keys"]
                if item.get("kty") == "RSA" and "kid" in item
            }
            if not keys:
                raise ValueError("no usable key")  # keep the old keys, count as a failed fetch
        except (httpx.HTTPError, ValueError, KeyError, TypeError, jwt.PyJWTError) as error:
            log.warning("cannot fetch the public key: %s", error.__class__.__name__)
            self.failed = True
            raise unavailable() from None
        self.keys, self.failed = keys, False

    def clear(self) -> None:
        self.keys, self.last_attempt, self.failed = {}, None, False


store = KeyStore()


def read_limited(client: httpx.Client) -> bytes:
    """Body of the JWKS answer. The httpx timeout is per phase, so the total time and the size
    are capped here: a slow or huge answer must not hold the lock or the memory."""
    deadline = time.monotonic() + 2 * config.auth_timeout()
    body = b""
    with client.stream("GET", "/.well-known/jwks.json") as response:
        response.raise_for_status()
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) > MAX_JWKS_BYTES or time.monotonic() > deadline:
                raise ValueError("JWKS answer too big or too slow")
    return body


def unavailable() -> ApiError:
    return ApiError(ErrorType.SERVICE_UNAVAILABLE, 503, "Login check is not available.")


def unauthorized() -> ApiError:
    return ApiError(
        ErrorType.UNAUTHORIZED,
        401,
        "Missing or invalid access token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def verify(token: str) -> Principal:
    """The caller of a valid token. 401 for any bad token, 503 when no key is available."""
    try:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if header.get("alg") != ALGORITHM or not isinstance(kid, str):
            raise unauthorized()
        key = store.key_for(kid)
        if key is None:
            raise unauthorized()
        claims = jwt.decode(
            token,
            key,
            algorithms=[ALGORITHM],
            audience=AUDIENCE,
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "iss", "aud", "role"]},
        )
        person_id = claims.get("person_id")
        return Principal(
            user_id=uuid.UUID(claims["sub"]),
            role=Role(claims["role"]),
            person_id=uuid.UUID(person_id) if person_id else None,
            token=token,
        )
    except (jwt.PyJWTError, ValueError, TypeError, AttributeError):
        raise unauthorized() from None


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    if credentials is None:
        raise unauthorized()
    return verify(credentials.credentials)


def require_login(user: Annotated[Principal, Depends(current_user)]) -> Principal:
    """Any valid login, whatever the role."""
    return user


def require_role(*roles: Role) -> Callable[..., Principal]:
    """Dependency: a valid login with one of `roles`, else 403."""

    def check(user: Annotated[Principal, Depends(current_user)]) -> Principal:
        if user.role not in roles:
            raise ApiError(ErrorType.FORBIDDEN, 403, "Your role may not do this.")
        return user

    return check


# Decision 036: a student reads only their own personal data; teacher and admin read any.
def check_own_student(user: Principal, student_id: uuid.UUID) -> None:
    """403 when a student asks for another student's data (or has no `person_id`)."""
    if user.role == Role.STUDENT and user.person_id != student_id:
        raise ApiError(ErrorType.FORBIDDEN, 403, "Your role may not do this.")


def own_student_filter(user: Principal) -> list[uuid.UUID] | None:
    """The student ids a list may show: None = all (teacher, admin); for a student only the own
    id, or no id at all when the token has no `person_id`."""
    if user.role != Role.STUDENT:
        return None
    return [user.person_id] if user.person_id else []


# Decision 038: who may open sessions.
TEACHERS = require_role(Role.TEACHER, Role.ADMIN)
# Decision 042: the bulk read and the seed's history import.
ADMINS = require_role(Role.ADMIN)
