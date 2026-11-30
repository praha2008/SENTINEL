"""The "money guide": short, plain-language advice at the moments that matter.

* ``spend_check``   - before paying (Scan & Pay): what you'll still have after this payment.
* ``spend_nudges``  - after a spend is recorded: pace, budget and what you still owe.
* ``reminders``     - open balances with friends that are due for a reminder.
* ``answer_capture`` - the Yes / No buttons on the "You spent ₹20 at X, right?" notification.

Every figure comes from ``planning.safe_to_spend`` and ``finance`` (the single source of
money semantics). Messages are fixed templates filled with those figures: nothing here
guesses or generates numbers.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import bump_user_version
from app.core.errors import NotFound, ValidationFailed
from app.models import NotificationEvent, Person, Transaction, User, UserSettings
from app.services import finance, planning

ZERO = Decimal("0")
SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}


def money(amount: Decimal, currency: str = "INR") -> str:
    """₹1,23,456 style for INR (Indian digit grouping), 1,234 style otherwise. Paise are
    shown only when present, so messages read naturally ("₹20", "₹12.50")."""
    a = Decimal(amount).quantize(Decimal("0.01"), ROUND_HALF_UP)
    sign = "-" if a < 0 else ""
    a = abs(a)
    whole, frac = f"{a:.2f}".split(".")
    if currency == "INR" and len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    elif len(whole) > 3:
        whole = f"{int(whole):,}"
    text = whole if frac == "00" else f"{whole}.{frac}"
    return f"{sign}{SYMBOLS.get(currency, currency + ' ')}{text}"


def _people_i_owe(db: Session, user_id: uuid.UUID) -> list[tuple[Person, Decimal]]:
    bal = finance.person_balances(db, user_id)
    owe = [(pid, -v) for pid, v in bal.items() if v < 0]
    if not owe:
        return []
    people = {p.id: p for p in db.scalars(select(Person).where(Person.id.in_([pid for pid, _ in owe])))}
    return sorted(((people[pid], amt) for pid, amt in owe if pid in people), key=lambda x: -x[1])


def _owe_text(owed: list[tuple[Person, Decimal]], cur: str) -> str:
    if len(owed) == 1:
        return f"{owed[0][0].name} {money(owed[0][1], cur)}"
    total = sum((a for _, a in owed), ZERO)
    names = ", ".join(p.name for p, _ in owed[:2]) + (" and others" if len(owed) > 2 else "")
    return f"{money(total, cur)} in total ({names})"


# ------------------------------------------------------------------ before paying
def spend_check(db: Session, user: User, settings: UserSettings, amount: Decimal,
                upi_id: str | None = None, person_id: uuid.UUID | None = None) -> dict:
    """What happens to my month if I pay ``amount`` now?

    "Left after" is the smaller of two views, so the answer is never optimistic:
      * budget view: this period's budget (plus rollover) minus what I've spent, and
      * cash view: money I hold minus bills due, emergency reserve, goal savings and
        what I owe friends (that cash is already promised to someone).
    """
    cur = settings.currency
    sts = planning.safe_to_spend(db, user.id, settings)
    owed = _people_i_owe(db, user.id)
    i_owe = sum((a for _, a in owed), ZERO)

    views = [v for v in (sts["budget_remaining"], sts["available"]) if v is not None]
    left_now = min(views)
    left_after = left_now - amount
    days = sts["days_remaining"]
    per_day_after = (max(left_after, ZERO) / days).quantize(Decimal("1"), ROUND_HALF_UP) if days else ZERO

    if amount <= sts["daily_allowance"]:
        verdict = "ok"
    elif left_after >= 0:
        verdict = "tight"
    else:
        verdict = "over"

    payee = None
    if person_id is not None:
        payee = db.scalar(select(Person).where(Person.id == person_id, Person.user_id == user.id))
    elif upi_id:
        payee = db.scalar(select(Person).where(Person.user_id == user.id, Person.upi_id == upi_id.strip().lower()))

    msgs: list[dict] = []
    payee_owed = next((a for p, a in owed if payee is not None and p.id == payee.id), None)
    if payee_owed:
        msgs.append({"level": "info", "text": f"You owe {payee.name} {money(payee_owed, cur)}. If this pays them "
                                              f"back, save it as a settlement so it doesn't count as spending."})
    if verdict == "ok":
        msgs.append({"level": "good", "text": f"Fine. That's within today's safe amount of "
                                              f"{money(sts['daily_allowance'], cur)}."})
    elif verdict == "tight":
        msgs.append({"level": "warn", "text": f"That's more than today's safe amount "
                                              f"({money(sts['daily_allowance'], cur)}). You'll have "
                                              f"{money(per_day_after, cur)} a day for the remaining {days} days."})
    else:
        msgs.append({"level": "bad", "text": f"This takes you {money(-left_after, cur)} past what you can spend "
                                             f"this month."})
    if owed and not payee_owed:
        msgs.append({"level": "info", "text": f"Remember, you still owe {_owe_text(owed, cur)}. "
                                              f"That's already set aside."})

    return {
        "amount": amount,
        "limit": sts["effective_budget"],
        "spent": sts["spent_this_period"],
        "budget_left": sts["budget_remaining"],
        "cash_free": sts["available"],
        "you_owe": i_owe,
        "owe_to": [{"id": p.id, "name": p.name, "amount": a} for p, a in owed],
        "left_now": left_now,
        "left_after": left_after,
        "days_remaining": days,
        "per_day_after": per_day_after,
        "safe_today": sts["daily_allowance"],
        "verdict": verdict,
        "payee": {"id": payee.id, "name": payee.name, "upi_id": payee.upi_id} if payee else None,
        "messages": msgs,
    }


# ------------------------------------------------------------------ after a spend
def spend_nudges(db: Session, user: User, settings: UserSettings, just_spent: Decimal | None = None) -> list[dict]:
    """One to three short messages about where the month stands right now."""
    cur = settings.currency
    sts = planning.safe_to_spend(db, user.id, settings)
    owed = _people_i_owe(db, user.id)
    out: list[dict] = []
    limit, left, days = sts["effective_budget"], sts["budget_remaining"], sts["days_remaining"]
    if limit is not None and left is not None:
        if left < 0:
            out.append({"level": "bad", "text": f"You're {money(-left, cur)} over your {money(limit, cur)} limit "
                                                f"for this month."})
        else:
            out.append({"level": "good" if sts["pace_status"] == "on_track" else "warn",
                        "text": f"{money(left, cur)} left of {money(limit, cur)}"
                                + (f" for {days} days ({money(sts['daily_allowance'], cur)} a day)." if days else ".")})
        if sts["pace_status"] == "ahead_of_pace":
            out.append({"level": "warn", "text": "You're spending faster than your plan for this point in "
                                                 "the month."})
    if owed:
        lead = "And you already owe" if just_spent else "You still owe"
        out.append({"level": "warn" if sts["pace_status"] != "on_track" else "info",
                    "text": f"{lead} {_owe_text(owed, cur)}."})
    return out


# ------------------------------------------------------------------ reminders
def reminders(db: Session, user: User, settings: UserSettings, now: datetime | None = None) -> dict:
    """Open balances with people. ``due`` are the ones whose reminder interval has passed."""
    now = now or datetime.now(timezone.utc)
    cur = settings.currency
    bal = finance.person_balances(db, user.id)
    people = db.scalars(select(Person).where(Person.user_id == user.id, Person.is_archived.is_(False))).all()
    outstanding, due = [], []
    for p in people:
        b = bal.get(p.id, ZERO)
        if b == 0:
            continue
        i_owe = b < 0
        item = {
            "person_id": p.id, "name": p.name, "upi_id": p.upi_id, "amount": abs(b),
            "direction": "i_owe" if i_owe else "they_owe",
            "text": (f"You still owe {p.name} {money(-b, cur)}." if i_owe
                     else f"{p.name} still owes you {money(b, cur)}."),
            "remind_every_days": p.remind_every_days, "last_reminded_at": p.last_reminded_at,
        }
        outstanding.append(item)
        if p.remind_every_days and (p.last_reminded_at is None
                                    or now - p.last_reminded_at >= timedelta(days=p.remind_every_days)):
            due.append(item)
    key = lambda x: (x["direction"] != "i_owe", -x["amount"])  # noqa: E731 - debts I owe first
    return {"due": sorted(due, key=key), "outstanding": sorted(outstanding, key=key)}


def mark_reminded(db: Session, user: User, person_id: uuid.UUID, now: datetime | None = None) -> None:
    p = db.scalar(select(Person).where(Person.id == person_id, Person.user_id == user.id))
    if p is None:
        raise NotFound("Person not found")
    p.last_reminded_at = now or datetime.now(timezone.utc)
    db.commit()


# ------------------------------------------------------------------ Yes / No on a captured payment
def pending_captures(db: Session, user: User, days: int = 14) -> list[dict]:
    """Captured payments the user hasn't answered yet (newest first)."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.execute(
        select(NotificationEvent, Transaction)
        .join(Transaction, Transaction.id == NotificationEvent.transaction_id)
        .where(NotificationEvent.user_id == user.id, NotificationEvent.status == "created",
               NotificationEvent.received_at >= since, Transaction.verification_status != "verified")
        .order_by(NotificationEvent.received_at.desc())
    ).all()
    return [{"event_id": ev.id, "transaction_id": t.id, "amount": t.amount, "direction": t.direction,
             "counterparty": t.counterparty, "occurred_at": t.occurred_at, "channel": ev.channel}
            for ev, t in rows]


