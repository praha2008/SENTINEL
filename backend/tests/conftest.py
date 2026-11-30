"""Test fixtures.

Tests run against a real PostgreSQL database (``sentinel_test``) because the
app relies on Postgres features (partial unique indexes, arrays, date_trunc).
The schema is built with the real Alembic migrations, so migrations are tested
too. Each test starts from empty tables.
"""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel_test")
os.environ["ENVIRONMENT"] = "test"  # mail goes to app.services.mailer.outbox
os.environ["REDIS_URL"] = ""  # tests must not depend on Redis
os.environ["AUTH_RATE_LIMIT"] = "1000"
os.environ["INGEST_RATE_LIMIT"] = "1000"
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.cache import reset_rate_limits  # noqa: E402
from app.core.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

KEEP = {"alembic_version", "transaction_sources"}


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean():
    yield
    with engine.begin() as c:
        tables = [r[0] for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'"))]
        tables = [t for t in tables if t not in KEEP]
        c.execute(text("TRUNCATE " + ", ".join(tables) + " RESTART IDENTITY CASCADE"))
    reset_rate_limits()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


def register(client, email="student@example.com", password="secret123", name="Test Student"):
    r = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": name})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def auth(client):
    data = register(client)
    return {"Authorization": f"Bearer {data['access_token']}"}


@pytest.fixture
def other_auth(client):
    data = register(client, email="intruder@example.com")
    return {"Authorization": f"Bearer {data['access_token']}"}


def now_iso(days_ago: int = 0, hours: int = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago, hours=hours)).isoformat()


def add_txn(client, headers, **kw):
    body = {"amount": "100.00", "direction": "debit", "occurred_at": now_iso(), "counterparty": "Test"}
    body.update(kw)
    r = client.post("/api/transactions", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def add_person(client, headers, name="Rahul", **kw):
    r = client.post("/api/people", json={"name": name, **kw}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def set_balance(client, headers, amount: str, budget: str = "3000", income: str = "3000"):
    r = client.post("/api/onboarding", headers=headers, json={
        "monthly_income": income, "monthly_budget": budget, "current_balance": amount})
    assert r.status_code == 200, r.text
