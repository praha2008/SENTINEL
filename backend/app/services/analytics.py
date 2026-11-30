"""Reporting queries. Every number comes from SQL aggregates over the user's
own transactions using the accounting expressions in ``finance``."""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import Date, and_, case, cast, func, literal, select
from sqlalchemy.orm import Session

from app.models import Category, Person, Transaction, UserSettings
from app.services import finance
from app.services.finance import GROSS_EXPENSE_EXPR, INCOME_EXPR, SOCIAL_PURPOSES, SPEND_EXPR

T = Transaction
ZERO = Decimal("0")


def _range(db, user_id, start: date, end: date, tz: str):
    s, e = finance.day_bounds(start, end, tz)
    return finance.base_filter(user_id, s, e)


def summary(db: Session, user_id: uuid.UUID, start: date, end: date, tz: str) -> dict:
    s, e = finance.day_bounds(start, end, tz)
    t = finance.period_totals(db, user_id, s, e)
    days = (end - start).days + 1
    return {
        "start": start, "end": end, "days": days,
        "income": t.income, "gross_expense": t.gross_expense, "refunds": t.refunds,
        "net_spending": t.net_spending, "savings": t.savings,
        "savings_rate": float(t.savings / t.income) if t.income > 0 else None,
        "social_spending": t.social_spending, "personal_spending": t.personal_spending,
        "social_share": float(t.social_spending / t.net_spending) if t.net_spending > 0 else None,
        "loans_given": t.loans_given, "reimbursements": t.reimbursements,
        "transaction_count": t.transaction_count, "expense_count": t.expense_count,
        "avg_expense": (t.gross_expense / t.expense_count).quantize(Decimal("0.01")) if t.expense_count else ZERO,
        "avg_daily_spend": (t.net_spending / days).quantize(Decimal("0.01")) if days else ZERO,
    }


def timeseries(db: Session, user_id: uuid.UUID, start: date, end: date, tz: str, granularity: str = "day") -> list[dict]:
    if granularity not in ("day", "week", "month", "year"):
        granularity = "day"
    bucket = cast(func.date_trunc(granularity, func.timezone(tz, T.occurred_at)), Date).label("bucket")
    rows = db.execute(
        select(bucket, func.coalesce(func.sum(SPEND_EXPR), 0), func.coalesce(func.sum(INCOME_EXPR), 0),
               func.count(case((T.nature == "expense", T.id))))
        .where(_range(db, user_id, start, end, tz)).group_by(bucket).order_by(bucket)
    ).all()
    data = {r[0]: r for r in rows}
    # Fill gaps so charts show zero-spend days honestly.
    out = []
    cur = _trunc(start, granularity)
    while cur <= end:
        r = data.get(cur)
        out.append({"bucket": cur, "spending": Decimal(r[1]) if r else ZERO, "income": Decimal(r[2]) if r else ZERO,
                    "count": r[3] if r else 0})
        cur = _next(cur, granularity)
    return out


def _trunc(d: date, g: str) -> date:
    if g == "week":
        return d - timedelta(days=d.weekday())
    if g == "month":
        return d.replace(day=1)
    if g == "year":
        return d.replace(month=1, day=1)
    return d


