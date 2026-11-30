"""Accounts, categories, rules."""
import re
import uuid
from datetime import date

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import bump_user_version
from app.core.db import get_db
from app.core.errors import Conflict, ValidationFailed
from app.deps import get_current_user, get_owned, get_user_settings
from app.models import Account, Category, Person, Transaction, TransactionRule, User, UserSettings
from app.schemas import (AccountIn, AccountOut, AccountUpdate, CategoryIn, CategoryOut, CategoryUpdate, RuleIn,
                         RuleOut)
from app.services import finance
from app.services.categorizer import normalise

router = APIRouter(prefix="/api", tags=["accounts & categories"])


# ---------------------------------------------------------------- accounts
@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
                  db: Session = Depends(get_db)):
    out = []
    for b in finance.account_balances(db, user.id, s.timezone):
        a = AccountOut.model_validate(b.account)
        a.balance = b.balance
        out.append(a)
    return out


@router.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(body: AccountIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    data["opening_date"] = data["opening_date"] or date.today()
    if data["is_default"]:
        for a in db.scalars(select(Account).where(Account.user_id == user.id)):
            a.is_default = False
    acc = Account(user_id=user.id, **data)
    db.add(acc)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise Conflict("An account with these last digits already exists")
    bump_user_version(user.id)
    out = AccountOut.model_validate(acc)
    out.balance = acc.opening_balance
    return out


@router.patch("/accounts/{account_id}", response_model=AccountOut)
def update_account(account_id: uuid.UUID, body: AccountUpdate, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    acc = get_owned(db, Account, account_id, user)
    data = body.model_dump(exclude_unset=True)
    if data.get("is_default"):
        for a in db.scalars(select(Account).where(Account.user_id == user.id)):
            a.is_default = False
    for k, v in data.items():
        setattr(acc, k, v)
    db.commit()
    bump_user_version(user.id)
    return acc


@router.delete("/accounts/{account_id}", status_code=204)
def delete_account(account_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acc = get_owned(db, Account, account_id, user)
    in_use = db.scalar(select(Transaction.id).where(Transaction.account_id == acc.id).limit(1))
    if in_use:
        acc.is_archived = True  # keep history intact; archived accounts are hidden
    else:
        db.delete(acc)
    db.commit()
    bump_user_version(user.id)
    return Response(status_code=204)


# -------------------------------------------------------------- categories
@router.get("/categories", response_model=list[CategoryOut])
def list_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Category).where(Category.user_id == user.id)
                           .order_by(Category.is_system.desc(), Category.name)))


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    slug = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")[:40] or "custom"
    if db.scalar(select(Category).where(Category.user_id == user.id, Category.slug == slug)):
        raise Conflict("A category with this name already exists")
    if body.parent_id:
        get_owned(db, Category, body.parent_id, user)
    c = Category(user_id=user.id, slug=slug, is_system=False, **body.model_dump())
    db.add(c)
    db.commit()
    return c


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: uuid.UUID, body: CategoryUpdate, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    c = get_owned(db, Category, category_id, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    bump_user_version(user.id)
    return c


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = get_owned(db, Category, category_id, user)
    if c.is_system:
        raise ValidationFailed("Built-in categories can be archived but not deleted")
    other = db.scalar(select(Category).where(Category.user_id == user.id, Category.slug == "other"))
    from sqlalchemy import update

    db.execute(update(Transaction).where(Transaction.category_id == c.id)
               .values(category_id=other.id if other else None))
    db.delete(c)
    db.commit()
    bump_user_version(user.id)
    return Response(status_code=204)


# ------------------------------------------------------------------- rules
@router.get("/rules", response_model=list[RuleOut])
def list_rules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(TransactionRule).where(TransactionRule.user_id == user.id)
                           .order_by(TransactionRule.created_at.desc())))


@router.post("/rules", response_model=RuleOut, status_code=201)
def create_rule(body: RuleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.category_id:
        get_owned(db, Category, body.category_id, user)
    if body.person_id:
        get_owned(db, Person, body.person_id, user)
    pattern = normalise(body.pattern)
    rule = db.scalar(select(TransactionRule).where(TransactionRule.user_id == user.id,
                                                   TransactionRule.match_type == body.match_type,
                                                   TransactionRule.pattern == pattern))
    if rule is None:
        rule = TransactionRule(user_id=user.id, match_type=body.match_type, pattern=pattern, origin="user")
        db.add(rule)
    rule.category_id, rule.purpose, rule.person_id = body.category_id, body.purpose, body.person_id
    db.commit()
    return rule


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(get_owned(db, TransactionRule, rule_id, user))
    db.commit()
    return Response(status_code=204)
