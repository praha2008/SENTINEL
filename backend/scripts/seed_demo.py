"""Create (or re-create) a fixed demo login with three months of realistic sample data.

    python -m scripts.seed_demo                       # demo@sentinel.app / SentinelDemo2026
    SENTINEL_DEMO_EMAIL=... SENTINEL_DEMO_PASSWORD=... python -m scripts.seed_demo

The account is flagged is_demo, so the UI labels it as demo data and it can never mix
with real accounts. Re-running wipes and re-seeds it relative to today's date. (The
"Explore the live demo" button creates separate throwaway demo accounts instead.)
"""
import os

from sqlalchemy import delete, select

from app.core.db import SessionLocal
from app.models import User
from app.services import auth as auth_service
from app.services import demo


def main() -> None:
    email = os.environ.get("SENTINEL_DEMO_EMAIL", "demo@sentinel.app").lower()
    password = os.environ.get("SENTINEL_DEMO_PASSWORD", "SentinelDemo2026")
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            if not existing.is_demo:
                raise SystemExit(f"{email} belongs to a real (non-demo) account; refusing to touch it.")
            db.execute(delete(User).where(User.id == existing.id))  # cascades to all their data
            db.commit()
        user = auth_service.register(db, email, password, "Demo Student", is_demo=True)
        demo.seed(db, user)
        db.commit()
    print(f"Demo account ready: {email} / {password}")


if __name__ == "__main__":
    main()