def _next(d: date, g: str) -> date:
    if g == "day":
        return d + timedelta(days=1)
    if g == "week":
        return d + timedelta(days=7)
    if g == "month":
        return (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return d.replace(year=d.year + 1)


def by_category(db: Session, user_id: uuid.UUID, start: date, end: date, tz: str) -> list[dict]:
    rows = db.execute(
        select(Category.id, Category.name, Category.color, Category.icon, Category.slug,
               func.coalesce(func.sum(SPEND_EXPR), 0).label("spent"), func.count(case((T.nature == "expense", T.id))))
        .select_from(T).outerjoin(Category, Category.id == T.category_id)
        .where(_range(db, user_id, start, end, tz), T.nature.in_(("expense", "refund", "reversal")))
        .group_by(Category.id, Category.name, Category.color, Category.icon, Category.slug)
        .order_by(func.sum(SPEND_EXPR).desc())
    ).all()
    total = sum((Decimal(r[5]) for r in rows if Decimal(r[5]) > 0), ZERO)
    return [{"category_id": r[0], "name": r[1] or "Uncategorised", "color": r[2] or "#64748b", "icon": r[3] or "circle",
             "slug": r[4], "spent": Decimal(r[5]), "count": r[6],
             "share": float(Decimal(r[5]) / total) if total > 0 and Decimal(r[5]) > 0 else 0.0}
            for r in rows if Decimal(r[5]) != 0]


def top_counterparties(db: Session, user_id: uuid.UUID, start: date, end: date, tz: str,
                       kind: str = "merchant", limit: int = 10) -> list[dict]:
    """kind=merchant: payees that are not linked people; kind=person: linked people."""
    if kind == "person":
        rows = db.execute(
            select(Person.id, Person.name, func.coalesce(func.sum(SPEND_EXPR), 0), func.count(T.id))
            .join(Person, Person.id == T.person_id)
            .where(_range(db, user_id, start, end, tz), T.nature == "expense")
            .group_by(Person.id, Person.name).order_by(func.sum(SPEND_EXPR).desc()).limit(limit)
        ).all()
        return [{"id": r[0], "name": r[1], "spent": Decimal(r[2]), "count": r[3]} for r in rows]
    name = func.coalesce(T.counterparty, literal("Unknown"))
    rows = db.execute(
        select(name, func.coalesce(func.sum(SPEND_EXPR), 0), func.count(T.id))
        .where(_range(db, user_id, start, end, tz), T.nature == "expense", T.person_id.is_(None))
        .group_by(name).order_by(func.sum(SPEND_EXPR).desc()).limit(limit)
    ).all()
    return [{"name": r[0], "spent": Decimal(r[1]), "count": r[2]} for r in rows]


def weekday_pattern(db: Session, user_id: uuid.UUID, start: date, end: date, tz: str) -> list[dict]:
    dow = func.extract("isodow", func.timezone(tz, T.occurred_at)).label("dow")
    rows = db.execute(
        # Gross expense (not net of refunds): a refund landing on a Tuesday says nothing
        # about Tuesday habits and could otherwise push that weekday negative.
        select(dow, func.coalesce(func.sum(finance.GROSS_EXPENSE_EXPR), 0), func.count(case((T.nature == "expense", T.id))))
        .where(_range(db, user_id, start, end, tz)).group_by(dow)
    ).all()
    data = {int(r[0]): r for r in rows}
    # How many of each weekday are in the range (for a fair per-day average).
    counts = {i: 0 for i in range(1, 8)}
    d = start
    while d <= end:
        counts[d.isoweekday()] += 1
        d += timedelta(days=1)
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    out = []
    for i in range(1, 8):
        total = Decimal(data[i][1]) if i in data else ZERO
        out.append({"day": names[i - 1], "total": total, "count": data[i][2] if i in data else 0,
                    "avg": (total / counts[i]).quantize(Decimal("0.01")) if counts[i] else ZERO})
    return out


def social_breakdown(db: Session, user_id: uuid.UUID, start: date, end: date, tz: str) -> dict:
    s, e = finance.day_bounds(start, end, tz)
    rows = db.execute(
        select(T.purpose, func.coalesce(func.sum(SPEND_EXPR), 0), func.count(case((T.nature == "expense", T.id))))
        .where(finance.base_filter(user_id, s, e)).group_by(T.purpose)
    ).all()
    by_purpose = {r[0]: {"spent": Decimal(r[1]), "count": r[2]} for r in rows}
    # Amount fronted for others in shared bills (receivable, not my spending).
    fronted = db.scalar(
        select(func.coalesce(func.sum(T.amount - func.coalesce(T.my_share, T.amount)), 0))
        .where(finance.base_filter(user_id, s, e), T.nature == "expense", T.paid_by_person_id.is_(None))
    )
    totals = finance.period_totals(db, user_id, s, e)
    people = finance.people_summaries(db, user_id, s, e)
    owed_to_me, i_owe = finance.outstanding_receivables(db, user_id)
    per_person = sorted(
        [{"id": p.person.id, "name": p.person.name, "relationship": p.person.relationship_type,
          "spent_for": p.spent_for, "received_from": p.received_from, "lent": p.lent, "balance": p.balance,
          "count": p.transaction_count,
          "average": (p.spent_for / p.transaction_count).quantize(Decimal("0.01")) if p.transaction_count else ZERO}
         for p in people if p.transaction_count or p.balance != 0],
        key=lambda x: x["spent_for"], reverse=True,
    )
    return {
        "start": start, "end": end,
        "social_total": totals.social_spending, "personal_total": totals.personal_spending,
        "net_spending": totals.net_spending,
        "social_share": float(totals.social_spending / totals.net_spending) if totals.net_spending > 0 else None,
        "by_purpose": [{"purpose": k, **v} for k, v in sorted(by_purpose.items(), key=lambda kv: -kv[1]["spent"])
                       if v["spent"] != 0],
        "fronted_for_others": Decimal(fronted or 0),
        "loans_given": totals.loans_given, "reimbursements_received": totals.reimbursements,
        "outstanding_owed_to_me": owed_to_me, "outstanding_i_owe": i_owe,
        "people": per_person,
    }


def monthly_social_comparison(db: Session, user_id: uuid.UUID, settings: UserSettings, months: int = 6) -> list[dict]:
    from app.services.budget_engine import monthly_period
    from app.services.planning import today_for

    today = today_for(settings)
    out = []
    start, end = monthly_period(today, settings.budget_cycle_start_day)
    for _ in range(months):
        s, e = finance.day_bounds(start, end, settings.timezone)
        t = finance.period_totals(db, user_id, s, e)
        out.append({"period_start": start, "label": start.strftime("%b %Y"), "social": t.social_spending,
                    "personal": t.personal_spending, "income": t.income, "spending": t.net_spending})
        start, end = monthly_period(start - timedelta(days=1), settings.budget_cycle_start_day)
    out.reverse()
    # Drop empty months from before the user had any data (keep the current month always),
    # so a new user's charts don't open with a row of meaningless zeros.
    while len(out) > 1 and out[0]["spending"] == 0 and out[0]["income"] == 0 and out[0]["social"] == 0:
        out.pop(0)
    return out


def report_csv(db: Session, user_id: uuid.UUID, start: date, end: date, tz: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    s = summary(db, user_id, start, end, tz)
    w.writerow(["SENTINEL financial report", f"{start} to {end}"])
    w.writerow([])
    w.writerow(["Metric", "Value"])
    for k in ("income", "gross_expense", "refunds", "net_spending", "savings", "social_spending",
              "personal_spending", "loans_given", "reimbursements", "transaction_count", "avg_expense", "avg_daily_spend"):
        w.writerow([k.replace("_", " ").title(), s[k]])
    w.writerow([])
    w.writerow(["Category", "Net spending", "Transactions", "Share %"])
    for c in by_category(db, user_id, start, end, tz):
        w.writerow([c["name"], c["spent"], c["count"], round(c["share"] * 100, 1)])
    w.writerow([])
    w.writerow(["Top merchants", "Spent", "Transactions"])
    for m in top_counterparties(db, user_id, start, end, tz, "merchant", 15):
        w.writerow([m["name"], m["spent"], m["count"]])
    w.writerow([])
    w.writerow(["Top people", "Spent", "Transactions"])
    for m in top_counterparties(db, user_id, start, end, tz, "person", 15):
        w.writerow([m["name"], m["spent"], m["count"]])
    w.writerow([])
    gran = "day" if (end - start).days <= 62 else "month"
    w.writerow([f"Period ({gran})", "Spending", "Income"])
    for r in timeseries(db, user_id, start, end, tz, gran):
        w.writerow([r["bucket"], r["spending"], r["income"]])
    return buf.getvalue()
