"""Recurring transaction detection.

Groups the last ~6 months of successful transactions by a normalised
counterparty key and looks for a stable cadence (weekly / monthly / yearly)
with stable amounts. Matches become *suggestions*; the user confirms, edits or
rejects them. Rejected keys are remembered so we don't nag again.
"""
from __future__ import annotations

import re
import statistics
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RecurringTransaction, Transaction
from app.services.planning import advance_due

CADENCES = {"weekly": (6, 8, 7), "monthly": (26, 35, 30), "yearly": (350, 380, 365)}
SUBSCRIPTION_HINTS = ("netflix", "spotify", "hotstar", "youtube", "prime", "icloud", "apple", "jio", "airtel", "gym")


def match_key(t: Transaction) -> str | None:
    base = (t.upi_id or t.counterparty or "").lower()
    base = re.sub(r"[^a-z0-9@.]+", " ", base).strip()
    return base or None


def detect(db: Session, user_id: uuid.UUID, today: date | None = None) -> list[RecurringTransaction]:
    today = today or datetime.now(timezone.utc).date()
    since = datetime.now(timezone.utc) - timedelta(days=400)
    txns = db.scalars(select(Transaction).where(
        Transaction.user_id == user_id, Transaction.status == "success", Transaction.occurred_at >= since,
        Transaction.nature.in_(("expense", "income")),
    ).order_by(Transaction.occurred_at)).unique()
    groups: dict[tuple[str, str], list[Transaction]] = defaultdict(list)
    for t in txns:
        k = match_key(t)
        if k:
            groups[(k, t.direction)].append(t)

    existing = {(r.match_key, r.direction): r for r in db.scalars(
        select(RecurringTransaction).where(RecurringTransaction.user_id == user_id)).unique()}
    found = []
    for (key, direction), items in groups.items():
        if len(items) < 2:
            continue
        # One occurrence per day is enough (several coffees on one day aren't a cadence).
        by_day = {}
        for t in items:
            by_day.setdefault(t.occurred_at.date(), t)
        dates = sorted(by_day)
        if len(dates) < 2:
            continue
        gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
        mean_gap = statistics.mean(gaps)
        cadence = next((c for c, (lo, hi, _) in CADENCES.items() if lo <= mean_gap <= hi), None)
        if cadence is None:
            continue
        if len(gaps) > 1 and statistics.pstdev(gaps) > max(3.0, 0.2 * mean_gap):
            continue
        min_needed = 3 if cadence == "weekly" else 2
        if len(dates) < min_needed:
            continue
        amounts = [by_day[d].amount for d in dates]
        avg = sum(amounts, Decimal("0")) / len(amounts)
        if any(abs(a - avg) > avg * Decimal("0.15") for a in amounts):
            continue
        last = by_day[dates[-1]]
        next_due = advance_due(dates[-1], cadence)
        while next_due < today - timedelta(days=CADENCES[cadence][2]):
            next_due = advance_due(next_due, cadence)
        r = existing.get((key, direction))
        if r is not None:
            if r.status == "rejected":
                continue
            r.last_seen_date = dates[-1]
            r.occurrences = len(dates)
            if r.next_due_date is None or r.next_due_date <= dates[-1]:
                r.next_due_date = next_due
            found.append(r)
            continue
        name = last.counterparty or key
        kind = "income" if direction == "credit" else (
            "subscription" if any(h in key for h in SUBSCRIPTION_HINTS) else "regular")
        r = RecurringTransaction(
            user_id=user_id, name=name, match_key=key, direction=direction,
            expected_amount=avg.quantize(Decimal("0.01")), cadence=cadence, next_due_date=next_due,
            last_seen_date=dates[-1], occurrences=len(dates), status="suggested",
            category_id=last.category_id, kind=kind,
        )
        db.add(r)
        found.append(r)
    db.commit()
    return found


def run_detection_background(user_id: uuid.UUID) -> None:
    """Entry point for FastAPI BackgroundTasks (own session, never raises)."""
    from app.core.db import SessionLocal

    db = SessionLocal()
    try:
        detect(db, user_id)
    except Exception:  # pragma: no cover
        import logging

        logging.getLogger("sentinel.recurring").exception("recurring_detection_failed")
        db.rollback()
    finally:
        db.close()
