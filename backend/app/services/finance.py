"""Core accounting queries: balances, net spending, income and person ledgers.

All aggregation happens in PostgreSQL (``SUM ... GROUP BY``) rather than by
loading rows into Python — this keeps analytics O(1) round trips regardless of
how many transactions a user has, and uses the (user_id, occurred_at) index.

Accounting rules implemented here (single source of truth — every screen,
insight and assistant answer goes through these expressions):

* Only ``status = 'success'`` rows affect anything. Pending/failed never do.
* Cash balance of an account = opening balance + successful credits - successful
  debits since the opening date. Expenses someone else paid for me
  (``paid_by_person_id``) do not touch my cash.
* Spending = expenses (my share only, for shared bills) minus refunds/reversals.
* Income = rows with nature 'income' only. Reimbursements, refunds, borrowed
  money and transfers are *not* income.
* Person balance (positive = they owe me) is derived from loans, split shares,
  reimbursements, borrowings, repayments and expenses they paid for me.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import Date, and_, case, cast, func, literal, or_, select
from sqlalchemy.orm import Session

from app.models import Account, ExpenseSplit, Person, Transaction

ZERO = Decimal("0")
SOCIAL_PURPOSES = ("friends", "family", "gift", "shared")
PERSONAL_PURPOSES = ("personal", "other")

T = Transaction


def local_date(tz: str):
    """SQL expression: the transaction's calendar date in the user's timezone."""
    return cast(func.timezone(tz, T.occurred_at), Date)


def day_bounds(start: date, end: date, tz: str) -> tuple[datetime, datetime]:
    """[start 00:00, end+1 00:00) in the user's timezone, as aware datetimes."""
    z = ZoneInfo(tz)
    return datetime.combine(start, time.min, z), datetime.combine(end + timedelta(days=1), time.min, z)


# Net spending contribution of a row.
SPEND_EXPR = case(
    (T.nature == "expense", func.coalesce(T.my_share, T.amount)),
    (T.nature.in_(("refund", "reversal")), -T.amount),
    else_=literal(0),
)
GROSS_EXPENSE_EXPR = case((T.nature == "expense", func.coalesce(T.my_share, T.amount)), else_=literal(0))
REFUND_EXPR = case((T.nature.in_(("refund", "reversal")), T.amount), else_=literal(0))
INCOME_EXPR = case((T.nature == "income", T.amount), else_=literal(0))
CASH_EXPR = case((T.direction == "credit", T.amount), else_=-T.amount)


def base_filter(user_id: uuid.UUID, start: datetime | None = None, end: datetime | None = None):
    conds = [T.user_id == user_id, T.status == "success"]
    if start is not None:
        conds.append(T.occurred_at >= start)
    if end is not None:
        conds.append(T.occurred_at < end)
    return and_(*conds)


@dataclass
class AccountBalance:
    account: Account
    balance: Decimal


def account_balances(db: Session, user_id: uuid.UUID, tz: str) -> list[AccountBalance]:
    accounts = list(
        db.scalars(select(Account).where(Account.user_id == user_id, Account.is_archived.is_(False)).order_by(Account.created_at))
    )
    if not accounts:
        return []
    rows = db.execute(
        select(T.account_id, func.coalesce(func.sum(CASH_EXPR), 0))
        .join(Account, Account.id == T.account_id)
        .where(
            base_filter(user_id),
            T.paid_by_person_id.is_(None),
            local_date(tz) >= Account.opening_date,
        )
        .group_by(T.account_id)
    ).all()
    flows = {aid: Decimal(v) for aid, v in rows}
    return [AccountBalance(a, (a.opening_balance or ZERO) + flows.get(a.id, ZERO)) for a in accounts]


def total_funds(db: Session, user_id: uuid.UUID, tz: str) -> Decimal:
    return sum((b.balance for b in account_balances(db, user_id, tz)), ZERO)


@dataclass
class PeriodTotals:
    income: Decimal
    gross_expense: Decimal
    refunds: Decimal
    net_spending: Decimal
    social_spending: Decimal
    personal_spending: Decimal
    loans_given: Decimal
    reimbursements: Decimal
    transaction_count: int
    expense_count: int

    @property
    def savings(self) -> Decimal:
        return self.income - self.net_spending


def period_totals(db: Session, user_id: uuid.UUID, start: datetime, end: datetime) -> PeriodTotals:
    social = case((T.purpose.in_(SOCIAL_PURPOSES), SPEND_EXPR), else_=literal(0))
    personal = case((T.purpose.notin_(SOCIAL_PURPOSES), SPEND_EXPR), else_=literal(0))
    row = db.execute(
        select(
            func.coalesce(func.sum(INCOME_EXPR), 0),
            func.coalesce(func.sum(GROSS_EXPENSE_EXPR), 0),
            func.coalesce(func.sum(REFUND_EXPR), 0),
            func.coalesce(func.sum(SPEND_EXPR), 0),
            func.coalesce(func.sum(social), 0),
            func.coalesce(func.sum(personal), 0),
            func.coalesce(func.sum(case((T.nature == "loan_given", T.amount), else_=literal(0))), 0),
            func.coalesce(func.sum(case((T.nature == "reimbursement", T.amount), else_=literal(0))), 0),
            func.count(T.id),
            func.count(case((T.nature == "expense", T.id))),
        ).where(base_filter(user_id, start, end))
    ).one()
    d = [Decimal(x) for x in row[:8]]
    return PeriodTotals(*d, transaction_count=row[8], expense_count=row[9])


