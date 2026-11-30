"""Rule-based financial insight engine.

Each rule looks at real aggregates and either returns an Insight or nothing.
Rules that need history (week-over-week, weekend pattern...) check that enough
data exists and stay silent otherwise; a single "not enough data yet" insight
is emitted for brand-new accounts instead of made-up numbers. Projections are
phrased as estimates ("may", "at the current pace"), never as certainties.
"""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import NotificationEvent, Transaction, UserSettings
from app.services import analytics, finance
from app.services.budget_engine import weekly_period

ZERO = Decimal("0")
SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "AED": "AED "}


def format_money(amount: Decimal | float | int, currency: str = "INR", decimals: bool | None = None) -> str:
    """₹1,23,456.50 for INR (Indian lakh grouping), 123,456.50 for others."""
    d = Decimal(str(amount))
    neg = d < 0
    d = abs(d)
    show_dec = decimals if decimals is not None else (d != d.to_integral_value())
    d = d.quantize(Decimal("0.01") if show_dec else Decimal("1"), rounding=ROUND_HALF_UP)
    whole, _, frac = f"{d:f}".partition(".")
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
    s = SYMBOLS.get(currency, currency + " ") + whole + (f".{frac}" if show_dec and frac else "")
    return "-" + s if neg else s


@dataclass
class Insight:
    id: str
    severity: str  # positive | info | warning | critical
    title: str
    message: str
    metric: str | None = None
    icon: str = "sparkles"


