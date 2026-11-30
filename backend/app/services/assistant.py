"""Financial assistant — deterministic natural-language query layer.

The assistant never invents numbers. A question is mapped to an *intent* with
parameters (person, category, time range, amount) using explicit patterns; the
answer is produced from the same SQL aggregates the dashboard uses, and the
response lists which data sources were consulted.

No external AI service is called. (A future LLM integration would only be
allowed to *phrase* answers from these structured results, and only with
explicit user consent — see README.)
"""
from __future__ import annotations

import re
import uuid
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Category, Person, Transaction, UserSettings
from app.services import analytics, finance, planning
from app.services.budget_engine import can_afford, monthly_period, previous_monthly_period, weekly_period
from app.services.insights import format_money

SUGGESTIONS = [
    "How much did I spend this month?",
    "How much did I spend on others?",
    "Can I afford to spend ₹500 today?",
    "Which category consumes most of my money?",
    "Compare my food expenditure this month and last month",
    "How much money do I have available until month-end?",
    "Who owes me money?",
]

CATEGORY_ALIASES = {
    "food": ["food", "restaurants", "groceries"], "eating": ["food", "restaurants"], "dining": ["restaurants", "food"],
    "restaurant": ["restaurants"], "grocery": ["groceries"], "groceries": ["groceries"],
    "travel": ["transport"], "transport": ["transport"], "cab": ["transport"], "shopping": ["shopping"],
    "entertainment": ["entertainment"], "movies": ["entertainment"], "education": ["education"],
    "health": ["healthcare"], "medical": ["healthcare"], "rent": ["accommodation"], "subscriptions": ["subscriptions"],
    "bills": ["utilities"], "utilities": ["utilities"],
}


def _range(text: str, today: date, settings: UserSettings) -> tuple[date, date, str]:
    t = text.lower()
    if "today" in t:
        return today, today, "today"
    if "yesterday" in t:
        y = today - timedelta(days=1)
        return y, y, "yesterday"
    if "last week" in t:
        s, e = weekly_period(today - timedelta(days=7))
        return s, e, "last week"
    if "this week" in t or "week" in t:
        s, _ = weekly_period(today)
        return s, today, "this week"
    if "last month" in t:
        s, e = previous_monthly_period(today, settings.budget_cycle_start_day)
        return s, e, "last month"
    if "this year" in t or "year" in t:
        return date(today.year, 1, 1), today, "this year"
    m = re.search(r"last (\d{1,3}) days", t)
    if m:
        n = int(m.group(1))
        return today - timedelta(days=n - 1), today, f"the last {n} days"
    s, _ = monthly_period(today, settings.budget_cycle_start_day)
    return s, today, "this month"


def _amount(text: str) -> Decimal | None:
    m = re.search(r"(?:₹|rs\.?|inr|\$)\s*([\d,]+(?:\.\d+)?)|([\d,]+(?:\.\d+)?)\s*(?:rupees|rs)", text, re.I)
    if not m:
        m = re.search(r"\b(\d[\d,]*(?:\.\d+)?)\b", text)
        raw = m.group(1) if m else None
    else:
        raw = m.group(1) or m.group(2)
    try:
        return Decimal(raw.replace(",", "")) if raw else None
    except InvalidOperation:
        return None


