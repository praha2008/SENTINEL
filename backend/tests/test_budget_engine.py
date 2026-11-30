"""Edge-case tests for the pure safe-to-spend engine and period maths."""
from datetime import date
from decimal import Decimal as D

import pytest

from app.services.budget_engine import (SafeToSpendInput, can_afford, compute_safe_to_spend, days_remaining,
                                        goal_recommendation, monthly_period, previous_monthly_period, weekly_period)


def run(**kw):
    base = dict(today=date(2026, 11, 20), period_start=date(2026, 11, 1), period_end=date(2026, 11, 30),
                current_funds=D("1100"), spent_this_period=D("1900"), budget_amount=D("3000"))
    base.update(kw)
    return compute_safe_to_spend(SafeToSpendInput(**base))


def test_basic_formula_uses_real_days():
    r = run()
    assert r.days_remaining == 11  # 20th..30th inclusive
    assert r.available == D("1100")
    assert r.daily_allowance_cash == D("100.00")
    assert r.budget_remaining == D("1100")
    assert r.daily_allowance == D("100.00")


def test_reservations_reduce_available():
    r = run(reserved_commitments=D("300"), emergency_reserve=D("200"), earmarked_goals=D("100"))
    assert r.available == D("500")
    assert r.daily_allowance == D("45.45")


def test_no_income_yet_zero_funds():
    r = run(current_funds=D("0"), spent_this_period=D("0"))
    assert r.daily_allowance == D("0")
    assert r.available == D("0")


def test_negative_balance_never_gives_negative_allowance():
    r = run(current_funds=D("-250"))
    assert r.daily_allowance == D("0")
    assert "negative_balance" in r.warnings
    assert "commitments_exceed_funds" in r.warnings


def test_zero_remaining_days():
    r = run(today=date(2026, 12, 2))  # after the period
    assert r.days_remaining == 0
    assert r.daily_allowance == D("0")
    assert r.pace_status == "period_over"


def test_last_day_of_period():
    r = run(today=date(2026, 11, 30), spent_this_period=D("2500"), current_funds=D("600"))
    assert r.days_remaining == 1
    assert r.daily_allowance == D("500.00")  # limited by budget remaining (500) not cash (600)


def test_budget_caps_allowance_when_cash_is_plentiful():
    r = run(current_funds=D("50000"))
    assert r.daily_allowance_cash > r.daily_allowance_budget
    assert r.daily_allowance == r.daily_allowance_budget


def test_over_budget_status_and_pace():
    assert run(spent_this_period=D("3200")).pace_status == "over_budget"
    fast = run(today=date(2026, 11, 10), spent_this_period=D("1800"))
    assert fast.pace_status == "ahead_of_pace"
    assert "projected_to_exceed_budget" in fast.warnings


def test_refunds_reduce_spent(  # spending passed in is already net of refunds
):
    gross, refund = D("2000"), D("500")
    r = run(spent_this_period=gross - refund)
    assert r.budget_remaining == D("1500")


def test_rollover_adds_previous_unspent():
    r = run(rollover=D("400"))
    assert r.effective_budget == D("3400")
    assert r.budget_remaining == D("1500")


def test_no_budget_uses_cash_only():
    r = run(budget_amount=None)
    assert r.pace_status == "no_budget"
    assert r.daily_allowance == r.daily_allowance_cash


@pytest.mark.parametrize("today,start_day,expected", [
    (date(2026, 11, 30), 1, (date(2026, 11, 1), date(2026, 11, 30))),
    (date(2026, 2, 10), 1, (date(2026, 2, 1), date(2026, 2, 28))),
    (date(2028, 2, 29), 1, (date(2028, 2, 1), date(2028, 2, 29))),  # leap year
    (date(2026, 11, 10), 25, (date(2026, 10, 25), date(2026, 11, 24))),
    (date(2026, 11, 25), 25, (date(2026, 11, 25), date(2026, 12, 24))),
    (date(2027, 1, 3), 5, (date(2026, 12, 5), date(2027, 1, 4))),  # year boundary
])
def test_monthly_periods(today, start_day, expected):
    assert monthly_period(today, start_day) == expected


def test_new_month_reset():
    assert previous_monthly_period(date(2026, 12, 1)) == (date(2026, 11, 1), date(2026, 11, 30))
    assert monthly_period(date(2026, 12, 1)) == (date(2026, 12, 1), date(2026, 12, 31))


def test_weekly_period_and_days_remaining():
    assert weekly_period(date(2026, 11, 30)) == (date(2026, 11, 30), date(2026, 12, 6))  # Monday
    assert days_remaining(date(2026, 11, 30), date(2026, 11, 30)) == 1
    assert days_remaining(date(2026, 12, 1), date(2026, 11, 30)) == 0


def test_can_afford():
    r = run()
    assert can_afford(r, D("80")) == (True, "within_daily_allowance")
    assert can_afford(r, D("500"))[0] is True
    assert can_afford(r, D("5000"))[0] is False


def test_goal_recommendation():
    g = goal_recommendation(D("2500"), D("500"), date(2026, 11, 30), date(2027, 2, 28))
    assert g["remaining"] == D("2000")
    assert g["progress"] == 0.2
    assert g["weekly"] > 0 and g["monthly"] > g["weekly"]
    done = goal_recommendation(D("1000"), D("1200"), date(2026, 11, 30), None)
    assert done["remaining"] == 0 and done["progress"] == 1.0


def test_zero_budget_means_nothing_safe_to_spend_but_no_crash():
    r = run(budget_amount=D("0"), spent_this_period=D("0"))
    assert r.budget_utilization is None          # no division by zero
    assert r.daily_allowance == D("0.00")         # a ₹0 budget caps the allowance
    assert r.daily_allowance_cash == D("100.00")  # cash alone would allow more


def test_cycle_day_28_works_across_february():
    # Cycle days are limited to 1-28 (DB CHECK), so every month has the start day.
    assert monthly_period(date(2026, 3, 5), 28) == (date(2026, 2, 28), date(2026, 3, 27))


def test_money_owed_to_friends_is_not_available():
    free = run()
    owing = run(owed_to_people=D("200"))
    assert owing.available == free.available - D("200")
    assert owing.daily_allowance_cash < free.daily_allowance_cash
    assert owing.owed_to_people == D("200")
