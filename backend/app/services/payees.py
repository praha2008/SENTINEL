"""Remembered payee names.

Bank messages name the same shop differently ("GEETHAM REST PVT", "geetham.rest@okicici").
When the user renames a payee once, we remember it:

* by UPI id when the payment has one (exact and reliable), otherwise
* by the normalised name from the message.

Future captured payments to that payee get the user's name automatically, and the
rename is applied to earlier payments to the same payee so history reads the same.
If the user never renames a payee, the name from the message is kept as is.
"""
from __future__ import annotations

import uuid

from sqlalchemy import and_, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import PayeeAlias, Transaction
from app.services.categorizer import normalise

T = Transaction


def _key(upi_id: str | None, counterparty: str | None) -> tuple[str, str] | None:
    if upi_id and upi_id.strip():
        return "upi", upi_id.strip().lower()
    name = normalise(counterparty)
    return ("name", name[:160]) if name else None


def lookup(db: Session, user_id: uuid.UUID, upi_id: str | None, counterparty: str | None) -> str | None:
    """The user's name for this payee, if they gave one. UPI id wins over name."""
    candidates = []
    if upi_id and upi_id.strip():
        candidates.append(("upi", upi_id.strip().lower()))
    name = normalise(counterparty)
    if name:
        candidates.append(("name", name[:160]))
    for match_type, pattern in candidates:
        hit = db.scalar(select(PayeeAlias.display_name).where(
            PayeeAlias.user_id == user_id, PayeeAlias.match_type == match_type, PayeeAlias.pattern == pattern))
        if hit:
            return hit
    return None


def apply(db: Session, user_id: uuid.UUID, txn: Transaction) -> None:
    name = lookup(db, user_id, txn.upi_id, txn.counterparty)
    if name:
        txn.counterparty = name


def remember(db: Session, user_id: uuid.UUID, upi_id: str | None, old_name: str | None, new_name: str) -> int:
    """Store the rename and apply it to earlier payments to the same payee.
    Returns how many other transactions were renamed. Caller commits."""
    key = _key(upi_id, old_name)
    new_name = new_name.strip()[:120]
    if key is None or not new_name:
        return 0
    match_type, pattern = key
    db.execute(
        insert(PayeeAlias)
        .values(id=uuid.uuid4(), user_id=user_id, match_type=match_type, pattern=pattern, display_name=new_name)
        .on_conflict_do_update(constraint="uq_payee_alias", set_={"display_name": new_name, "updated_at": func.now()})
    )
    if match_type == "upi":
        same = func.lower(T.upi_id) == pattern
    else:
        same = and_(T.upi_id.is_(None), func.lower(T.counterparty) == pattern)
    res = db.execute(update(T).where(T.user_id == user_id, same, T.counterparty.is_distinct_from(new_name))
                     .values(counterparty=new_name))
    return res.rowcount or 0
