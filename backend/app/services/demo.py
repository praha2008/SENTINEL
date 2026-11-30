"""Demo mode: realistic *fictional* data for a college student.

Demo data only ever lives in accounts flagged ``is_demo`` (and every demo
transaction carries ``is_demo=True``), so it can never mix with a real user's
records. Dates are generated relative to "today" so the demo always looks
current. The random generator is seeded, so a given day produces the same data.
"""
from __future__ import annotations

import random
import secrets
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Account,
    Budget,
    BudgetAllocation,
    ExpenseSplit,
    GoalContribution,
    Person,
    RecurringTransaction,
    SavingsGoal,
    Transaction,
    User,
    UserSettings,
)
from app.services import auth as auth_service
from app.services import recurring
from app.services.budget_engine import monthly_period
from app.services.categorizer import Categorizer

DEMO_ALLOWANCE = Decimal("3000")  # configurable example allowance — only used for demo data
TZ = "Asia/Kolkata"

CANTEEN = [("Campus Canteen", "canteen.vit@okhdfcbank", 25, 70), ("Chai Point", "chaipoint@ybl", 20, 60),
           ("Juice Corner", "juicecorner@paytm", 30, 60)]
DELIVERY = [("Swiggy", "swiggy@icici", 140, 320), ("Zomato", "zomato@hdfcbank", 150, 300)]
TRANSPORT = [("Rapido", "rapido@ybl", 35, 90), ("Metro Card Recharge", "metro.recharge@okaxis", 100, 100),
             ("Uber", "uber@axisbank", 90, 180)]
STUDY = [("Xerox & Stationery", "xeroxshop@okicici", 20, 80), ("Campus Bookstore", "bookstore@ybl", 80, 160)]