def generate(db: Session, user_id: uuid.UUID, settings: UserSettings, sts: dict, today: date) -> list[dict]:
    cur = settings.currency
    m = lambda x: format_money(x, cur)  # noqa: E731
    tz = settings.timezone
    out: list[Insight] = []

    first = db.scalar(select(func.min(Transaction.occurred_at)).where(
        Transaction.user_id == user_id, Transaction.status == "success"))
    n_txn = db.scalar(select(func.count(Transaction.id)).where(Transaction.user_id == user_id)) or 0
    history_days = (today - first.date()).days + 1 if first else 0

    review = (db.scalar(select(func.count(Transaction.id)).where(
        Transaction.user_id == user_id, Transaction.verification_status == "needs_review")) or 0) + (db.scalar(
        select(func.count(NotificationEvent.id)).where(NotificationEvent.user_id == user_id,
                                                       NotificationEvent.status == "needs_review")) or 0)
    if review:
        out.append(Insight("review_queue", "info", "Transactions to review",
                           f"{review} transaction{'s' if review != 1 else ''} need your confirmation. "
                           "Reviewing them keeps your analytics accurate.", str(review), "inbox"))

    if n_txn < 5 or history_days < 7:
        out.append(Insight("insufficient_data", "info", "Building your financial picture",
                           "There isn't enough history yet for trend insights. Add or import a couple of weeks of "
                           "transactions and SENTINEL will start spotting patterns.", None, "hourglass"))
        return [asdict(i) for i in out]

    p_start, p_end = sts["period_start"], sts["period_end"]
    period = analytics.summary(db, user_id, p_start, min(today, p_end), tz)
    spend = period["net_spending"]

    # 1. Budget pace / projected exhaustion
    if sts.get("budget_amount") is not None and sts["pace_status"] == "over_budget":
        out.append(Insight("budget_exceeded", "critical", "Budget exceeded",
                           f"You've spent {m(spend)} against a budget of {m(sts['effective_budget'])} this period.",
                           m(-sts["budget_remaining"]) + " over", "alert-octagon"))
    elif sts.get("budget_amount") is not None and sts["daily_burn_rate"] > 0 and sts["budget_remaining"] is not None:
        burn = sts["daily_burn_rate"]
        days_left_at_pace = int(sts["budget_remaining"] / burn) if burn > 0 else 999
        if days_left_at_pace < sts["days_remaining"] - 1:
            run_out = today + timedelta(days=max(days_left_at_pace, 0))
            out.append(Insight("budget_pace", "warning", "Budget may run out early",
                               f"At your current pace ({m(burn.quantize(Decimal(1)))}/day), your budget may be exhausted around "
                               f"{run_out.strftime('%d %b')} — {sts['days_remaining'] - days_left_at_pace} days before "
                               f"the period ends. Keeping to {m(sts['daily_allowance'])}/day avoids that.",
                               run_out.strftime("%d %b"), "gauge"))
        elif sts["days_elapsed"] >= 5:
            d = sts["days_remaining"]
            msg = f"You're within budget: {m(sts['budget_remaining'])} left for {d} day{'s' if d != 1 else ''}."
            if sts["daily_allowance"] > 0:
                msg += f" Safe pace: {m(sts['daily_allowance'])}/day."
            else:
                msg += " Your available cash (after reserves) is already committed, so avoid extra spending."
            out.append(Insight("budget_on_track", "positive", "On track", msg, None, "shield-check"))

    # 2. Social share of spending this period
    if spend > 0 and period["social_spending"] > 0:
        share = period["social_spending"] / spend
        sev = "warning" if share >= Decimal("0.35") else "info"
        out.append(Insight("social_share", sev, "Spending on others",
                           f"Your social spending represents {share * 100:.0f}% of this period's expenditure "
                           f"({m(period['social_spending'])} of {m(spend)}).", f"{share * 100:.0f}%", "users"))

    # 3. Friends this week
    w_start, w_end = weekly_period(today)
    ws, we = finance.day_bounds(w_start, today, tz)
    friends_week = db.scalar(select(func.coalesce(func.sum(finance.SPEND_EXPR), 0)).where(
        finance.base_filter(user_id, ws, we), Transaction.purpose.in_(("friends", "gift", "shared"))))
    if friends_week and Decimal(friends_week) > 0:
        out.append(Insight("friends_week", "info", "Friends this week",
                           f"You spent {m(friends_week)} on friends this week.", m(friends_week), "heart-handshake"))

    # 4. Week over week (needs two full weeks of history)
    if history_days >= 14:
        this_wk = analytics.summary(db, user_id, w_start, today, tz)["net_spending"]
        last_start = w_start - timedelta(days=7)
        last_same = analytics.summary(db, user_id, last_start, last_start + (today - w_start), tz)["net_spending"]
        if last_same > 0 and this_wk > 0:
            change = (this_wk - last_same) / last_same
            if abs(change) >= Decimal("0.15"):
                up = change > 0
                out.append(Insight("wow_change", "warning" if up else "positive",
                                   "Spending up vs last week" if up else "Spending down vs last week",
                                   f"Your spending has {'increased' if up else 'decreased'} by {abs(change) * 100:.0f}% "
                                   f"compared with the same days last week ({m(this_wk)} vs {m(last_same)}).",
                                   f"{'+' if up else '-'}{abs(change) * 100:.0f}%", "trending-up" if up else "trending-down"))

    # 5. Many small transactions today
    ds, de = finance.day_bounds(today, today, tz)
    small = db.execute(select(func.count(Transaction.id), func.coalesce(func.sum(Transaction.amount), 0)).where(
        finance.base_filter(user_id, ds, de), Transaction.nature == "expense",
        Transaction.amount < settings.small_txn_threshold)).one()
    if small[0] >= 3:
        out.append(Insight("small_today", "warning" if small[0] >= 5 else "info", "Small payments add up",
                           f"You made {small[0]} transactions under {m(settings.small_txn_threshold)} today, "
                           f"totalling {m(small[1])}.", m(small[1]), "coins"))

    # 6. Weekend vs weekday (needs 3+ weeks)
    if history_days >= 21:
        pattern = analytics.weekday_pattern(db, user_id, today - timedelta(days=55), today, tz)
        wkday = sum((p["avg"] for p in pattern[:5]), ZERO) / 5
        wkend = sum((p["avg"] for p in pattern[5:]), ZERO) / 2
        if wkday > 0 and wkend > wkday * Decimal("1.3"):
            out.append(Insight("weekend_pattern", "info", "Weekend spender",
                               f"You spend more during weekends: about {m(wkend.quantize(Decimal(1)))}/day on weekends vs "
                               f"{m(wkday.quantize(Decimal(1)))} on "
                               "weekdays (last 8 weeks).", f"{(wkend / wkday):.1f}×", "calendar"))

    # 7. Largest category + food total
    cats = analytics.by_category(db, user_id, p_start, min(today, p_end), tz)
    if cats:
        top = cats[0]
        out.append(Insight("top_category", "info", "Largest category",
                           f"Your largest spending category this period is {top['name']} at {m(top['spent'])} "
                           f"({top['share'] * 100:.0f}% of spending).", top["name"], "pie-chart"))
        food = sum((c["spent"] for c in cats if c["slug"] in ("food", "restaurants", "groceries")), ZERO)
        if food > 0 and (top["slug"] not in ("food", "restaurants", "groceries") or food > top["spent"]):
            out.append(Insight("food_total", "info", "Food & dining",
                               f"You spent {m(food)} on food (dining, snacks and groceries) this period.", m(food),
                               "utensils"))

    # 8. Money owed to you
    owed, i_owe = finance.outstanding_receivables(db, user_id)
    if owed > 0:
        top_debtors = sorted([p for p in finance.people_summaries(db, user_id) if p.balance > 0],
                             key=lambda p: p.balance, reverse=True)[:3]
        names = ", ".join(f"{p.person.name} ({m(p.balance)})" for p in top_debtors)
        out.append(Insight("receivables", "info", "Money expected back",
                           f"Others owe you {m(owed)} in total: {names}.", m(owed), "hand-coins"))
    if i_owe > 0:
        out.append(Insight("payables", "info", "You owe", f"You owe {m(i_owe)} to friends or family.", m(i_owe),
                           "hand"))

    # 9. Savings positive
    if period["income"] > 0 and period["savings"] > 0 and sts["days_elapsed"] >= sts["days_total"] * 0.5:
        out.append(Insight("savings", "positive", "Saving so far",
                           f"You've kept {m(period['savings'])} of {m(period['income'])} received this period.",
                           f"{period['savings'] / period['income'] * 100:.0f}%", "piggy-bank"))
    order = {"critical": 0, "warning": 1, "info": 2, "positive": 3}
    out.sort(key=lambda i: order.get(i.severity, 9))
    return [asdict(i) for i in out]


