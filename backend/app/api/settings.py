"""Settings, onboarding, privacy (data export + account deletion)."""
import json
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.cache import bump_user_version
from app.core.db import get_db
from app.core.errors import Forbidden
from app.core.security import verify_password
from app.deps import get_current_user, get_user_settings
from app.core.db import Base
from app.models import (Account, Budget, Category, NotificationEvent, PayeeAlias, Person, RecurringTransaction,
                        SavingsGoal, Settlement, Transaction, TransactionRule, User, UserSettings)
from app.schemas import OnboardingIn, SettingsOut, SettingsUpdate
from app.services.auth import bootstrap_user
from app.services.transactions import default_account

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings", response_model=SettingsOut)
def get_settings_(s: UserSettings = Depends(get_user_settings)):
    return s


@router.patch("/settings", response_model=SettingsOut)
def update_settings(body: SettingsUpdate, s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    if "ingestion_consent" in data:
        s.ingestion_consent_at = datetime.now(timezone.utc) if data["ingestion_consent"] else None
    for k, v in data.items():
        if v is not None:
            setattr(s, k, v)
    db.commit()
    bump_user_version(s.user_id)
    return s


@router.post("/onboarding", response_model=SettingsOut)
def onboarding(body: OnboardingIn, user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
               db: Session = Depends(get_db)):
    """First-run setup: income, budget and current balance. Nothing is hardcoded."""
    s.expected_monthly_income = body.monthly_income
    s.emergency_reserve = body.emergency_reserve
    s.budget_cycle_start_day = body.budget_cycle_start_day
    s.currency = body.currency.upper()
    s.onboarded = True
    acc = default_account(db, user.id)
    acc.name = body.account_name
    acc.opening_balance = body.current_balance
    from app.services.planning import today_for

    acc.opening_date = today_for(s)
    existing = db.scalar(select(Budget).where(Budget.user_id == user.id, Budget.category_id.is_(None)))
    if existing:
        existing.amount = body.monthly_budget
    elif body.monthly_budget > 0:
        db.add(Budget(user_id=user.id, name="Monthly budget", period_type="monthly", amount=body.monthly_budget))
    db.commit()
    bump_user_version(user.id)
    return s


def _row(obj) -> dict:
    out = {}
    for c in obj.__table__.columns:
        v = getattr(obj, c.key)
        if c.key in ("password_hash", "token_hash", "content_hash"):
            continue
        out[c.key] = str(v) if isinstance(v, (Decimal, datetime, date)) or hasattr(v, "hex") else v
    return out


@router.get("/privacy/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Full JSON export of everything we store about the user (data portability)."""
    data = {"exported_at": datetime.now(timezone.utc).isoformat(), "user": _row(user),
            "settings": _row(db.get(UserSettings, user.id))}
    for name, model in [("accounts", Account), ("categories", Category), ("people", Person),
                        ("transactions", Transaction), ("budgets", Budget), ("goals", SavingsGoal),
                        ("recurring", RecurringTransaction), ("rules", TransactionRule),
                        ("settlements", Settlement), ("ingestion_events", NotificationEvent),
                        ("payee_names", PayeeAlias)]:
        data[name] = [_row(o) for o in db.scalars(select(model).where(model.user_id == user.id)).unique()]
    for g, gd in zip(db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user.id)).unique(), data["goals"]):
        gd["contributions"] = [_row(c) for c in g.contributions]
    return Response(json.dumps(data, indent=2, default=str), media_type="application/json",
                    headers={"Content-Disposition": "attachment; filename=sentinel-export.json"})


@router.post("/privacy/delete-account", status_code=204)
def delete_account(body: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Permanently delete the account and all financial data (cascades)."""
    if not user.is_demo and not verify_password(str(body.get("password", "")), user.password_hash):
        raise Forbidden("Password confirmation failed")
    db.delete(user)
    db.commit()
    return Response(status_code=204)


# Sign-in data survives a reset; everything else the user owns is wiped.
_KEEP_ON_RESET = {"users", "refresh_tokens", "password_reset_tokens"}


@router.post("/privacy/reset", status_code=204)
def reset_all_data(body: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Start over: delete every record (transactions, people, budgets, goals, rules...) but keep
    the account and its sign-in. Settings go back to defaults and setup runs again."""
    if not user.is_demo and not verify_password(str(body.get("password", "")), user.password_hash):
        raise Forbidden("Password confirmation failed")
    # Children before parents (reverse dependency order), so foreign keys never block a delete.
    for table in reversed(Base.metadata.sorted_tables):
        if table.name not in _KEEP_ON_RESET and "user_id" in table.c:
            db.execute(delete(table).where(table.c.user_id == user.id))
    db.flush()
    bootstrap_user(db, user)  # fresh settings (not onboarded), default categories, primary account
    db.commit()
    bump_user_version(user.id)
    return Response(status_code=204)
