"""Forgot password, reset link and change password."""
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from app.models import PasswordResetToken
from app.services import mailer
from tests.conftest import register

EMAIL = "student@example.com"


def _link_token() -> str:
    assert mailer.outbox, "no email was sent"
    body = mailer.outbox[-1].get_content()
    return re.search(r"reset-password\?token=([\w-]+)", body).group(1)


def setup_function():
    mailer.outbox.clear()


def test_forgot_password_reply_does_not_reveal_accounts(client):
    register(client)
    known = client.post("/api/auth/forgot-password", json={"email": EMAIL})
    unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert len(mailer.outbox) == 1 and mailer.outbox[0]["To"] == EMAIL


def test_reset_link_sets_new_password_once_and_signs_out_everywhere(client):
    r = register(client)
    old_refresh = r["refresh_token"]
    client.post("/api/auth/forgot-password", json={"email": EMAIL.upper()})
    token = _link_token()

    assert client.post("/api/auth/reset-password", json={"token": token, "password": "newpass99"}).status_code == 204
    # The link works once.
    again = client.post("/api/auth/reset-password", json={"token": token, "password": "another99"})
    assert again.status_code == 400
    # Old password is gone, new one works, old sessions are revoked.
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": "secret123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": "newpass99"}).status_code == 200
    client.cookies.clear()
    assert client.post("/api/auth/refresh", json={"refresh_token": old_refresh}).status_code == 401


def test_only_newest_link_works(client):
    register(client)
    client.post("/api/auth/forgot-password", json={"email": EMAIL})
    first = _link_token()
    client.post("/api/auth/forgot-password", json={"email": EMAIL})
    second = _link_token()
    assert client.post("/api/auth/reset-password", json={"token": first, "password": "newpass99"}).status_code == 400
    assert client.post("/api/auth/reset-password", json={"token": second, "password": "newpass99"}).status_code == 204


def test_expired_link_is_rejected(client, db):
    register(client)
    client.post("/api/auth/forgot-password", json={"email": EMAIL})
    token = _link_token()
    db.execute(update(PasswordResetToken).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
    db.commit()
    r = client.post("/api/auth/reset-password", json={"token": token, "password": "newpass99"})
    assert r.status_code == 400 and "expired" in r.json()["error"]["message"]


def test_reset_rejects_weak_password_and_garbage_token(client):
    register(client)
    client.post("/api/auth/forgot-password", json={"email": EMAIL})
    token = _link_token()
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "onlyletters"}).status_code == 422
    assert client.post("/api/auth/reset-password", json={"token": "x" * 40, "password": "newpass99"}).status_code == 400


def test_demo_accounts_get_no_reset_email(client):
    demo = client.post("/api/auth/demo").json()
    client.post("/api/auth/forgot-password", json={"email": demo["user"]["email"]})
    assert mailer.outbox == []


def test_change_password(client):
    r = register(client)
    h = {"Authorization": f"Bearer {r['access_token']}"}
    wrong = client.post("/api/auth/change-password", json={"current_password": "nope", "new_password": "newpass99"},
                        headers=h)
    assert wrong.status_code == 403  # not 401, which the app would treat as an expired session
    ok = client.post("/api/auth/change-password", json={"current_password": "secret123", "new_password": "newpass99"},
                     headers=h)
    assert ok.status_code == 204
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": "newpass99"}).status_code == 200
    client.cookies.clear()
    assert client.post("/api/auth/refresh", json={"refresh_token": r["refresh_token"]}).status_code == 401