def alerts_from(sts: dict, settings: UserSettings) -> list[dict]:
    """Short actionable alerts derived from the safe-to-spend snapshot."""
    m = lambda x: format_money(x, settings.currency)  # noqa: E731
    out = []
    w = set(sts.get("warnings", []))
    if "negative_balance" in w:
        out.append({"id": "negative_balance", "severity": "critical",
                    "message": f"Your account balance is negative ({m(sts['current_funds'])})."})
    if "budget_exceeded" in w:
        out.append({"id": "budget_exceeded", "severity": "critical",
                    "message": f"Budget exceeded by {m(-sts['budget_remaining'])}."})
    elif "spending_faster_than_plan" in w:
        out.append({"id": "pace", "severity": "warning",
                    "message": f"You're spending faster than planned: {m(sts['spent_this_period'])} spent vs "
                               f"{m(sts['expected_spend_by_now'])} expected by today."})
    if "commitments_exceed_funds" in w and "negative_balance" not in w:
        out.append({"id": "commitments", "severity": "warning",
                    "message": "Upcoming commitments and reserves exceed your available funds."})
    if "projected_to_exceed_budget" in w and "budget_exceeded" not in w:
        out.append({"id": "projection", "severity": "warning",
                    "message": f"At this pace you may spend about {m(sts['projected_period_spend'])} this period, "
                               f"above your {m(sts['effective_budget'])} budget."})
    for u in sts.get("upcoming_commitments", [])[:3]:
        days = (u["due_date"] - date.today()).days
        if days <= 3:
            out.append({"id": f"due_{u['id']}_{u['due_date']}", "severity": "info",
                        "message": f"{u['name']} ({m(u['amount'])}) is due "
                                   f"{'today' if days == 0 else ('overdue' if days < 0 else f'in {days} days')}."})
    return out
