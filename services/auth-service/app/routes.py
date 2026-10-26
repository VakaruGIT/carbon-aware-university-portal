"""Login, refresh, logout, /me and the public key (decision 019)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select

from app import config, passwords, tokens
from app.db import SessionDep
from app.errors import ApiError, ErrorType
from app.metrics import LOGINS
from app.models import RefreshToken, Role, User

router = APIRouter()
bearer = HTTPBearer(auto_error=False)  # we answer 401 ourselves, in the problem+json format


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=1024)  # caps the hashing work one request can cause


class RefreshRequest(BaseModel):
    refresh_token: str = Field(max_length=200)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until the access token expires
    role: Role


class Me(BaseModel):
    id: uuid.UUID
    email: str
    role: Role
    person_id: uuid.UUID | None


def unauthorized(detail: str) -> ApiError:
    return ApiError(ErrorType.UNAUTHORIZED, 401, detail, headers={"WWW-Authenticate": "Bearer"})


def issue_pair(session: SessionDep, user: User) -> TokenPair:
    """A new access token and a new stored refresh token. The caller commits."""
    refresh, refresh_hash = tokens.new_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=refresh_hash,
            expires_at=datetime.now(UTC) + timedelta(seconds=config.refresh_ttl_seconds()),
        )
    )
    return TokenPair(
        access_token=tokens.issue_access_token(user.id, Role(user.role), user.person_id),
        refresh_token=refresh,
        expires_in=config.access_ttl_seconds(),
        role=Role(user.role),
    )


@router.post("/login")
def login(body: LoginRequest, session: SessionDep) -> TokenPair:
    user = session.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    # Unknown e-mail and wrong password: same answer, same time (passwords.verify).
    if not passwords.verify(user.password_hash if user else None, body.password):
        LOGINS.labels(result="failed").inc()
        raise unauthorized("Wrong e-mail or password.")
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(body.password)
    # Housekeeping: this user's expired refresh tokens are of no use to anyone.
    session.execute(
        delete(RefreshToken).where(
            RefreshToken.user_id == user.id, RefreshToken.expires_at < func.now()
        )
    )
    pair = issue_pair(session, user)
    session.commit()
    LOGINS.labels(result="ok").inc()
    return pair


@router.post("/refresh")
def refresh(body: RefreshRequest, session: SessionDep) -> TokenPair:
    """Rotation: the used refresh token is deleted, so it works exactly once."""
    # One atomic statement: two requests with the same token cannot both succeed.
    row = session.execute(
        delete(RefreshToken)
        .where(RefreshToken.token_hash == tokens.hash_refresh_token(body.refresh_token))
        .returning(RefreshToken.user_id, RefreshToken.expires_at)
    ).first()
    user = session.get(User, row.user_id) if row else None
    if row is None or user is None or row.expires_at <= datetime.now(UTC):
        session.commit()  # an expired token is deleted too
        raise unauthorized("The refresh token is not valid. Log in again.")
    pair = issue_pair(session, user)
    session.commit()
    return pair


@router.post("/logout", status_code=204)
def logout(body: RefreshRequest, session: SessionDep) -> Response:
    """Deletes the refresh token. 204 also for an unknown token: nothing to reveal."""
    session.execute(
        delete(RefreshToken).where(
            RefreshToken.token_hash == tokens.hash_refresh_token(body.refresh_token)
        )
    )
    session.commit()
    return Response(status_code=204)


def current_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    """Claims of the access token in `Authorization: Bearer …`, or 401."""
    if credentials is None:
        raise unauthorized("Log in first: no access token.")
    try:
        return tokens.decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise unauthorized("The access token has expired. Refresh it.") from None
    except jwt.PyJWTError:
        raise unauthorized("The access token is not valid.") from None


@router.get("/me")
def me(claims: Annotated[dict, Depends(current_claims)], session: SessionDep) -> Me:
    user = session.get(User, uuid.UUID(claims["sub"]))
    if user is None:  # deleted after the token was issued
        raise unauthorized("This account no longer exists.")
    return Me(id=user.id, email=user.email, role=Role(user.role), person_id=user.person_id)


@router.get("/.well-known/jwks.json")
def jwks() -> dict:
    """Public key(s) other services use to check access tokens themselves (decision 012)."""
    return tokens.jwks()
