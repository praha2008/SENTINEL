from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import Forbidden, Unauthorized
from app.deps import get_current_user, rate_limit
from app.models import User
from app.schemas import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserOut,
)
from app.services import auth as svc
from app.services import demo, mailer

router = APIRouter(prefix="/api/auth", tags=["auth"])
COOKIE = "sentinel_rt"
limit = rate_limit("auth", "auth_rate_limit", "auth_rate_window_seconds")


def _respond(response: Response, user: User, access: str, refresh: str) -> TokenOut:
    s = get_settings()
    response.set_cookie(COOKIE, refresh, httponly=True, secure=s.cookie_secure, samesite="strict",
                        max_age=s.refresh_token_days * 86400, path="/api/auth")
    return TokenOut(access_token=access, expires_in=s.access_token_minutes * 60, refresh_token=refresh,
                    user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=201, dependencies=[Depends(limit)])
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    user = svc.register(db, body.email, body.password, body.full_name)
    access, refresh = svc.issue_tokens(db, user)
    return _respond(response, user, access, refresh)


@router.post("/login", response_model=TokenOut, dependencies=[Depends(limit)])
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = svc.authenticate(db, body.email, body.password)
    access, refresh = svc.issue_tokens(db, user)
    return _respond(response, user, access, refresh)


@router.post("/demo", response_model=TokenOut, dependencies=[Depends(limit)])
def demo_login(response: Response, db: Session = Depends(get_db)):
    """Create a fresh, isolated demo account pre-filled with fictional data."""
    if not get_settings().demo_mode_enabled:
        raise Forbidden("Demo mode is disabled")
    user = demo.create_demo_user(db)
    access, refresh = svc.issue_tokens(db, user)
    return _respond(response, user, access, refresh)


@router.post("/refresh", response_model=TokenOut, dependencies=[Depends(limit)])
def refresh(response: Response, body: RefreshIn | None = None, cookie: str | None = Cookie(default=None, alias=COOKIE),
            db: Session = Depends(get_db)):
    raw = (body.refresh_token if body else None) or cookie
    if not raw:
        raise Unauthorized("No refresh token")
    user, access, new_raw = svc.rotate(db, raw)
    return _respond(response, user, access, new_raw)


@router.post("/logout", status_code=204)
def logout(response: Response, body: RefreshIn | None = None,
           cookie: str | None = Cookie(default=None, alias=COOKIE), db: Session = Depends(get_db)):
    raw = (body.refresh_token if body else None) or cookie
    if raw:
        svc.revoke(db, raw)
    response.delete_cookie(COOKIE, path="/api/auth")
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


FORGOT_REPLY = {"message": "If an account exists for that email, a reset link is on its way. Check your inbox and spam folder."}


@router.post("/forgot-password", status_code=202, dependencies=[Depends(limit)])
def forgot_password(body: ForgotPasswordIn, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Email a one-time password reset link (same reply whether or not the email exists).

    The email is sent after the response, so neither the body nor the response time
    reveals who has an account."""
    found = svc.request_password_reset(db, body.email)
    if found:
        user, raw = found
        s = get_settings()
        link = f"{s.public_app_url.rstrip('/')}/reset-password?token={raw}"
        tasks.add_task(
            mailer.send_email, user.email, "Reset your SENTINEL password",
            f"Hi {user.full_name},\n\n"
            f"Someone (hopefully you) asked to reset your SENTINEL password. Open this link to choose a new one:\n\n"
            f"{link}\n\n"
            f"The link works once and expires in {s.password_reset_minutes} minutes.\n"
            f"If you did not ask for this, ignore this email. Your password stays the same.\n\n- SENTINEL",
        )
    return FORGOT_REPLY


@router.post("/reset-password", status_code=204, dependencies=[Depends(limit)])
def reset_password(body: ResetPasswordIn, response: Response, db: Session = Depends(get_db)):
    """Set a new password using the emailed token. Works once; signs out every device."""
    svc.reset_password(db, body.token, body.password)
    response.status_code = 204
    return response


@router.post("/change-password", status_code=204, dependencies=[Depends(limit)])
def change_password(body: ChangePasswordIn, response: Response, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """Change the password while signed in. Signs out every device, this one included."""
    svc.change_password(db, user, body.current_password, body.new_password)
    response.delete_cookie(COOKIE, path="/api/auth")
    response.status_code = 204
    return response
