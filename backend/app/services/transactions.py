"""Transaction write/read service: create, update, delete, list, bulk, CSV export."""
from __future__ import annotations

import csv
import io
import math
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import asc, delete, desc, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.cache import bump_user_version
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models import Account, Category, ExpenseSplit, Person, Transaction, User, UserSettings
from app.schemas import BulkAction, TransactionIn, TransactionUpdate
from app.services import finance, payees
from app.services.categorizer import REVIEW_THRESHOLD, Categorizer, learn_from_correction, normalise

T = Transaction


# ------------------------------------------------------------------ helpers
def default_account(db: Session, user_id: uuid.UUID) -> Account:
    acc = db.scalar(
        select(Account)
        .where(Account.user_id == user_id, Account.is_archived.is_(False))
        .order_by(Account.is_default.desc(), Account.created_at)
    )
    if acc is None:
        acc = Account(user_id=user_id, name="Primary account", kind="bank", opening_balance=Decimal("0"),
                      opening_date=date(2000, 1, 1), is_default=True)
        db.add(acc)
        db.flush()
    return acc


def _owned(db: Session, model, obj_id, user_id, label: str):
    if obj_id is None:
        return None
    obj = db.scalar(select(model).where(model.id == obj_id, model.user_id == user_id))
    if obj is None:
        raise ValidationFailed(f"{label} not found")
    return obj


def _validate_refs(db: Session, user_id: uuid.UUID, data: dict) -> None:
    """Every foreign id in the payload must belong to the same user (prevents
    attaching someone else's category/person/account to my transaction)."""
    _owned(db, Account, data.get("account_id"), user_id, "Account")
    _owned(db, Category, data.get("category_id"), user_id, "Category")
    _owned(db, Person, data.get("person_id"), user_id, "Person")
    _owned(db, Person, data.get("paid_by_person_id"), user_id, "Paid-by person")
    _owned(db, Transaction, data.get("related_transaction_id"), user_id, "Related transaction")
    for s in data.get("splits") or []:
        _owned(db, Person, s["person_id"] if isinstance(s, dict) else s.person_id, user_id, "Split person")


def _apply_splits(txn: Transaction, splits) -> None:
    txn.splits.clear()
    for s in splits or []:
        d = s if isinstance(s, dict) else s.model_dump()
        txn.splits.append(ExpenseSplit(person_id=d["person_id"], share_amount=d["share_amount"]))


def _commit(db: Session, user_id: uuid.UUID) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        msg = str(e.orig)
        if "uq_txn_user_ref_dir" in msg:
            raise Conflict("A transaction with this reference number already exists (duplicate).")
        if "uq_txn_user_dedupe" in msg:
            raise Conflict("This transaction looks like a duplicate of an existing one.")
        raise ValidationFailed("Transaction violates a data constraint.")
    bump_user_version(user_id)


def auto_classify(db: Session, user_id: uuid.UUID, txn: Transaction, categorizer: Categorizer | None = None,
                  keep_purpose: bool = False) -> None:
    """Fill category/purpose/person + confidence for a transaction lacking a category."""
    c = categorizer or Categorizer(db, user_id)
    if txn.nature in ("loan_given", "borrowed", "repayment", "reimbursement", "transfer_in", "transfer_out"):
        slug = "transfers"
        txn.category_id = c.category_id(slug)
        txn.confidence = Decimal("1")
        return
    result = c.classify(direction=txn.direction, counterparty=txn.counterparty, upi_id=txn.upi_id,
                        description=txn.description)
    txn.category_id = c.category_id(result.category_slug)
    if result.purpose and not keep_purpose:
        txn.purpose = result.purpose
    if result.person_id and txn.person_id is None:
        txn.person_id = result.person_id
    txn.confidence = Decimal(str(round(result.confidence, 3)))
    if txn.direction == "debit" and txn.person_id is None:
        merchant = c.merchant_for(txn.counterparty, txn.upi_id, txn.category_id)
        if merchant is not None:
            txn.merchant_id = merchant.id
    if result.rule_id:
        from app.models import TransactionRule

        db.execute(update(TransactionRule).where(TransactionRule.id == result.rule_id)
                   .values(hit_count=TransactionRule.hit_count + 1))


