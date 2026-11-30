from app.core.config import get_settings
from tests.conftest import register


def test_register_login_me(client):
    data = register(client)
    assert data["user"]["email"] == "student@example.com"
    assert data["access_token"] and data["refresh_token"]
    r = client.post("/api/auth/login", json={"email": "STUDENT@example.com", "password": "secret123"})
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["full_name"] == "Test Student"


def test_registration_creates_defaults(client):
    h = {"Authorization": f"Bearer {register(client)['access_token']}"}
    cats = client.get("/api/categories", headers=h).json()
    assert {"food", "social", "family", "subscriptions", "other"} <= {c["slug"] for c in cats}
    assert len(client.get("/api/accounts", headers=h).json()) == 1
    s = client.get("/api/settings", headers=h).json()
    assert s["currency"] == "INR" and s["ingestion_consent"] is False


def test_duplicate_email_and_weak_password(client):
    register(client)
    r = client.post("/api/auth/register", json={"email": "student@example.com", "password": "another12",
                                                "full_name": "X"})
    assert r.status_code == 409
    r = client.post("/api/auth/register", json={"email": "a@b.com", "password": "onlyletters", "full_name": "X"})
    assert r.status_code == 422


def test_wrong_password_and_unknown_user_same_error(client):
    register(client)
    a = client.post("/api/auth/login", json={"email": "student@example.com", "password": "wrongpass1"})
    b = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrongpass1"})
    assert a.status_code == b.status_code == 401
    assert a.json()["error"]["message"] == b.json()["error"]["message"]


def test_password_is_hashed(client, db):
    from app.models import User

    register(client)
    u = db.query(User).one()
    assert u.password_hash != "secret123" and u.password_hash.startswith("$2")


def test_protected_routes_require_token(client):
    for path in ["/api/dashboard", "/api/transactions", "/api/people", "/api/budgets", "/api/settings"]:
        assert client.get(path).status_code == 401
    assert client.get("/api/dashboard", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401


def test_refresh_rotation_and_reuse_detection(client):
    data = register(client)
    first = data["refresh_token"]
    r1 = client.post("/api/auth/refresh", json={"refresh_token": first})
    assert r1.status_code == 200
    second = r1.json()["refresh_token"]
    assert second != first
    # Reusing the rotated token is treated as theft: the whole family is revoked.
    assert client.post("/api/auth/refresh", json={"refresh_token": first}).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": second}).status_code == 401


def test_refresh_via_httponly_cookie_and_logout(client):
    register(client)
    assert "sentinel_rt" in client.cookies
    r = client.post("/api/auth/refresh")
    assert r.status_code == 200
    token = r.json()["refresh_token"]
    assert client.post("/api/auth/logout", json={"refresh_token": token}).status_code == 204
    assert client.post("/api/auth/refresh", json={"refresh_token": token}).status_code == 401


def test_rate_limit_on_login(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_rate_limit", 3)
    codes = [client.post("/api/auth/login", json={"email": "x@example.com", "password": "nopass12"}).status_code
             for _ in range(5)]
    assert codes[:3] == [401, 401, 401]
    assert codes[-1] == 429


def test_demo_account_is_flagged_and_seeded(client):
    r = client.post("/api/auth/demo")
    assert r.status_code == 200
    assert r.json()["user"]["is_demo"] is True
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    page = client.get("/api/transactions?page_size=200", headers=h).json()
    assert page["total"] > 40
    assert all(t["is_demo"] for t in page["items"])
    dash = client.get("/api/dashboard", headers=h).json()
    assert dash["is_demo"] is True
    assert len(dash["insights"]) > 0


def test_delete_account_and_export(client):
    data = register(client)
    h = {"Authorization": f"Bearer {data['access_token']}"}
    exp = client.get("/api/privacy/export", headers=h)
    assert exp.status_code == 200 and "password_hash" not in exp.text
    assert client.post("/api/privacy/delete-account", json={"password": "bad"}, headers=h).status_code == 403  # 403, not 401: a 401 would make the app think the session expired
    assert client.post("/api/privacy/delete-account", json={"password": "secret123"}, headers=h).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_production_refuses_default_jwt_secret():
    import pytest
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(environment="production", jwt_secret="change-me-in-env")
    assert Settings(environment="production", jwt_secret="x" * 40).environment == "production"
