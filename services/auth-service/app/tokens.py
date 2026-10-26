"""Access tokens (RS256 JWT), refresh tokens and the public JWKS (decision 019). No database."""

import base64
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from jwt.algorithms import RSAAlgorithm

from app import config
from app.models import Role

ALGORITHM = "RS256"  # the only algorithm accepted, whatever a token header says


@lru_cache
def private_key() -> RSAPrivateKey:
    key = serialization.load_pem_private_key(config.signing_key_file().read_bytes(), None)
    if not isinstance(key, RSAPrivateKey):
        raise RuntimeError("the signing key must be an RSA private key")
    return key


@lru_cache
def key_id() -> str:
    """`kid`: derived from the public key, so a new key pair gets a new id by itself."""
    der = (
        private_key()
        .public_key()
        .public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    )
    return base64.urlsafe_b64encode(hashlib.sha256(der).digest()[:12]).decode().rstrip("=")


def jwks() -> dict:
    """Public key in JWKS format, for GET /.well-known/jwks.json. Not secret."""
    jwk = RSAAlgorithm.to_jwk(private_key().public_key(), as_dict=True)
    return {"keys": [{**jwk, "kid": key_id(), "use": "sig", "alg": ALGORITHM}]}


def issue_access_token(
    user_id: uuid.UUID, role: Role, person_id: uuid.UUID | None, now: datetime | None = None
) -> str:
    now = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "role": str(role),
        "person_id": str(person_id) if person_id else None,
        "iss": config.ISSUER,
        "aud": config.AUDIENCE,
        "iat": now,
        "exp": now + timedelta(seconds=config.access_ttl_seconds()),
    }
    return jwt.encode(claims, private_key(), algorithm=ALGORITHM, headers={"kid": key_id()})


def decode_access_token(token: str) -> dict:
    """Claims of a valid token. Raises jwt.PyJWTError for a bad signature, expiry, issuer …"""
    return jwt.decode(
        token,
        private_key().public_key(),
        algorithms=[ALGORITHM],
        audience=config.AUDIENCE,
        issuer=config.ISSUER,
        options={"require": ["exp", "iat", "sub", "iss", "aud"]},
    )


def new_refresh_token() -> tuple[str, str]:
    """(token for the client, hash for the database). Only the hash is ever stored."""
    token = secrets.token_urlsafe(32)
    return token, hash_refresh_token(token)


def hash_refresh_token(token: str) -> str:
    """SHA-256 is enough here: the token is 32 random bytes, not a guessable password."""
    return hashlib.sha256(token.encode()).hexdigest()