# --------------------------------------------------------------------- create
def create_transaction(db: Session, user: User, payload: TransactionIn, source: str = "manual") -> Transaction:
    data = payload.model_dump()
    _validate_refs(db, user.id, data)
    splits = data.pop("splits")
    if data["account_id"] is None and data.get("paid_by_person_id") is None:
        data["account_id"] = default_account(db, user.id).id
    if data["occurred_at"].tzinfo is None:
        raise ValidationFailed("occurred_at must include a timezone offset")
    txn = Transaction(user_id=user.id, source=source, is_demo=user.is_demo, **data)
    if source not in ("manual", "settlement"):
        payees.apply(db, user.id, txn)  # imported rows get the user's remembered payee names
    if txn.category_id is None:
        auto_classify(db, user.id, txn, keep_purpose="purpose" in payload.model_fields_set)
        txn.verification_status = "needs_review" if float(txn.confidence) < REVIEW_THRESHOLD else "auto"
    else:
        txn.confidence = Decimal("1")
        txn.verification_status = "verified"
    _apply_splits(txn, splits)
    db.add(txn)
    _commit(db, user.id)
    db.refresh(txn)
    return txn


# --------------------------------------------------------------------- update
UPDATABLE = set(TransactionIn.model_fields)


def update_transaction(db: Session, user: User, txn: Transaction, payload: TransactionUpdate) -> Transaction:
    changes = payload.model_dump(exclude_unset=True)
    learn = changes.pop("learn", True)
    apply_similar = changes.pop("apply_to_similar", False)
    verification = changes.pop("verification_status", None)

    current = {f: getattr(txn, f) for f in UPDATABLE if f != "splits"}
    current["splits"] = [{"person_id": s.person_id, "share_amount": s.share_amount} for s in txn.splits]
    merged = {**current, **changes}
    if "direction" in changes and "nature" not in changes:
        merged["nature"] = None  # re-derive default nature for the new direction
    try:
        validated = TransactionIn(**merged)
    except Exception as e:  # pydantic ValidationError -> 422 with message
        raise ValidationFailed(str(e).split("\n", 1)[-1][:400])
    data = validated.model_dump()
    _validate_refs(db, user.id, data)

    old_counterparty = txn.counterparty
    renamed = ("counterparty" in changes and changes["counterparty"]
               and (changes["counterparty"] or "").strip() != (old_counterparty or "").strip())
    category_changed = "category_id" in changes and changes["category_id"] != txn.category_id
    purpose_changed = "purpose" in changes and changes["purpose"] != txn.purpose
    person_changed = "person_id" in changes and changes["person_id"] != txn.person_id

    splits = data.pop("splits")
    for k, v in data.items():
        setattr(txn, k, v)
    if "splits" in changes or "my_share" in changes:
        _apply_splits(txn, splits)

    if category_changed or purpose_changed or person_changed:
        txn.verification_status = "verified"
        txn.confidence = Decimal("1")
        if learn and txn.nature in ("expense", "income"):
            learn_from_correction(
                db, user.id, upi_id=txn.upi_id, counterparty=txn.counterparty,
                category_id=txn.category_id if category_changed else None,
                purpose=txn.purpose if purpose_changed else None,
                person_id=txn.person_id if person_changed else None,
            )
            if apply_similar:
                _apply_to_similar(db, user.id, txn)
    if renamed and learn:
        # "Call this payee Geetham from now on" - also renames earlier payments to them.
        payees.remember(db, user.id, txn.upi_id, old_counterparty, txn.counterparty)
    if verification:
        txn.verification_status = verification
    _commit(db, user.id)
    db.refresh(txn)
    return txn


def _apply_to_similar(db: Session, user_id: uuid.UUID, txn: Transaction) -> int:
    cond = [T.user_id == user_id, T.id != txn.id, T.verification_status != "verified", T.direction == txn.direction]
    if txn.upi_id:
        cond.append(func.lower(T.upi_id) == normalise(txn.upi_id))
    elif txn.counterparty:
        cond.append(func.lower(T.counterparty) == normalise(txn.counterparty))
    else:
        return 0
    res = db.execute(
        update(T).where(*cond).values(category_id=txn.category_id, purpose=txn.purpose, person_id=txn.person_id,
                                      verification_status="verified", confidence=Decimal("1"))
    )
    return res.rowcount or 0


def delete_transaction(db: Session, user: User, txn: Transaction) -> None:
    # Refunds pointing at this transaction keep existing but lose the link (FK SET NULL).
    db.delete(txn)
    _commit(db, user.id)


# ----------------------------------------------------------------------- list
SORTS = {
    "date": T.occurred_at,
    "amount": T.amount,
    "counterparty": T.counterparty,
    "created": T.created_at,
}


