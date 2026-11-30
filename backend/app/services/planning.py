"""Glue between the database and the pure budget engine: evaluates budgets for
their current period, gathers reserved commitments and builds the
safe-to-spend snapshot used by the dashboard, insights and the assistant."""
from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Budget, RecurringTransaction, SavingsGoal, UserSettings
from app.services import budget_engine as E
from app.services import finance

ZERO = Decimal("0")


def today_for(settings: UserSettings, now: datetime | None = None) -> date:
    return (now or datetime.now(ZoneInfo(settings.timezone))).astimezone(ZoneInfo(settings.timezone)).date()


def budget_period(b: Budget, settings: UserSettings, today: date) -> tuple[date, date]:
    return E.period_for(b.period_type, today, cycle_start_day=settings.budget_cycle_start_day,
                        custom_start=b.start_date, custom_end=b.end_date)


def _spent(db: Session, user_id: uuid.UUID, b: Budget, start: date, end: date, tz: str) -> Decimal:
    s, e = finance.day_bounds(start, end, tz)
    return finance.net_spending(db, user_id, s, e, b.category_id)


def evaluate_budget(db: Session, user_id: uuid.UUID, b: Budget, settings: UserSettings, today: date) -> dict:
    tz = settings.timezone
    try:
        start, end = budget_period(b, settings, today)
    except ValueError:
        return {"period_start": None, "period_end": None, "spent": ZERO, "remaining": b.amount,
                "utilization": 0.0, "status": "invalid", "carried_over": ZERO}
    spent = _spent(db, user_id, b, start, end, tz)
    carried = ZERO
    if b.rollover and b.period_type != "custom":
        prev_end = start - timedelta(days=1)
        p_start, p_end = budget_period(b, settings, prev_end)
        # Only roll over periods after the budget was created.
        if b.created_at is None or p_end >= b.created_at.astimezone(ZoneInfo(tz)).date():
            carried = b.amount - _spent(db, user_id, b, p_start, p_end, tz)
    effective = b.amount + carried
    remaining = effective - spent
    util = float(spent / effective) if effective > 0 else (1.0 if spent > 0 else 0.0)
    total_days = (end - start).days + 1
    elapsed = min(total_days, max(1, (today - start).days + 1))
    expected = effective * Decimal(elapsed) / Decimal(total_days)
    if remaining < 0:
        status = "exceeded"
    elif util >= 0.9:
        status = "critical"
    elif spent > expected * Decimal("1.1"):
        status = "ahead_of_pace"
    else:
        status = "on_track"
    return {"period_start": start, "period_end": end, "spent": E.q(spent), "carried_over": E.q(carried),
            "remaining": E.q(remaining), "utilization": round(util, 4), "status": status}


def overall_budget(db: Session, user_id: uuid.UUID) -> Budget | None:
    return db.scalar(
        select(Budget).where(Budget.user_id == user_id, Budget.is_active.is_(True), Budget.category_id.is_(None))
        .order_by((Budget.period_type == "monthly").desc(), Budget.created_at)
    )


def advance_due(d: date, cadence: str) -> date:
    if cadence == "weekly":
        return d + timedelta(days=7)
    if cadence == "yearly":
        try:
            return d.replace(year=d.year + 1)
        except ValueError:
            return d.replace(year=d.year + 1, day=28)
    y, m = (d.year + (d.month // 12), d.month % 12 + 1)
    import calendar

    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def upcoming_recurring(db: Session, user_id: uuid.UUID, today: date, until: date) -> list[dict]:
    """Confirmed recurring items with occurrences in [today, until]."""
    items = db.scalars(select(RecurringTransaction).where(
        RecurringTransaction.user_id == user_id, RecurringTransaction.status == "confirmed")).unique()
    out = []
    for r in items:
        due = r.next_due_date
        if due is None:
            continue
        # A due date in the past that hasn't been seen yet is "overdue" and still reserved.
        guard = 0
        while due <= until and guard < 60:
            if due >= today - timedelta(days=3):
                out.append({"id": r.id, "name": r.name, "amount": r.expected_amount, "due_date": due,
                            "direction": r.direction, "kind": r.kind, "overdue": due < today,
                            "category": r.category.name if r.category else None})
            due = advance_due(due, r.cadence)
            guard += 1
    return sorted(out, key=lambda x: x["due_date"])


def goals_saved_total(db: Session, user_id: uuid.UUID) -> Decimal:
    total = ZERO
    for g in db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user_id, SavingsGoal.is_archived.is_(False))).unique():
        total += sum((c.amount for c in g.contributions), ZERO)
    return max(total, ZERO)


def safe_to_spend(db: Session, user_id: uuid.UUID, settings: UserSettings, today: date | None = None) -> dict:
    today = today or today_for(settings)
    tz = settings.timezone
    budget = overall_budget(db, user_id)
    if budget is not None:
        try:
            start, end = budget_period(budget, settings, today)
        except ValueError:
            start, end = E.monthly_period(today, settings.budget_cycle_start_day)
    else:
        start, end = E.monthly_period(today, settings.budget_cycle_start_day)
    s, e = finance.day_bounds(start, end, tz)
    spent = finance.net_spending(db, user_id, s, e)
    funds = finance.total_funds(db, user_id, tz)

    upcoming = upcoming_recurring(db, user_id, today, end)
    reserved = sum((u["amount"] for u in upcoming if u["direction"] == "debit"), ZERO)
    planned = []
    if budget is not None:
        for a in budget.allocations:
            if not a.is_done and (a.due_date is None or start <= a.due_date <= end):
                reserved += a.amount
                planned.append({"name": a.name, "amount": a.amount, "due_date": a.due_date})
    earmarked = goals_saved_total(db, user_id) if settings.reserve_goal_savings else ZERO

    rollover = ZERO
    budget_amount = None
    if budget is not None:
        ev = evaluate_budget(db, user_id, budget, settings, today)
        rollover = ev["carried_over"]
        budget_amount = budget.amount

    _, i_owe = finance.outstanding_receivables(db, user_id)

    result = E.compute_safe_to_spend(E.SafeToSpendInput(
        today=today, period_start=start, period_end=end, current_funds=funds, spent_this_period=spent,
        budget_amount=budget_amount, reserved_commitments=reserved, emergency_reserve=settings.emergency_reserve,
        earmarked_goals=earmarked, rollover=rollover, owed_to_people=i_owe,
    ))
    out = asdict(result)
    out["upcoming_commitments"] = [u for u in upcoming if u["direction"] == "debit"]
    out["planned_expenses"] = planned
    out["budget_id"] = budget.id if budget else None
    return out