def net_spending(db: Session, user_id: uuid.UUID, start: datetime, end: datetime,
                 category_id: uuid.UUID | None = None) -> Decimal:
    q = select(func.coalesce(func.sum(SPEND_EXPR), 0)).where(base_filter(user_id, start, end))
    if category_id is not None:
        q = q.where(T.category_id == category_id)
    return Decimal(db.scalar(q))


# ------------------------------------------------------------------ people ledger
@dataclass
class PersonSummary:
    person: Person
    spent_for: Decimal  # social spending attributed to the person (treats, gifts, their share I covered)
    received_from: Decimal  # reimbursements + money they lent me
    lent: Decimal
    balance: Decimal  # >0 they owe me, <0 I owe them
    transaction_count: int
    last_activity: datetime | None


def _ledger_rows_query(user_id: uuid.UUID, person_id: uuid.UUID | None = None):
    """Each row: (person_id, txn_id, occurred_at, delta, kind). delta>0 means
    the person owes me more after this row."""
    ok = and_(T.user_id == user_id, T.status == "success")
    direct = (
        select(
            T.person_id.label("pid"),
            T.id.label("tid"),
            T.occurred_at.label("at"),
            case(
                (T.nature.in_(("loan_given", "repayment")), T.amount),
                (T.nature.in_(("reimbursement", "borrowed")), -T.amount),
                else_=literal(0),
            ).label("delta"),
            T.nature.label("kind"),
        )
        .where(ok, T.person_id.is_not(None), T.nature.in_(("loan_given", "repayment", "reimbursement", "borrowed")))
    )
    splits = (
        select(
            ExpenseSplit.person_id.label("pid"),
            T.id.label("tid"),
            T.occurred_at.label("at"),
            ExpenseSplit.share_amount.label("delta"),
            literal("split_share").label("kind"),
        )
        .join(T, T.id == ExpenseSplit.transaction_id)
        .where(ok, T.nature == "expense", T.paid_by_person_id.is_(None))
    )
    paid_for_me = (
        select(
            T.paid_by_person_id.label("pid"),
            T.id.label("tid"),
            T.occurred_at.label("at"),
            (-func.coalesce(T.my_share, T.amount)).label("delta"),
            literal("paid_for_me").label("kind"),
        ).where(ok, T.nature == "expense", T.paid_by_person_id.is_not(None))
    )
    u = direct.union_all(splits, paid_for_me).subquery()
    q = select(u)
    if person_id is not None:
        q = q.where(u.c.pid == person_id)
    return q, u


def person_balances(db: Session, user_id: uuid.UUID) -> dict[uuid.UUID, Decimal]:
    _, u = _ledger_rows_query(user_id)
    rows = db.execute(select(u.c.pid, func.sum(u.c.delta)).group_by(u.c.pid)).all()
    return {pid: Decimal(v) for pid, v in rows if pid is not None}


def person_ledger(db: Session, user_id: uuid.UUID, person_id: uuid.UUID) -> list[dict]:
    q, u = _ledger_rows_query(user_id, person_id)
    rows = db.execute(q.order_by(u.c.at)).all()
    running = ZERO
    out = []
    for r in rows:
        running += Decimal(r.delta)
        out.append({"transaction_id": r.tid, "occurred_at": r.at, "kind": r.kind,
                    "delta": Decimal(r.delta), "running_balance": running})
    return out


def people_summaries(db: Session, user_id: uuid.UUID, start: datetime | None = None,
                     end: datetime | None = None) -> list[PersonSummary]:
    people = list(db.scalars(select(Person).where(Person.user_id == user_id).order_by(Person.name)))
    balances = person_balances(db, user_id)
    conds = [T.user_id == user_id, T.status == "success", T.person_id.is_not(None)]
    if start is not None:
        conds.append(T.occurred_at >= start)
    if end is not None:
        conds.append(T.occurred_at < end)
    rows = db.execute(
        select(
            T.person_id,
            func.coalesce(func.sum(case((and_(T.nature == "expense", T.purpose.in_(SOCIAL_PURPOSES)), SPEND_EXPR),
                                        else_=literal(0))), 0),
            func.coalesce(func.sum(case((T.nature.in_(("reimbursement", "borrowed")), T.amount), else_=literal(0))), 0),
            func.coalesce(func.sum(case((T.nature == "loan_given", T.amount), else_=literal(0))), 0),
            func.count(T.id),
            func.max(T.occurred_at),
        ).where(*conds).group_by(T.person_id)
    ).all()
    stats = {r[0]: r for r in rows}
    out = []
    for p in people:
        r = stats.get(p.id)
        out.append(
            PersonSummary(
                person=p,
                spent_for=Decimal(r[1]) if r else ZERO,
                received_from=Decimal(r[2]) if r else ZERO,
                lent=Decimal(r[3]) if r else ZERO,
                balance=balances.get(p.id, ZERO),
                transaction_count=r[4] if r else 0,
                last_activity=r[5] if r else None,
            )
        )
    return out


def outstanding_receivables(db: Session, user_id: uuid.UUID) -> tuple[Decimal, Decimal]:
    """(total others owe me, total I owe others)."""
    bal = person_balances(db, user_id)
    owed_to_me = sum((v for v in bal.values() if v > 0), ZERO)
    i_owe = sum((-v for v in bal.values() if v < 0), ZERO)
    return owed_to_me, i_owe


def search_condition(q: str):
    like = f"%{q.lower()}%"
    return or_(
        func.lower(T.counterparty).like(like),
        func.lower(T.description).like(like),
        func.lower(T.notes).like(like),
        func.lower(T.upi_id).like(like),
        T.reference_number.like(f"%{q}%"),
    )
