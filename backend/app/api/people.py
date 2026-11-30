import uuid
from datetime import datetime, time
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.cache import bump_user_version
from app.core.db import get_db
from app.core.errors import Conflict
from app.deps import get_current_user, get_owned, get_user_settings
from app.models import Person, Settlement, Transaction, User, UserSettings
from app.schemas import PersonIn, PersonOut, PersonUpdate, SettleIn, TransactionIn
from app.services import finance
from app.services import transactions as txn_svc
from app.services.planning import today_for

router = APIRouter(prefix="/api/people", tags=["people & settlements"])


def _out(ps: finance.PersonSummary) -> PersonOut:
    o = PersonOut.model_validate(ps.person)
    o.spent_for, o.received_from, o.lent, o.balance = ps.spent_for, ps.received_from, ps.lent, ps.balance
    o.transaction_count, o.last_activity = ps.transaction_count, ps.last_activity
    return o


@router.get("", response_model=list[PersonOut])
def list_people(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_out(p) for p in finance.people_summaries(db, user.id)]


@router.post("", response_model=PersonOut, status_code=201)
def create_person(body: PersonIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = Person(user_id=user.id, **body.model_dump())
    if p.upi_id:
        p.upi_id = p.upi_id.lower()
    db.add(p)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise Conflict("You already have a person with this name")
    return PersonOut.model_validate(p)


@router.get("/{person_id}")
def person_detail(person_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, Person, person_id, user)
    summary = next(s for s in finance.people_summaries(db, user.id) if s.person.id == p.id)
    ledger = finance.person_ledger(db, user.id, p.id)
    ids = [r["transaction_id"] for r in ledger]
    txns = {t.id: t for t in db.scalars(select(Transaction).where(Transaction.id.in_(ids))).unique()} if ids else {}
    for r in ledger:
        t = txns.get(r["transaction_id"])
        r["description"] = (t.description or t.counterparty) if t else None
        r["amount"] = t.amount if t else None
    settlements = list(db.scalars(select(Settlement).where(Settlement.person_id == p.id, Settlement.user_id == user.id)
                                  .order_by(Settlement.settled_on.desc())))
    social = list(db.scalars(select(Transaction).where(
        Transaction.user_id == user.id, Transaction.person_id == p.id, Transaction.nature == "expense")
        .order_by(Transaction.occurred_at.desc()).limit(50)).unique())
    from app.schemas import TransactionOut

    return {
        "person": _out(summary),
        "ledger": ledger,
        "settlements": [{"id": s.id, "amount": s.amount, "direction": s.direction, "settled_on": s.settled_on,
                         "note": s.note, "transaction_id": s.transaction_id} for s in settlements],
        "spending": [TransactionOut.model_validate(t) for t in social],
    }


@router.patch("/{person_id}", response_model=PersonOut)
def update_person(person_id: uuid.UUID, body: PersonUpdate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    p = get_owned(db, Person, person_id, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v.lower() if k == "upi_id" and v else v)
    db.commit()
    bump_user_version(user.id)
    return next(_out(s) for s in finance.people_summaries(db, user.id) if s.person.id == p.id)


@router.delete("/{person_id}", status_code=204)
def delete_person(person_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned(db, Person, person_id, user)
    if finance.person_balances(db, user.id).get(p.id, 0) != 0:
        raise Conflict("This person has an outstanding balance. Settle up or archive them instead.")
    db.delete(p)
    db.commit()
    bump_user_version(user.id)
    return Response(status_code=204)


@router.post("/{person_id}/settle", status_code=201)
def settle(person_id: uuid.UUID, body: SettleIn, user: User = Depends(get_current_user),
           s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    """Record a settle-up. 'received' = they paid me back (reimbursement, not income);
    'paid' = I paid them back (repayment, not spending). Creates the cash
    transaction + a settlement history row atomically."""
    p = get_owned(db, Person, person_id, user)
    day = body.settled_on or today_for(s)
    tz = ZoneInfo(s.timezone)
    txn_in = TransactionIn(
        amount=body.amount, direction="credit" if body.direction == "received" else "debit",
        nature="reimbursement" if body.direction == "received" else "repayment",
        occurred_at=datetime.combine(day, datetime.now(tz).time() if day == today_for(s) else time(12, 0), tz),
        counterparty=p.name, upi_id=p.upi_id, payment_method=body.payment_method, account_id=body.account_id,
        person_id=p.id, purpose="friends" if p.relationship_type != "family" else "family",
        description=body.note or ("Settlement received" if body.direction == "received" else "Settlement paid"),
    )
    txn = txn_svc.create_transaction(db, user, txn_in, source="settlement")
    st = Settlement(user_id=user.id, person_id=p.id, transaction_id=txn.id, amount=body.amount,
                    direction=body.direction, settled_on=day, note=body.note)
    db.add(st)
    db.commit()
    bal = finance.person_balances(db, user.id).get(p.id, 0)
    return {"settlement_id": st.id, "transaction_id": txn.id, "new_balance": bal}