def _at(d: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(d, time(hour, minute), ZoneInfo(TZ))


def create_demo_user(db: Session) -> User:
    cleanup_old_demo_users(db)
    email = f"demo-{secrets.token_hex(4)}@demo.sentinel.local"
    user = auth_service.register(db, email, secrets.token_urlsafe(16) + "a1", "Demo Student", is_demo=True)
    seed(db, user)
    return user


def cleanup_old_demo_users(db: Session, max_age_hours: int = 24) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    res = db.execute(delete(User).where(User.is_demo.is_(True), User.created_at < cutoff,
                                        User.email.like("%@demo.sentinel.local")))
    db.commit()
    return res.rowcount or 0


def reset_user_data(db: Session, user: User) -> None:
    for model in (Transaction, Budget, SavingsGoal, RecurringTransaction, Person):
        db.execute(delete(model).where(model.user_id == user.id))
    db.commit()


def seed(db: Session, user: User, today: date | None = None) -> None:
    if not user.is_demo:
        raise ValueError("Demo data can only be seeded into demo accounts")
    today = today or datetime.now(ZoneInfo(TZ)).date()
    rng = random.Random(today.toordinal())

    s = db.get(UserSettings, user.id)
    s.expected_monthly_income = DEMO_ALLOWANCE
    s.emergency_reserve = Decimal("200")
    s.ingestion_consent = True
    s.ingestion_consent_at = datetime.now(timezone.utc)
    s.onboarded = True
    s.timezone = TZ

    cur_start, _ = monthly_period(today, 1)
    p2_start, _ = monthly_period(cur_start - timedelta(days=1), 1)
    p1_start, _ = monthly_period(p2_start - timedelta(days=1), 1)

    acc = db.scalar(select(Account).where(Account.user_id == user.id, Account.is_default.is_(True)))
    acc.name, acc.institution, acc.account_mask = "SBI Savings", "State Bank of India", "1234"
    acc.opening_balance, acc.opening_date = Decimal("850.00"), p1_start
    cash = Account(user_id=user.id, name="Cash wallet", kind="cash", opening_balance=Decimal("300"),
                   opening_date=p1_start)
    db.add(cash)

    people = {
        "rahul": Person(user_id=user.id, name="Rahul", relationship_type="friend", upi_id="rahul@okaxis"),
        "priya": Person(user_id=user.id, name="Priya", relationship_type="friend", upi_id="priya.s@okicici"),
        "arjun": Person(user_id=user.id, name="Arjun", relationship_type="friend", upi_id="arjun99@ybl"),
        "sneha": Person(user_id=user.id, name="Sneha", relationship_type="friend", upi_id="sneha@oksbi",
                        phone="+91 98xxxxxx21"),
        "dad": Person(user_id=user.id, name="Dad", relationship_type="family", upi_id="dad@oksbi"),
    }
    db.add_all(people.values())
    db.flush()
    cz = Categorizer(db, user.id)
    cat = cz.category_id

    txns: list[Transaction] = []
    ref_counter = [433500000000 + rng.randint(1000, 9999) * 1000]

    def ref() -> str:
        ref_counter[0] += rng.randint(3, 97)
        return str(ref_counter[0])

    def add(d: date, amount, direction, counterparty, upi=None, *, nature=None, category=None, purpose=None,
            person=None, hour=None, method="upi", account=None, **kw) -> Transaction | None:
        if d > today:
            return None
        nature = nature or ("expense" if direction == "debit" else "income")
        t = Transaction(
            id=uuid.uuid4(), user_id=user.id, account_id=(account or acc).id, amount=Decimal(str(amount)),
            direction=direction, nature=nature, status="success",
            occurred_at=_at(d, hour if hour is not None else rng.randint(9, 21), rng.randint(0, 59)),
            counterparty=counterparty, upi_id=upi, payment_method=method, source="demo", is_demo=True,
            reference_number=ref() if method == "upi" else None, tags=kw.pop("tags", []), **kw,
        )
        if person is not None:
            t.person_id = person.id
        if category:
            t.category_id, t.confidence, t.verification_status = cat(category), Decimal("1"), "verified"
        else:
            r = cz.classify(direction=direction, counterparty=counterparty, upi_id=upi, description=t.description)
            t.category_id, t.confidence = cat(r.category_slug), Decimal(str(r.confidence))
            t.verification_status = "auto" if r.confidence >= 0.6 else "needs_review"
            if r.person_id and not t.person_id:
                t.person_id = r.person_id
            if r.purpose and purpose is None:
                purpose = r.purpose
        t.purpose = purpose or ("loan" if nature in ("loan_given", "borrowed") else "personal")
        txns.append(t)
        return t

    for idx, start in enumerate((p1_start, p2_start, cur_start)):
        _, end = monthly_period(start, 1)
        day = lambda n: start + timedelta(days=min(n, (end - start).days))  # noqa: E731
        add(day(0), DEMO_ALLOWANCE, "credit", "Dad", "dad@oksbi", category="income", person=people["dad"],
            hour=10, description="Monthly pocket money", purpose="family")
        add(day(4), 59, "debit", "Spotify", "spotify@hdfcbank", hour=8, description="Spotify Premium (student)")
        add(day(11), 239, "debit", "Jio", "jio.recharge@ybl", hour=19, description="Mobile recharge")

        for _ in range(8):
            n, u, lo, hi = rng.choice(CANTEEN)
            add(day(rng.randint(1, 29)), rng.randint(lo, hi), "debit", n, u, hour=rng.choice([10, 13, 16, 17]))
        for _ in range(2):
            n, u, lo, hi = rng.choice(DELIVERY)
            add(day(rng.randint(2, 28)), rng.randint(lo, hi), "debit", n, u, hour=rng.choice([20, 21, 22]))
        for _ in range(3):
            n, u, lo, hi = rng.choice(TRANSPORT)
            add(day(rng.randint(1, 28)), rng.randint(lo, hi), "debit", n, u)
        for _ in range(2):
            n, u, lo, hi = rng.choice(STUDY)
            add(day(rng.randint(3, 25)), rng.randint(lo, hi), "debit", n, u, category="education")

        # Spending on friends — the core of this persona's problem.
        for _ in range(3):
            who = rng.choice(["rahul", "priya", "arjun"])
            p = people[who]
            add(day(rng.randint(1, 28)), rng.choice([60, 80, 120, 150, 180, 220]), "debit", p.name, p.upi_id,
                category="social", purpose="friends", person=p,
                description=rng.choice(["Snacks for us", "Chai & samosa treat", "Paid for their lunch", "Coffee run"]))
        # Weekend treat (more spending on weekends)
        for wk in range(2):
            d = day(5 + wk * 10)
            d = d + timedelta(days=(5 - d.weekday()) % 7)
            add(d, rng.choice([160, 190, 220]), "debit", rng.choice(["Domino's", "Burger King", "Cafe Coffee Day"]),
                None, category="restaurants", purpose="friends", method="card",
                description="Weekend hangout - I paid", hour=20)

        # Shared pizza night: I paid ₹600, my share ₹200, Rahul & Arjun owe ₹200 each.
        shared = add(day(13), 600, "debit", "Pizza Hut", "pizzahut@icici", category="restaurants",
                     purpose="shared", description="Pizza night (split 3 ways)", my_share=Decimal("200"), hour=21)
        if shared is not None:
            shared.splits = [ExpenseSplit(person_id=people["rahul"].id, share_amount=Decimal("200")),
                             ExpenseSplit(person_id=people["arjun"].id, share_amount=Decimal("200"))]
            add(day(16), 200, "credit", "Rahul", "rahul@okaxis", nature="reimbursement", person=people["rahul"],
                category="transfers", purpose="friends", description="Rahul paid back pizza share")

        if idx == 0:
            add(day(20), 300, "debit", "Sneha", "sneha@oksbi", category="social", purpose="gift",
                person=people["sneha"], description="Birthday gift for Sneha")
            add(day(18), 380, "debit", "redBus", "redbus@hdfcbank", description="Bus ticket home", hour=11)
            add(day(24), 200, "credit", "Arjun", "arjun99@ybl", nature="reimbursement", person=people["arjun"],
                category="transfers", purpose="friends", description="Arjun paid back pizza share")
        if idx == 1:
            add(day(6), 500, "debit", "Arjun", "arjun99@ybl", nature="loan_given", person=people["arjun"],
                category="transfers", description="Lent for exam fees")
            order = add(day(9), 799, "debit", "Amazon", "amazon@apl", description="Earphones order", hour=14)
            if order is not None:
                add(day(12), 799, "credit", "Amazon", "amazon@apl", nature="refund",
                    category=None, related_transaction_id=order.id, description="Refund - item returned")
            add(day(22), 350, "debit", "BookMyShow", "bookmyshow@hdfcbank", purpose="friends",
                description="Movie tickets (my treat)", hour=18)
        if idx == 2:
            add(day(3), 300, "credit", "Arjun", "arjun99@ybl", nature="reimbursement", person=people["arjun"],
                category="transfers", purpose="loan", description="Partial repayment of loan")
            add(day(8), 150, "debit", "PVR Cinemas", None, category="entertainment", purpose="friends",
                paid_by_person_id=people["priya"].id, description="Priya paid for my ticket", method="other",
                account=None)

    # Fix refunds: inherit category/purpose from originals; cash/paid-by rows
    by_id = {t.id: t for t in txns}
    for t in txns:
        if t.nature == "refund" and t.related_transaction_id in by_id:
            o = by_id[t.related_transaction_id]
            t.category_id, t.purpose, t.verification_status = o.category_id, o.purpose, "auto"
        if t.paid_by_person_id:
            t.account_id = None
    # A few cash payments from the wallet
    for t in txns[5:40:9]:
        if t.nature == "expense" and t.amount < 100 and not t.splits:
            t.account_id, t.payment_method, t.reference_number = cash.id, "cash", None

    db.add_all(txns)

    budget = Budget(user_id=user.id, name="Monthly allowance", period_type="monthly", amount=DEMO_ALLOWANCE,
                    rollover=False)
    budget.allocations = [BudgetAllocation(name="Lab record book", amount=Decimal("150"),
                                           due_date=min(monthly_period(today, 1)[1], today + timedelta(days=5)))]
    db.add_all([
        budget,
        Budget(user_id=user.id, name="Eating out", period_type="monthly", amount=Decimal("900"),
               category_id=cat("restaurants")),
        Budget(user_id=user.id, name="Friends & treats", period_type="monthly", amount=Decimal("500"),
               category_id=cat("social")),
        Budget(user_id=user.id, name="Weekly snacks", period_type="weekly", amount=Decimal("250"),
               category_id=cat("food")),
    ])
    hp = SavingsGoal(user_id=user.id, name="Wireless headphones", target_amount=Decimal("2500"),
                     target_date=today + timedelta(days=90), icon="headphones")
    hp.contributions = [GoalContribution(amount=Decimal("200"), contributed_on=p2_start + timedelta(days=2),
                                         note="Saved from October"),
                        GoalContribution(amount=Decimal("100"), contributed_on=cur_start + timedelta(days=1))]
    ef = SavingsGoal(user_id=user.id, name="Emergency fund", target_amount=Decimal("1000"),
                     target_date=today + timedelta(days=150), icon="shield")
    ef.contributions = [GoalContribution(amount=Decimal("100"), contributed_on=p1_start + timedelta(days=3))]
    db.add_all([hp, ef])
    db.commit()

    for r in recurring.detect(db, user.id, today):
        if r.match_key.startswith(("spotify", "jio", "dad")):
            r.status = "confirmed"
    db.commit()

    # Run a few real bank messages through the ingestion pipeline so the
    # review queue / ingestion log have authentic entries.
    from app.services.ingestion import Pipeline

    pipe = Pipeline(db, user, db.get(UserSettings, user.id))
    now = datetime.now(timezone.utc)
    d = today.strftime("%d-%b-%y")
    samples = [
        f"Your A/c XX1234 is debited by Rs.95.00 on {d} through UPI to RAHUL@OKAXIS.",
        "482913 is your OTP for a transaction of Rs.95.00. Do not share it with anyone. -SBI",
        "Congratulations! You are pre-approved for an instant loan of Rs.50,000. Apply now!",
        f"Dear UPI user A/C X1234 debited by 45.0 on date {today.strftime('%d%b%y')} trf to RAMESH K "
        f"Refno {ref()}. If not u? call 1800111109. -SBI",
    ]
    for text in samples:
        try:
            pipe.ingest(text, channel="sms", received_at=now)
        except Exception:  # never let demo seeding fail on a sample
            db.rollback()