def question_for(txn: Transaction, currency: str) -> str:
    """The notification text, e.g. "You spent ₹20 at Ravi Stores, right?"."""
    who = txn.counterparty or "someone"
    if txn.direction == "debit":
        return f"You spent {money(txn.amount, currency)} at {who}, right?"
    return f"You received {money(txn.amount, currency)} from {who}, right?"


def answer_capture(db: Session, user: User, settings: UserSettings, event_id: uuid.UUID, answer: str) -> dict:
    """Yes keeps the payment and marks it confirmed. No removes it.

    Captured payments are recorded as soon as the message arrives, so a notification the
    user never answers still counts (the budget stays honest). The answer only confirms
    or undoes it."""
    ev = db.scalar(select(NotificationEvent).where(NotificationEvent.id == event_id,
                                                   NotificationEvent.user_id == user.id))
    if ev is None:
        raise NotFound("Captured message not found")
    if ev.status != "created" or ev.transaction_id is None:
        raise ValidationFailed("This payment was already answered")
    txn = db.get(Transaction, ev.transaction_id)
    if answer == "yes":
        txn.verification_status = "verified"
        ev.reason = "Confirmed from notification"
        db.commit()
        bump_user_version(user.id)
        spent = txn.amount if txn.direction == "debit" and txn.nature == "expense" else None
        return {"status": "confirmed", "transaction_id": txn.id,
                "messages": spend_nudges(db, user, settings, just_spent=spent)}
    db.delete(txn)
    ev.status = "rejected"
    ev.transaction_id = None
    ev.reason = "User said this wasn't their payment"
    db.commit()
    bump_user_version(user.id)
    return {"status": "removed", "transaction_id": None, "messages": []}
