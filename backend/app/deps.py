"""Request dependencies: authentication, ownership checks, rate limiting."""
import uuid
from typing import TypeVar

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import hit_rate_limit
from app.core.db import get_db
from app.core.errors import NotFound, RateLimited, Unauthorized
from app.core.security import decode_access_token
from app.models import User, UserSettings

bearer = HTTPBearer(auto_error=False)
M = TypeVar("M")


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise Unauthorized("Not authenticated")
    user_id = decode_access_token(creds.credentials)
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise Unauthorized("User not found or inactive")
    return user


def get_user_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserSettings:
    s = db.get(UserSettings, user.id)
    if s is None:  # defensive: created at registration
        s = UserSettings(user_id=user.id)
        db.add(s)
        db.commit()
    return s


def get_owned(db: Session, model: type[M], obj_id: uuid.UUID, user: User) -> M:
    """Fetch a row *only if it belongs to the user*.

    Returns 404 (not 403) for other users' rows so attackers cannot even learn
    that an id exists. This is the single choke point for IDOR protection.
    """
    obj = db.scalar(select(model).where(model.id == obj_id, model.user_id == user.id))  # type: ignore[attr-defined]
    if obj is None:
        raise NotFound(f"{model.__name__} not found")
    return obj


def rate_limit(scope: str, limit_attr: str, window_attr: str):
    from app.core.config import get_settings

    def _dep(request: Request):
        s = get_settings()
        client = request.client.host if request.client else "unknown"
        auth = request.headers.get("authorization", "")[-16:]
        if hit_rate_limit(f"{scope}:{client}:{auth}", getattr(s, limit_attr), getattr(s, window_attr)):
            raise RateLimited("Too many requests, slow down.")

    return _dep
