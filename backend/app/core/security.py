"""Password hashing and token primitives.

* Passwords: bcrypt (salted, deliberately slow).
* Access tokens: short-lived JWTs (default 15 min) carrying only the user id.
* Refresh tokens: long random opaque strings. Only their SHA-256 hash is stored,
  so a database leak does not leak usable tokens. They are rotated on every use
  (see services/auth.py for reuse detection).
"""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.errors import Unauthorized


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: uuid.UUID) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_minutes),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_access_token(token: str) -> uuid.UUID:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise Unauthorized("Access token expired")
    except jwt.PyJWTError:
        raise Unauthorized("Invalid access token")
    if payload.get("type") != "access":
        raise Unauthorized("Invalid token type")
    try:
        return uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise Unauthorized("Invalid access token")


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
