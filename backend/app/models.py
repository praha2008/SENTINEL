"""SQLAlchemy ORM models — the relational schema of SENTINEL.

Conventions
-----------
* Primary keys are UUIDs (not guessable, safe to expose in URLs). Ownership is
  still checked on every request — an unguessable id is not access control.
* Every user-owned table carries ``user_id`` with an index, and every query in
  the service layer filters on it (see ``app/deps.py::get_owned``).
* Money is ``NUMERIC(14, 2)`` mapped to Python ``Decimal``. Never float.
* Timestamps are ``TIMESTAMP WITH TIME ZONE`` stored in UTC.
* Enum-like columns are plain strings guarded by CHECK constraints, which keeps
  migrations simple when we add a new value.

Accounting model (see README "Accounting rules")
-------------------------------------------------
A transaction has a cash ``direction`` (debit/credit) *and* a ``nature`` that
says what the money movement means economically:

  debit  natures: expense, loan_given, repayment, transfer_out
  credit natures: income, refund, reversal, reimbursement, borrowed, transfer_in

Only ``expense`` counts as spending (net of linked refunds / reversals) and only
``income`` counts as income. Loans, reimbursements and transfers move cash but
are not consumption or earnings. That is how we avoid double counting.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

Money = Numeric(14, 2)

DIRECTIONS = ("debit", "credit")
DEBIT_NATURES = ("expense", "loan_given", "repayment", "transfer_out")
CREDIT_NATURES = ("income", "refund", "reversal", "reimbursement", "borrowed", "transfer_in")
NATURES = DEBIT_NATURES + CREDIT_NATURES
STATUSES = ("success", "pending", "failed")
VERIFICATION = ("verified", "auto", "needs_review")
PURPOSES = ("personal", "friends", "family", "shared", "gift", "loan", "other")
PAYMENT_METHODS = ("upi", "card", "cash", "netbanking", "wallet", "bank_transfer", "other")
SOURCES = ("manual", "sms", "notification", "csv_import", "demo", "settlement")


def _in(col: str, values) -> str:
    return f"{col} IN (" + ",".join(f"'{v}'" for v in values) + ")"


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def user_fk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)


# --------------------------------------------------------------------------- users
class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(255), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    settings: Mapped["UserSettings"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserSettings(TimestampMixin, Base):
    __tablename__ = "user_settings"
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    locale: Mapped[str] = mapped_column(String(16), default="en-IN")
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    expected_monthly_income: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    budget_cycle_start_day: Mapped[int] = mapped_column(Integer, default=1)
    emergency_reserve: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    reserve_goal_savings: Mapped[bool] = mapped_column(Boolean, default=True)
    small_txn_threshold: Mapped[Decimal] = mapped_column(Money, default=Decimal("100"))
    theme: Mapped[str] = mapped_column(String(16), default="jarvis")
    ingestion_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    ingestion_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onboarded: Mapped[bool] = mapped_column(Boolean, default=False)

    user: Mapped[User] = relationship(back_populates="settings")
    __table_args__ = (CheckConstraint("budget_cycle_start_day BETWEEN 1 AND 28", name="ck_cycle_day"),)


class RefreshToken(Base):
    """Opaque refresh tokens (hash only). ``family_id`` groups a rotation chain so
    reuse of an already-rotated token can revoke the whole chain."""

    __tablename__ = "refresh_tokens"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PasswordResetToken(Base):
    """One-time password-reset links. Like refresh tokens, only the SHA-256 hash
    is stored, so a database leak cannot be turned into account takeovers."""

    __tablename__ = "password_reset_tokens"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ------------------------------------------------------------------- reference data
class TransactionSource(Base):
    """Lookup table of where a transaction came from (seeded by migration)."""

    __tablename__ = "transaction_sources"
    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    label: Mapped[str] = mapped_column(String(64))


class Account(TimestampMixin, Base):
    __tablename__ = "accounts"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20), default="bank")  # bank | cash | wallet | card
    institution: Mapped[str | None] = mapped_column(String(80))
    account_mask: Mapped[str | None] = mapped_column(String(8))  # last digits, e.g. "1234"
    opening_balance: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    opening_date: Mapped[date] = mapped_column(Date)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    last_reported_balance: Mapped[Decimal | None] = mapped_column(Money)
    last_reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("user_id", "account_mask", name="uq_account_mask"),
        CheckConstraint("kind IN ('bank','cash','wallet','card')", name="ck_account_kind"),
    )


class Category(TimestampMixin, Base):
    __tablename__ = "categories"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    slug: Mapped[str] = mapped_column(String(48))
    name: Mapped[str] = mapped_column(String(64))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL")
    )
    icon: Mapped[str] = mapped_column(String(32), default="circle")
    color: Mapped[str] = mapped_column(String(9), default="#64748b")
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("user_id", "slug", name="uq_category_slug"),)


class Merchant(TimestampMixin, Base):
    __tablename__ = "merchants"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(120))
    normalized_name: Mapped[str] = mapped_column(String(120))
    upi_id: Mapped[str | None] = mapped_column(String(120))
    default_category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL")
    )
    __table_args__ = (UniqueConstraint("user_id", "normalized_name", name="uq_merchant_name"),)


class Person(TimestampMixin, Base):
    __tablename__ = "people"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(80))
    relationship_type: Mapped[str] = mapped_column(String(16), default="friend")  # friend|family|other
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(255))
    upi_id: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    # Remind me about an open balance with this person every N days (0 = never).
    remind_every_days: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    last_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_person_name"),
        CheckConstraint("remind_every_days BETWEEN 0 AND 30", name="ck_person_remind"),
        Index("ix_people_user_upi", "user_id", "upi_id"),
    )


# -------------------------------------------------------------------- transactions
class Transaction(TimestampMixin, Base):
    __tablename__ = "transactions"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Money)
    direction: Mapped[str] = mapped_column(String(6))
    nature: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(10), default="success")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    counterparty: Mapped[str | None] = mapped_column(String(160))
    upi_id: Mapped[str | None] = mapped_column(String(120))
    payment_method: Mapped[str] = mapped_column(String(16), default="upi")
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    subcategory: Mapped[str | None] = mapped_column(String(64))
    merchant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="SET NULL")
    )
    description: Mapped[str | None] = mapped_column(String(500))
    reference_number: Mapped[str | None] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(32), ForeignKey("transaction_sources.code"), default="manual")
    notes: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), default=Decimal("1"))
    verification_status: Mapped[str] = mapped_column(String(14), default="verified")

    # Social / accounting fields
    purpose: Mapped[str] = mapped_column(String(10), default="personal")
    person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="SET NULL"), index=True
    )
    my_share: Mapped[Decimal | None] = mapped_column(Money)  # for shared expenses
    paid_by_person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="SET NULL")
    )  # someone else paid on my behalf -> no cash moved from my accounts
    related_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="SET NULL")
    )  # refund/reversal -> original debit
    reported_balance: Mapped[Decimal | None] = mapped_column(Money)  # "Avl Bal" from SMS
    dedupe_key: Mapped[str | None] = mapped_column(String(64))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    category: Mapped[Category | None] = relationship(lazy="joined")
    person: Mapped[Person | None] = relationship(foreign_keys=[person_id], lazy="joined")
    paid_by: Mapped[Person | None] = relationship(foreign_keys=[paid_by_person_id], lazy="joined")
    account: Mapped[Account | None] = relationship(lazy="joined")
    splits: Mapped[list["ExpenseSplit"]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_txn_amount_positive"),
        CheckConstraint(_in("direction", DIRECTIONS), name="ck_txn_direction"),
        CheckConstraint(_in("nature", NATURES), name="ck_txn_nature"),
        CheckConstraint(
            f"(direction = 'debit' AND {_in('nature', DEBIT_NATURES)}) OR "
            f"(direction = 'credit' AND {_in('nature', CREDIT_NATURES)})",
            name="ck_txn_nature_matches_direction",
        ),
        CheckConstraint(_in("status", STATUSES), name="ck_txn_status"),
        CheckConstraint(_in("verification_status", VERIFICATION), name="ck_txn_verification"),
        CheckConstraint(_in("purpose", PURPOSES), name="ck_txn_purpose"),
        CheckConstraint(_in("payment_method", PAYMENT_METHODS), name="ck_txn_payment_method"),
        CheckConstraint("my_share IS NULL OR (my_share >= 0 AND my_share <= amount)", name="ck_txn_my_share"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_txn_confidence"),
        # Idempotency: one bank reference per direction per user.
        Index(
            "uq_txn_user_ref_dir",
            "user_id",
            "reference_number",
            "direction",
            unique=True,
            postgresql_where="reference_number IS NOT NULL",
        ),
        Index("uq_txn_user_dedupe", "user_id", "dedupe_key", unique=True, postgresql_where="dedupe_key IS NOT NULL"),
        Index("ix_txn_user_time", "user_id", "occurred_at"),
        Index("ix_txn_user_cat_time", "user_id", "category_id", "occurred_at"),
        Index("ix_txn_tags", "tags", postgresql_using="gin"),
    )


class ExpenseSplit(Base):
    """Shares of a shared expense owed by other people (the user's own share is
    ``Transaction.my_share``). Invariant: my_share + sum(splits) == amount."""

    __tablename__ = "expense_splits"
    id: Mapped[uuid.UUID] = uuid_pk()
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="CASCADE"), index=True
    )
    person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("people.id", ondelete="CASCADE"))
    share_amount: Mapped[Decimal] = mapped_column(Money)
    transaction: Mapped[Transaction] = relationship(back_populates="splits")
    person: Mapped[Person] = relationship(lazy="joined")
    __table_args__ = (
        UniqueConstraint("transaction_id", "person_id", name="uq_split_person"),
        CheckConstraint("share_amount > 0", name="ck_split_positive"),
    )


class Settlement(Base):
    """History of settle-ups with a person. Cash settlements link to the
    transaction that moved the money; the ledger itself is derived from
    transactions so the two can never disagree."""

    __tablename__ = "settlements"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="CASCADE"), index=True
    )
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="CASCADE")
    )
    amount: Mapped[Decimal] = mapped_column(Money)
    direction: Mapped[str] = mapped_column(String(10))  # received | paid
    settled_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (CheckConstraint("direction IN ('received','paid')", name="ck_settlement_dir"),)


class PayeeAlias(TimestampMixin, Base):
    """The name the user gave a payee. Keyed by UPI id when known (the same shop can
    appear under different names in different banks' messages), else by the
    normalised name from the message."""

    __tablename__ = "payee_aliases"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    match_type: Mapped[str] = mapped_column(String(8))  # upi | name
    pattern: Mapped[str] = mapped_column(String(160))
    display_name: Mapped[str] = mapped_column(String(120))
    __table_args__ = (
        UniqueConstraint("user_id", "match_type", "pattern", name="uq_payee_alias"),
        CheckConstraint("match_type IN ('upi','name')", name="ck_payee_alias_type"),
    )


class TransactionRule(TimestampMixin, Base):
    """Learned / user-defined classification preference."""

    __tablename__ = "transaction_rules"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    match_type: Mapped[str] = mapped_column(String(16))  # upi | merchant | keyword
    pattern: Mapped[str] = mapped_column(String(120))  # normalised (lowercase)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id", ondelete="CASCADE")
    )
    purpose: Mapped[str | None] = mapped_column(String(10))
    person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="SET NULL")
    )
    origin: Mapped[str] = mapped_column(String(16), default="user")  # user | correction
    hit_count: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (
        UniqueConstraint("user_id", "match_type", "pattern", name="uq_rule_pattern"),
        CheckConstraint("match_type IN ('upi','merchant','keyword')", name="ck_rule_type"),
    )


# ------------------------------------------------------------------------ budgets
class Budget(TimestampMixin, Base):
    __tablename__ = "budgets"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(80))
    period_type: Mapped[str] = mapped_column(String(10), default="monthly")  # monthly|weekly|custom
    amount: Mapped[Decimal] = mapped_column(Money)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id", ondelete="CASCADE")
    )  # NULL = overall budget
    start_date: Mapped[date | None] = mapped_column(Date)  # custom periods / weekly anchor
    end_date: Mapped[date | None] = mapped_column(Date)
    rollover: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    category: Mapped[Category | None] = relationship(lazy="joined")
    allocations: Mapped[list["BudgetAllocation"]] = relationship(
        back_populates="budget", cascade="all, delete-orphan", lazy="selectin"
    )
    __table_args__ = (
        CheckConstraint("period_type IN ('monthly','weekly','custom')", name="ck_budget_period"),
        CheckConstraint("amount >= 0", name="ck_budget_amount"),
    )


class BudgetAllocation(TimestampMixin, Base):
    """Planned expenditure inside a budget (e.g. 'Lab fee ₹400 on the 20th').
    Unpaid allocations are reserved out of safe-to-spend."""

    __tablename__ = "budget_allocations"
    id: Mapped[uuid.UUID] = uuid_pk()
    budget_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("budgets.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    amount: Mapped[Decimal] = mapped_column(Money)
    due_date: Mapped[date | None] = mapped_column(Date)
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    budget: Mapped[Budget] = relationship(back_populates="allocations")


# -------------------------------------------------------------------------- goals
class SavingsGoal(TimestampMixin, Base):
    __tablename__ = "savings_goals"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(80))
    target_amount: Mapped[Decimal] = mapped_column(Money)
    target_date: Mapped[date | None] = mapped_column(Date)
    icon: Mapped[str] = mapped_column(String(32), default="target")
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    contributions: Mapped[list["GoalContribution"]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", lazy="selectin", order_by="GoalContribution.contributed_on"
    )
    __table_args__ = (CheckConstraint("target_amount > 0", name="ck_goal_target"),)


class GoalContribution(Base):
    __tablename__ = "goal_contributions"
    id: Mapped[uuid.UUID] = uuid_pk()
    goal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("savings_goals.id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Money)  # negative = withdrawal from goal
    contributed_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    goal: Mapped[SavingsGoal] = relationship(back_populates="contributions")
    __table_args__ = (CheckConstraint("amount <> 0", name="ck_contribution_nonzero"),)


# ---------------------------------------------------------------------- recurring
class RecurringTransaction(TimestampMixin, Base):
    __tablename__ = "recurring_transactions"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(120))
    match_key: Mapped[str] = mapped_column(String(160))  # normalised counterparty/upi
    direction: Mapped[str] = mapped_column(String(6))
    expected_amount: Mapped[Decimal] = mapped_column(Money)
    cadence: Mapped[str] = mapped_column(String(10))  # weekly | monthly | yearly
    next_due_date: Mapped[date | None] = mapped_column(Date)
    last_seen_date: Mapped[date | None] = mapped_column(Date)
    occurrences: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(10), default="suggested")  # suggested|confirmed|rejected
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(String(14), default="regular")  # subscription|bill|regular|income
    category: Mapped[Category | None] = relationship(lazy="joined")
    __table_args__ = (
        UniqueConstraint("user_id", "match_key", "direction", name="uq_recurring_key"),
        CheckConstraint("status IN ('suggested','confirmed','rejected')", name="ck_recurring_status"),
        CheckConstraint("cadence IN ('weekly','monthly','yearly')", name="ck_recurring_cadence"),
    )


# ---------------------------------------------------------------------- ingestion
class NotificationEvent(Base):
    """One received SMS / notification. We store a SHA-256 of the content for
    idempotency and the *parsed* fields — never the raw message body."""

    __tablename__ = "notification_events"
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    content_hash: Mapped[str] = mapped_column(String(64))
    channel: Mapped[str] = mapped_column(String(16))  # sms | notification | paste
    sender: Mapped[str | None] = mapped_column(String(64))
    app_package: Mapped[str | None] = mapped_column(String(120))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    message_type: Mapped[str] = mapped_column(String(16))  # debit|credit|otp|promo|...
    status: Mapped[str] = mapped_column(String(16))  # created|duplicate|ignored|needs_review|linked|rejected
    parsed: Mapped[dict] = mapped_column(JSONB, default=dict)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), default=Decimal("0"))
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="SET NULL")
    )
    reason: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("user_id", "content_hash", name="uq_event_hash"),
        Index("ix_event_user_status", "user_id", "status"),
    )


class IngestionLog(Base):
    """Audit trail of pipeline stages (no message content)."""

    __tablename__ = "ingestion_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("notification_events.id", ondelete="CASCADE")
    )
    stage: Mapped[str] = mapped_column(String(32))
    outcome: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