def list_filters(user_id: uuid.UUID, *, q=None, start=None, end=None, category_id=None, direction=None,
                 payment_method=None, person_id=None, purpose=None, status=None, verification=None,
                 min_amount=None, max_amount=None, tag=None, account_id=None, source=None, nature=None,
                 tz="Asia/Kolkata"):
    conds = [T.user_id == user_id]
    if q:
        conds.append(finance.search_condition(q))
    if start or end:
        s, e = finance.day_bounds(start or date(1970, 1, 1), end or date(2999, 12, 31), tz)
        conds += [T.occurred_at >= s, T.occurred_at < e]
    if category_id:
        conds.append(T.category_id == category_id)
    if direction:
        conds.append(T.direction == direction)
    if payment_method:
        conds.append(T.payment_method == payment_method)
    if person_id:
        conds.append((T.person_id == person_id) | (T.paid_by_person_id == person_id)
                     | T.id.in_(select(ExpenseSplit.transaction_id).where(ExpenseSplit.person_id == person_id)))
    if purpose:
        conds.append(T.purpose == purpose)
    if status:
        conds.append(T.status == status)
    if verification:
        conds.append(T.verification_status == verification)
    if min_amount is not None:
        conds.append(T.amount >= min_amount)
    if max_amount is not None:
        conds.append(T.amount <= max_amount)
    if tag:
        conds.append(T.tags.any(tag.lower()))
    if account_id:
        conds.append(T.account_id == account_id)
    if source:
        conds.append(T.source == source)
    if nature:
        conds.append(T.nature == nature)
    return conds


def list_transactions(db: Session, user_id: uuid.UUID, *, page: int = 1, page_size: int = 25,
                      sort: str = "date", order: str = "desc", **filters):
    conds = list_filters(user_id, **filters)
    total = db.scalar(select(func.count()).select_from(T).where(*conds)) or 0
    col = SORTS.get(sort, T.occurred_at)
    direction = desc if order == "desc" else asc
    items = list(
        db.scalars(
            select(T).where(*conds).order_by(direction(col).nulls_last(), desc(T.created_at))
            .offset((page - 1) * page_size).limit(page_size)
        ).unique()
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size,
            "pages": max(1, math.ceil(total / page_size))}


# ----------------------------------------------------------------------- bulk
def bulk_action(db: Session, user: User, action: BulkAction) -> int:
    owned_ids = list(db.scalars(select(T.id).where(T.user_id == user.id, T.id.in_(action.ids))))
    if not owned_ids:
        raise NotFound("No matching transactions")
    if action.action == "delete":
        n = db.execute(delete(T).where(T.id.in_(owned_ids))).rowcount
    elif action.action == "categorize":
        if not action.category_id:
            raise ValidationFailed("category_id is required")
        _owned(db, Category, action.category_id, user.id, "Category")
        n = db.execute(update(T).where(T.id.in_(owned_ids)).values(
            category_id=action.category_id, verification_status="verified", confidence=Decimal("1"))).rowcount
    elif action.action == "set_purpose":
        if not action.purpose:
            raise ValidationFailed("purpose is required")
        n = db.execute(update(T).where(T.id.in_(owned_ids), T.nature == "expense").values(purpose=action.purpose)).rowcount
    elif action.action == "verify":
        n = db.execute(update(T).where(T.id.in_(owned_ids)).values(verification_status="verified")).rowcount
    else:  # add_tag
        if not action.tag:
            raise ValidationFailed("tag is required")
        tag = action.tag.strip().lower()
        n = db.execute(update(T).where(T.id.in_(owned_ids), ~T.tags.any(tag))
                       .values(tags=func.array_append(T.tags, tag))).rowcount
    _commit(db, user.id)
    return n or 0


# --------------------------------------------------------------------- export
EXPORT_COLUMNS = ["id", "date", "time", "amount", "direction", "nature", "status", "counterparty", "upi_id",
                  "payment_method", "account", "category", "subcategory", "purpose", "person", "my_share",
                  "description", "reference_number", "source", "tags", "notes", "confidence", "verification_status"]


def export_csv(db: Session, user_id: uuid.UUID, settings: UserSettings, **filters) -> str:
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(settings.timezone)
    conds = list_filters(user_id, tz=settings.timezone, **filters)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(EXPORT_COLUMNS)
    for t in db.scalars(select(T).where(*conds).order_by(T.occurred_at)).unique():
        local = t.occurred_at.astimezone(tz)
        w.writerow([
            t.id, local.date().isoformat(), local.strftime("%H:%M"), t.amount, t.direction, t.nature, t.status,
            t.counterparty or "", t.upi_id or "", t.payment_method, t.account.name if t.account else "",
            t.category.name if t.category else "", t.subcategory or "", t.purpose,
            t.person.name if t.person else "", t.my_share if t.my_share is not None else "",
            _csv_safe(t.description), t.reference_number or "", t.source, ";".join(t.tags or []),
            _csv_safe(t.notes), t.confidence, t.verification_status,
        ])
    return buf.getvalue()


def _csv_safe(v: str | None) -> str:
    """Neutralise CSV/formula injection when the file is opened in Excel."""
    if not v:
        return ""
    return "'" + v if v[0] in "=+-@\t\r" else v