def answer(db: Session, user_id: uuid.UUID, settings: UserSettings, question: str) -> dict:
    q = question.strip()
    t = q.lower()
    tz = settings.timezone
    today = planning.today_for(settings)
    m = lambda x: format_money(x, settings.currency)  # noqa: E731
    start, end, label = _range(t, today, settings)

    people = list(db.scalars(select(Person).where(Person.user_id == user_id)))
    person = next((p for p in people if re.search(rf"\b{re.escape(p.name.lower().split()[0])}\b", t)), None)

    # --- affordability -------------------------------------------------------
    if re.search(r"\b(afford|can i (spend|buy)|is it ok to spend)\b", t):
        amt = _amount(q)
        sts = planning.safe_to_spend(db, user_id, settings, today)
        if amt is None:
            return _out(f"Your safe daily allowance today is {m(sts['daily_allowance'])}. Ask e.g. "
                        "'Can I afford ₹500 today?'", "affordability", {"daily_allowance": sts["daily_allowance"]},
                        ["safe-to-spend engine"])
        ok, why = can_afford(planning_result(sts), amt)
        if why == "within_daily_allowance":
            msg = (f"Yes. {m(amt)} is within today's safe allowance of {m(sts['daily_allowance'])}. "
                   f"You'd still have {m(sts['available'] - amt)} available after reserves.")
        elif ok:
            new_daily = (max(sts["available"] - amt, Decimal(0)) / max(sts["days_remaining"], 1)).quantize(Decimal("0.01"))
            if sts.get("budget_remaining") is not None:
                new_daily = min(new_daily, (max(sts["budget_remaining"] - amt, Decimal(0)) /
                                            max(sts["days_remaining"], 1)).quantize(Decimal("0.01")))
            msg = (f"You can, but it's above today's safe allowance of {m(sts['daily_allowance'])}. "
                   f"Spending {m(amt)} would lower your daily allowance to about {m(new_daily)} for the remaining "
                   f"{sts['days_remaining']} days.")
        else:
            msg = (f"Not comfortably. {m(amt)} exceeds the money available after commitments and your emergency "
                   f"reserve ({m(max(sts['available'], Decimal(0)))}).")
        return _out(msg, "affordability", {"amount": amt, "affordable": ok, "reason": why,
                                           "daily_allowance": sts["daily_allowance"], "available": sts["available"]},
                    ["account balances", "budget", "recurring commitments", "emergency reserve"])

    # --- available until month end -----------------------------------------
    if re.search(r"(available|left|remaining|have).*(month[- ]?end|end of (the )?month|until)|safe to spend|daily (allowance|limit)", t):
        sts = planning.safe_to_spend(db, user_id, settings, today)
        msg = (f"You have {m(sts['available'])} available until {sts['period_end'].strftime('%d %b')} after "
               f"reserving {m(sts['reserved_commitments'])} for commitments and {m(sts['emergency_reserve'])} as an "
               f"emergency reserve. That's {m(sts['daily_allowance'])}/day for {sts['days_remaining']} days.")
        if sts.get("budget_remaining") is not None:
            msg += f" Your budget has {m(sts['budget_remaining'])} left."
        return _out(msg, "available_funds", {k: sts[k] for k in ("available", "daily_allowance", "days_remaining",
                                                                 "budget_remaining", "current_funds")},
                    ["account balances", "budget", "recurring commitments"])

    # --- who owes me ---------------------------------------------------------
    if re.search(r"owe|owes|lent|borrow|outstanding|pay me back|settle", t):
        summaries = finance.people_summaries(db, user_id)
        if person:
            ps = next(s for s in summaries if s.person.id == person.id)
            if ps.balance > 0:
                msg = f"{person.name} owes you {m(ps.balance)}."
            elif ps.balance < 0:
                msg = f"You owe {person.name} {m(-ps.balance)}."
            else:
                msg = f"You and {person.name} are settled up."
            return _out(msg, "person_balance", {"person": person.name, "balance": ps.balance}, ["people ledger"])
        owed = [s for s in summaries if s.balance > 0]
        owing = [s for s in summaries if s.balance < 0]
        parts = []
        if owed:
            parts.append("Owed to you: " + ", ".join(f"{s.person.name} {m(s.balance)}" for s in owed) + ".")
        if owing:
            parts.append("You owe: " + ", ".join(f"{s.person.name} {m(-s.balance)}" for s in owing) + ".")
        return _out(" ".join(parts) or "Nobody owes you money and you don't owe anyone. All settled.",
                    "balances", {"owed_to_me": sum((s.balance for s in owed), Decimal(0)),
                                 "i_owe": sum((-s.balance for s in owing), Decimal(0))}, ["people ledger"])

    # --- spend on a person ---------------------------------------------------
    if person and re.search(r"spen[dt]|paid|pay|gave|on", t):
        s, e = finance.day_bounds(start, end, tz)
        row = db.execute(select(func.coalesce(func.sum(finance.SPEND_EXPR), 0), func.count(Transaction.id)).where(
            finance.base_filter(user_id, s, e), Transaction.person_id == person.id,
            Transaction.nature == "expense")).one()
        lent = db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            finance.base_filter(user_id, s, e), Transaction.person_id == person.id,
            Transaction.nature == "loan_given"))
        msg = f"You spent {m(row[0])} on {person.name} {label} across {row[1]} transaction{'s' if row[1] != 1 else ''}."
        if lent and lent > 0:
            msg += f" Separately you lent them {m(lent)}, which is tracked as money owed, not spending."
        return _out(msg, "spend_on_person", {"person": person.name, "spent": Decimal(row[0]), "count": row[1],
                                             "lent": Decimal(lent or 0), "start": start, "end": end},
                    ["transactions linked to person"])

    # --- social / others -------------------------------------------------------
    if re.search(r"\b(others|other people|friends|social)\b", t):
        sb = analytics.social_breakdown(db, user_id, start, end, tz)
        share = f" ({sb['social_share'] * 100:.0f}% of your spending)" if sb["social_share"] else ""
        top = ", ".join(f"{p['name']} {m(p['spent_for'])}" for p in sb["people"][:3] if p["spent_for"] > 0)
        msg = f"You spent {m(sb['social_total'])} on others {label}{share}."
        if top:
            msg += f" Top people: {top}."
        if sb["outstanding_owed_to_me"] > 0:
            msg += f" {m(sb['outstanding_owed_to_me'])} is still owed back to you."
        return _out(msg, "social_spending", {"social_total": sb["social_total"], "share": sb["social_share"]},
                    ["transactions by purpose", "people ledger"])

    # --- top category --------------------------------------------------------
    if re.search(r"which category|most (of )?my money|biggest|largest|top categor|where.*money go", t):
        cats = analytics.by_category(db, user_id, start, end, tz)
        if not cats:
            return _out(f"No spending recorded {label} yet.", "top_category", None, ["transactions"])
        top = cats[0]
        rest = ", ".join(f"{c['name']} {m(c['spent'])}" for c in cats[1:3])
        return _out(f"{top['name']} takes the most: {m(top['spent'])} ({top['share'] * 100:.0f}%) {label}."
                    + (f" Next: {rest}." if rest else ""), "top_category",
                    {"categories": [{"name": c["name"], "spent": c["spent"]} for c in cats[:5]]}, ["category totals"])

    # --- category spend / comparison ---------------------------------------
    cats_all = {c.slug: c for c in db.scalars(select(Category).where(Category.user_id == user_id))}
    slugs: list[str] = []
    for word, mapped in CATEGORY_ALIASES.items():
        if re.search(rf"\b{word}\b", t):
            slugs = mapped
            break
    if not slugs:
        for c in cats_all.values():
            if c.name.lower() in t:
                slugs = [c.slug]
                break
    if slugs:
        ids = [cats_all[s].id for s in slugs if s in cats_all]
        label_cat = " / ".join(cats_all[s].name for s in slugs if s in cats_all)

        def cat_total(a: date, b: date) -> Decimal:
            s, e = finance.day_bounds(a, b, tz)
            return Decimal(db.scalar(select(func.coalesce(func.sum(finance.SPEND_EXPR), 0)).where(
                finance.base_filter(user_id, s, e), Transaction.category_id.in_(ids))))

        if "compare" in t or " vs" in t or "versus" in t:
            cs, _ = monthly_period(today, settings.budget_cycle_start_day)
            ps, pe = previous_monthly_period(today, settings.budget_cycle_start_day)
            this_v, last_v = cat_total(cs, today), cat_total(ps, pe)
            if last_v > 0:
                ch = (this_v - last_v) / last_v * 100
                trend = f"{'up' if ch > 0 else 'down'} {abs(ch):.0f}%"
            else:
                trend = "no spending last month to compare against"
            return _out(f"{label_cat}: {m(this_v)} this month vs {m(last_v)} last month ({trend}).",
                        "category_compare", {"this_month": this_v, "last_month": last_v}, ["category totals"])
        total = cat_total(start, end)
        return _out(f"You spent {m(total)} on {label_cat} {label}.", "category_spend",
                    {"category": label_cat, "spent": total, "start": start, "end": end}, ["category totals"])

    # --- income -------------------------------------------------------------
    if re.search(r"\b(income|earn|received|got paid|pocket money|salary)\b", t):
        s = analytics.summary(db, user_id, start, end, tz)
        return _out(f"You received {m(s['income'])} of income {label}. (Refunds, reimbursements and borrowed "
                    "money are not counted as income.)", "income", {"income": s["income"]}, ["transactions"])

    # --- total spend ---------------------------------------------------------
    if re.search(r"spen[dt]|expense|expenditure|how much", t):
        s = analytics.summary(db, user_id, start, end, tz)
        msg = f"You spent {m(s['net_spending'])} {label} across {s['expense_count']} expenses"
        if s["refunds"] > 0:
            msg += f" (after {m(s['refunds'])} in refunds)"
        msg += "."
        return _out(msg, "total_spend", {"net_spending": s["net_spending"], "count": s["expense_count"],
                                         "start": start, "end": end}, ["transactions"])

    return _out("I can answer questions about your own records, for example: " + "; ".join(SUGGESTIONS[:4]) + ".",
                "help", None, [])


def planning_result(sts: dict):
    from app.services.budget_engine import SafeToSpendResult

    fields = SafeToSpendResult.__dataclass_fields__
    return SafeToSpendResult(**{k: v for k, v in sts.items() if k in fields})


def _out(answer_text: str, intent: str, data, sources: list[str]) -> dict:
    return {"answer": answer_text, "intent": intent, "data": data, "sources": sources, "suggestions": SUGGESTIONS}
