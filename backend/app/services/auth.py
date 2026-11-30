"""Registration, login and refresh-token rotation with reuse detection.

Rotation: every /refresh call revokes the presented token and issues a new one
in the same *family*. If a token that was already rotated is presented again,
someone is replaying a stolen token — we revoke the entire family, forcing a
fresh login on every device using that chain.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, Forbidden, Unauthorized
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.models import Account, Category, PasswordResetToken, RefreshToken, User, UserSettings
from app.services.categorizer import DEFAULT_CATEGORIES

# Used to make login timing similar whether or not the email exists.
_DUMMY_HASH = hash_password("timing-equaliser-1")


def bootstrap_user(db: Session, user: User) -> None:
    """Create per-user defaults: settings, system categories, a primary account."""
    db.add(UserSettings(user_id=user.id))
    for slug, name, icon, color in DEFAULT_CATEGORIES:
        db.add(Category(user_id=user.id, slug=slug, name=name, icon=icon, color=color, is_system=True))
    db.add(Account(user_id=user.id, name="Primary account", kind="bank", opening_balance=0,
                   opening_date=date.today().replace(day=1), is_default=True))


def register(db: Session, email: str, password: str, full_name: str, is_demo: bool = False) -> User:
    user = User(email=email.lower().strip(), full_name=full_name.strip(), password_hash=hash_password(password),
                is_demo=is_demo)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise Conflict("An account with this email already exists")
    bootstrap_user(db, user)
    db.commit()
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise Unauthorized("Invalid email or password")
    if not verify_password(password, user.password_hash) or not user.is_active:
        raise Unauthorized("Invalid email or password")
    return user


def issue_tokens(db: Session, user: User, family_id: uuid.UUID | None = None) -> tuple[str, str]:
    s = get_settings()
    raw = new_refresh_token()
    rt = RefreshToken(user_id=user.id, token_hash=hash_token(raw), family_id=family_id or uuid.uuid4(),
                      expires_at=datetime.now(timezone.utc) + timedelta(days=s.refresh_token_days))
    db.add(rt)
    db.commit()
    return create_access_token(user.id), raw


def rotate(db: Session, raw_token: str) -> tuple[User, str, str]:
    now = datetime.now(timezone.utc)
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)).with_for_update())
    if rt is None:
        raise Unauthorized("Invalid refresh token")
    if rt.revoked_at is not None:
        # Reuse of a rotated token => likely theft. Kill the whole family.
        db.execute(update(RefreshToken).where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
                   .values(revoked_at=now))
        db.commit()
        raise Unauthorized("Refresh token reuse detected. Please sign in again.")
    if rt.expires_at < now:
        raise Unauthorized("Refresh token expired")
    user = db.get(User, rt.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("User inactive")
    access, new_raw = issue_tokens(db, user, family_id=rt.family_id)
    new_rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(new_raw)))
    rt.revoked_at = now
    rt.replaced_by = new_rt.id
    db.commit()
    return user, access, new_raw


def revoke(db: Session, raw_token: str) -> None:
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
    if rt is not None:
        db.execute(update(RefreshToken).where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
                   .values(revoked_at=datetime.now(timezone.utc)))
        db.commit()


# ------------------------------------------------------------- password reset
def request_password_reset(db: Session, email: str) -> tuple[User, str] | None:
    """Create a one-time reset token. Returns (user, raw_token) or None when there
    is no such active, non-demo account. The caller must respond identically in
    both cases so the endpoint cannot be used to discover registered emails."""
    s = get_settings()
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if user is None or not user.is_active or user.is_demo:
        return None
    now = datetime.now(timezone.utc)
    # Only the newest link works: older unused links are retired.
    db.execute(update(PasswordResetToken)
               .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
               .values(used_at=now))
    raw = new_refresh_token()
    db.add(PasswordResetToken(user_id=user.id, token_hash=hash_token(raw),
                              expires_at=now + timedelta(minutes=s.password_reset_minutes)))
    db.commit()
    return user, raw


def reset_password(db: Session, raw_token: str, new_password: str) -> User:
    now = datetime.now(timezone.utc)
    prt = db.scalar(select(PasswordResetToken)
                    .where(PasswordResetToken.token_hash == hash_token(raw_token)).with_for_update())
    if prt is None or prt.used_at is not None or prt.expires_at < now:
        raise AppError("This reset link is invalid or has expired. Please ask for a new one.")
    user = db.get(User, prt.user_id)
    if user is None or not user.is_active:
        raise AppError("This reset link is invalid or has expired. Please ask for a new one.")
    prt.used_at = now
    _set_password(db, user, new_password, now)
    return user


def change_password(db: Session, user: User, current: str, new_password: str) -> None:
    if not verify_password(current, user.password_hash):
        raise Forbidden("Current password is incorrect")
    _set_password(db, user, new_password, datetime.now(timezone.utc))


def _set_password(db: Session, user: User, new_password: str, now: datetime) -> None:
    user.password_hash = hash_password(new_password)
    # Sign out every device: whoever knew the old password loses access.
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=now))
    db.commit()
