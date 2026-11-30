"""Budget periods and the Safe-to-Spend engine (pure functions, no DB).

Keeping the maths free of I/O lets us unit-test every edge case (zero days
left, negative balances, month boundaries...) with plain values.

Core formula (from the product spec):

    available        = current_funds - reserved_commitments - emergency_reserve - earmarked_goals
    safe_daily       = available / remaining_days            (remaining days include today)

We additionally bound the daily allowance by what is left of the *budget*
(``budget_remaining / remaining_days``) because having cash in the bank does
not mean the user wants to spend it. The smaller of the two is the
recommendation; both are returned so the UI can explain itself.

Important: ``current_funds`` is the *present* cash balance of the user's
accounts — never "income received this month". Historical income that has
already been spent is not available money.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
CENT = Decimal("0.01")


def q(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------ periods
def _clamped(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _add_months(year: int, month: int, n: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + n
    return idx // 12, idx % 12 + 1


def monthly_period(today: date, start_day: int = 1) -> tuple[date, date]:
    """Budget month containing ``today`` that starts on ``start_day``.
    E.g. start_day=25 -> 25 Oct .. 24 Nov. Uses real month lengths."""
    if not 1 <= start_day <= 28:
        raise ValueError("start_day must be between 1 and 28")
    this_start = _clamped(today.year, today.month, start_day)
    if today >= this_start:
        start = this_start
    else:
        y, m = _add_months(today.year, today.month, -1)
        start = _clamped(y, m, start_day)
    ny, nm = _add_months(start.year, start.month, 1)
    end = _clamped(ny, nm, start_day) - timedelta(days=1)
    return start, end


def previous_monthly_period(today: date, start_day: int = 1) -> tuple[date, date]:
    start, _ = monthly_period(today, start_day)
    return monthly_period(start - timedelta(days=1), start_day)


def weekly_period(today: date, week_starts_on: int = 0) -> tuple[date, date]:
    """Week containing ``today``; week_starts_on 0=Monday."""
    start = today - timedelta(days=(today.weekday() - week_starts_on) % 7)
    return start, start + timedelta(days=6)


def period_for(period_type: str, today: date, *, cycle_start_day: int = 1,
               custom_start: date | None = None, custom_end: date | None = None) -> tuple[date, date]:
    if period_type == "weekly":
        return weekly_period(today)
    if period_type == "custom":
        if not custom_start or not custom_end or custom_end < custom_start:
            raise ValueError("custom budgets need a valid start and end date")
        return custom_start, custom_end
    return monthly_period(today, cycle_start_day)


def days_remaining(today: date, period_end: date) -> int:
    """Days left *including today*. 0 once the period is over."""
    return max(0, (period_end - today).days + 1)


# ------------------------------------------------------------- safe-to-spend
@dataclass
class SafeToSpendInput:
    today: date
    period_start: date
    period_end: date
    current_funds: Decimal  # present cash across accounts (can be negative)
    spent_this_period: Decimal  # net spending (expenses - refunds) in the period
    budget_amount: Decimal | None  # overall budget for the period (None = no budget)
    reserved_commitments: Decimal = ZERO  # upcoming recurring bills + planned expenses
    emergency_reserve: Decimal = ZERO
    earmarked_goals: Decimal = ZERO
    rollover: Decimal = ZERO  # carried over from previous period (may be negative)
    owed_to_people: Decimal = ZERO  # what I still owe friends/family; that cash is not mine to spend


@dataclass
class SafeToSpendResult:
    period_start: date
    period_end: date
    days_total: int
    days_elapsed: int
    days_remaining: int
    current_funds: Decimal
    reserved_commitments: Decimal
    emergency_reserve: Decimal
    earmarked_goals: Decimal
    owed_to_people: Decimal
    available: Decimal  # funds after reservations (can be negative)
    budget_amount: Decimal | None
    effective_budget: Decimal | None  # budget + rollover
    spent_this_period: Decimal
    budget_remaining: Decimal | None
    budget_utilization: float | None  # 0..n (1.0 == 100 %)
    daily_allowance_cash: Decimal
    daily_allowance_budget: Decimal | None
    daily_allowance: Decimal  # recommendation = min of the above, never negative
    weekly_allowance: Decimal
    daily_burn_rate: Decimal
    projected_period_spend: Decimal
    projected_end_balance: Decimal
    pace_status: str  # on_track | ahead_of_pace | over_budget | no_budget | period_over
    expected_spend_by_now: Decimal | None
    warnings: list[str] = field(default_factory=list)


def compute_safe_to_spend(inp: SafeToSpendInput) -> SafeToSpendResult:
    days_total = (inp.period_end - inp.period_start).days + 1
    remaining = days_remaining(inp.today, inp.period_end)
    elapsed = min(days_total, max(0, (inp.today - inp.period_start).days + 1))
    warnings: list[str] = []

    available = (inp.current_funds - inp.reserved_commitments - inp.emergency_reserve - inp.earmarked_goals
                 - inp.owed_to_people)
    if inp.current_funds < ZERO:
        warnings.append("negative_balance")
    if available < ZERO:
        warnings.append("commitments_exceed_funds")

    effective_budget = None
    budget_remaining = None
    utilization = None
    daily_budget = None
    expected_by_now = None
    if inp.budget_amount is not None:
        effective_budget = inp.budget_amount + inp.rollover
        budget_remaining = effective_budget - inp.spent_this_period
        utilization = float(inp.spent_this_period / effective_budget) if effective_budget > 0 else None
        expected_by_now = q(effective_budget * Decimal(elapsed) / Decimal(days_total)) if days_total else None
        if budget_remaining < ZERO:
            warnings.append("budget_exceeded")

    if remaining == 0:
        daily_cash = ZERO
        daily_budget = ZERO if inp.budget_amount is not None else None
        warnings.append("period_over")
    else:
        daily_cash = q(max(available, ZERO) / remaining)
        if budget_remaining is not None:
            daily_budget = q(max(budget_remaining, ZERO) / remaining)

    daily = daily_cash if daily_budget is None else min(daily_cash, daily_budget)
    weekly = q(daily * min(7, remaining)) if remaining else ZERO

    burn = q(inp.spent_this_period / elapsed) if elapsed > 0 else ZERO
    projected_spend = q(inp.spent_this_period + burn * (remaining - 1 if remaining > 0 else 0))
    # Money still expected to leave: burn-rate spending for the remaining days + commitments.
    projected_end_balance = q(inp.current_funds - burn * max(remaining - 1, 0) - inp.reserved_commitments)

    if remaining == 0:
        pace = "period_over"
    elif inp.budget_amount is None:
        pace = "no_budget"
    elif budget_remaining is not None and budget_remaining < ZERO:
        pace = "over_budget"
    elif expected_by_now is not None and inp.spent_this_period > expected_by_now * Decimal("1.10"):
        pace = "ahead_of_pace"
        warnings.append("spending_faster_than_plan")
    else:
        pace = "on_track"
    if effective_budget is not None and projected_spend > effective_budget and pace != "over_budget":
        warnings.append("projected_to_exceed_budget")

    return SafeToSpendResult(
        period_start=inp.period_start,
        period_end=inp.period_end,
        days_total=days_total,
        days_elapsed=elapsed,
        days_remaining=remaining,
        current_funds=q(inp.current_funds),
        reserved_commitments=q(inp.reserved_commitments),
        emergency_reserve=q(inp.emergency_reserve),
        earmarked_goals=q(inp.earmarked_goals),
        owed_to_people=q(inp.owed_to_people),
        available=q(available),
        budget_amount=inp.budget_amount,
        effective_budget=q(effective_budget) if effective_budget is not None else None,
        spent_this_period=q(inp.spent_this_period),
        budget_remaining=q(budget_remaining) if budget_remaining is not None else None,
        budget_utilization=round(utilization, 4) if utilization is not None else None,
        daily_allowance_cash=daily_cash,
        daily_allowance_budget=daily_budget,
        daily_allowance=daily,
        weekly_allowance=weekly,
        daily_burn_rate=burn,
        projected_period_spend=projected_spend,
        projected_end_balance=projected_end_balance,
        pace_status=pace,
        expected_spend_by_now=expected_by_now,
        warnings=warnings,
    )


def can_afford(result: SafeToSpendResult, amount: Decimal) -> tuple[bool, str]:
    """Answer 'Can I afford ₹X today?' using the safe-to-spend result."""
    if amount <= result.daily_allowance:
        return True, "within_daily_allowance"
    if amount <= max(result.available, ZERO) and (
        result.budget_remaining is None or amount <= max(result.budget_remaining, ZERO)
    ):
        return True, "affordable_but_reduces_future_daily_allowance"
    return False, "exceeds_available_money"


def goal_recommendation(target: Decimal, saved: Decimal, today: date, target_date: date | None) -> dict:
    remaining = max(target - saved, ZERO)
    progress = float(min(saved / target, Decimal(1))) if target > 0 else 0.0
    if target_date is None or remaining == ZERO:
        return {"remaining": q(remaining), "progress": round(progress, 4), "weekly": None, "monthly": None,
                "days_left": None, "on_track": remaining == ZERO}
    days_left = (target_date - today).days
    if days_left <= 0:
        return {"remaining": q(remaining), "progress": round(progress, 4), "weekly": q(remaining),
                "monthly": q(remaining), "days_left": 0, "on_track": False}
    weeks = max(Decimal(days_left) / Decimal(7), Decimal(1))
    months = max(Decimal(days_left) / Decimal("30.44"), Decimal(1))
    return {
        "remaining": q(remaining),
        "progress": round(progress, 4),
        # Rounded UP to whole rupees: a savings target should never leave you short by paise.
        "weekly": q((remaining / weeks).to_integral_value(rounding=ROUND_CEILING)),
        "monthly": q((remaining / months).to_integral_value(rounding=ROUND_CEILING)),
        "days_left": days_left,
        "on_track": None,
    }
