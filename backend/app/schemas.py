"""Pydantic request/response models (the API contract).

Money fields are ``Decimal`` and serialise to JSON *strings* ("180.00") so no
precision is lost in transit; the frontend formats them for display.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models import CREDIT_NATURES, DEBIT_NATURES

MoneyIn = Decimal
Direction = Literal["debit", "credit"]
Nature = Literal["expense", "loan_given", "repayment", "transfer_out",
                 "income", "refund", "reversal", "reimbursement", "borrowed", "transfer_in"]
Purpose = Literal["personal", "friends", "family", "shared", "gift", "loan", "other"]
PaymentMethod = Literal["upi", "card", "cash", "netbanking", "wallet", "bank_transfer", "other"]
Status = Literal["success", "pending", "failed"]
Verification = Literal["verified", "auto", "needs_review"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------------ auth
def _strong_enough(v: str) -> str:
    if v.isdigit() or v.isalpha():
        raise ValueError("Password must mix letters and numbers/symbols")
    return v


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)

    @field_validator("password")
    @classmethod
    def strong_enough(cls, v: str) -> str:
        return _strong_enough(v)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def strong_enough(cls, v: str) -> str:
        return _strong_enough(v)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def strong_enough(cls, v: str) -> str:
        return _strong_enough(v)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str | None = None


class UserOut(ORM):
    id: uuid.UUID
    email: str
    full_name: str
    is_demo: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str | None = None  # also set as httpOnly cookie; returned for mobile clients
    user: UserOut


# -------------------------------------------------------------------- settings
class SettingsOut(ORM):
    currency: str
    locale: str
    timezone: str
    expected_monthly_income: Decimal
    budget_cycle_start_day: int
    emergency_reserve: Decimal
    reserve_goal_savings: bool
    small_txn_threshold: Decimal
    theme: str
    ingestion_consent: bool
    ingestion_consent_at: datetime | None
    onboarded: bool


class SettingsUpdate(BaseModel):
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    locale: str | None = None
    timezone: str | None = None
    expected_monthly_income: Decimal | None = Field(default=None, ge=0)
    budget_cycle_start_day: int | None = Field(default=None, ge=1, le=28)
    emergency_reserve: Decimal | None = Field(default=None, ge=0)
    reserve_goal_savings: bool | None = None
    small_txn_threshold: Decimal | None = Field(default=None, gt=0)
    theme: Literal["jarvis", "spider"] | None = None
    ingestion_consent: bool | None = None

    @field_validator("timezone")
    @classmethod
    def valid_tz(cls, v):
        if v is None:
            return v
        from zoneinfo import ZoneInfo

        try:
            ZoneInfo(v)
        except Exception:
            raise ValueError("Unknown timezone")
        return v


class OnboardingIn(BaseModel):
    monthly_income: Decimal = Field(ge=0)
    monthly_budget: Decimal = Field(ge=0)
    current_balance: Decimal
    account_name: str = Field(default="Primary account", max_length=80)
    emergency_reserve: Decimal = Field(default=Decimal("0"), ge=0)
    budget_cycle_start_day: int = Field(default=1, ge=1, le=28)
    currency: str = Field(default="INR", min_length=3, max_length=3)


# -------------------------------------------------------------------- accounts
class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["bank", "cash", "wallet", "card"] = "bank"
    institution: str | None = Field(default=None, max_length=80)
    account_mask: str | None = Field(default=None, pattern=r"^\d{3,4}$")
    opening_balance: Decimal = Decimal("0")
    opening_date: date | None = None
    is_default: bool = False


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    institution: str | None = None
    account_mask: str | None = Field(default=None, pattern=r"^\d{3,4}$")
    opening_balance: Decimal | None = None
    opening_date: date | None = None
    is_default: bool | None = None
    is_archived: bool | None = None


class AccountOut(ORM):
    id: uuid.UUID
    name: str
    kind: str
    institution: str | None
    account_mask: str | None
    opening_balance: Decimal
    opening_date: date
    is_default: bool
    is_archived: bool
    last_reported_balance: Decimal | None
    last_reported_at: datetime | None
    balance: Decimal | None = None


# ------------------------------------------------------------------ categories
class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    icon: str = Field(default="tag", max_length=32)
    color: str = Field(default="#64748b", pattern=r"^#[0-9a-fA-F]{6}$")
    parent_id: uuid.UUID | None = None


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    icon: str | None = None
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    is_archived: bool | None = None


class CategoryOut(ORM):
    id: uuid.UUID
    slug: str
    name: str
    icon: str
    color: str
    is_system: bool
    is_archived: bool
    parent_id: uuid.UUID | None


class CategoryBrief(ORM):
    id: uuid.UUID
    slug: str
    name: str
    icon: str
    color: str


# ---------------------------------------------------------------------- people
class PersonIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    relationship_type: Literal["friend", "family", "other"] = "friend"
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    upi_id: str | None = Field(default=None, max_length=120, pattern=r"^[\w.\-]+@[A-Za-z][A-Za-z0-9]+$")
    notes: str | None = Field(default=None, max_length=1000)
    remind_every_days: int = Field(default=3, ge=0, le=30)


class PersonUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    relationship_type: Literal["friend", "family", "other"] | None = None
    phone: str | None = None
    email: EmailStr | None = None
    upi_id: str | None = Field(default=None, max_length=120, pattern=r"^[\w.\-]+@[A-Za-z][A-Za-z0-9]+$")
    notes: str | None = None
    is_archived: bool | None = None
    remind_every_days: int | None = Field(default=None, ge=0, le=30)


class PersonBrief(ORM):
    id: uuid.UUID
    name: str
    relationship_type: str


class PersonOut(ORM):
    id: uuid.UUID
    name: str
    relationship_type: str
    phone: str | None
    email: str | None
    upi_id: str | None
    notes: str | None
    is_archived: bool
    remind_every_days: int = 3
    spent_for: Decimal = Decimal("0")
    received_from: Decimal = Decimal("0")
    lent: Decimal = Decimal("0")
    balance: Decimal = Decimal("0")
    transaction_count: int = 0
    last_activity: datetime | None = None


class SettleIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    direction: Literal["received", "paid"]
    settled_on: date | None = None
    account_id: uuid.UUID | None = None
    payment_method: PaymentMethod = "upi"
    note: str | None = Field(default=None, max_length=200)


# ---------------------------------------------------------------- transactions
class SplitIn(BaseModel):
    person_id: uuid.UUID
    share_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class SplitOut(ORM):
    person_id: uuid.UUID
    share_amount: Decimal
    person: PersonBrief


class TransactionBase(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    direction: Direction
    nature: Nature | None = None  # defaults: debit->expense, credit->income
    status: Status = "success"
    occurred_at: datetime
    counterparty: str | None = Field(default=None, max_length=160)
    upi_id: str | None = Field(default=None, max_length=120)
    payment_method: PaymentMethod = "upi"
    account_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    subcategory: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=500)
    reference_number: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    purpose: Purpose = "personal"
    person_id: uuid.UUID | None = None
    my_share: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    paid_by_person_id: uuid.UUID | None = None
    related_transaction_id: uuid.UUID | None = None
    splits: list[SplitIn] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, v: list[str]) -> list[str]:
        out = []
        for t in v:
            t = t.strip().lower()[:40]
            if t and t not in out:
                out.append(t)
        return out

    @model_validator(mode="after")
    def check_accounting(self):
        if self.nature is None:
            self.nature = "expense" if self.direction == "debit" else "income"
        if self.direction == "debit" and self.nature not in DEBIT_NATURES:
            raise ValueError(f"nature '{self.nature}' is not valid for a debit")
        if self.direction == "credit" and self.nature not in CREDIT_NATURES:
            raise ValueError(f"nature '{self.nature}' is not valid for a credit")
        if self.nature in ("loan_given", "repayment", "reimbursement", "borrowed") and not self.person_id:
            raise ValueError(f"a {self.nature.replace('_', ' ')} must be linked to a person")
        if self.nature in ("loan_given", "borrowed"):
            self.purpose = "loan"
        if self.splits or self.my_share is not None:
            if self.nature != "expense":
                raise ValueError("splits/my_share only apply to expenses")
            if self.my_share is None:
                raise ValueError("my_share is required when splitting an expense")
            total = self.my_share + sum((s.share_amount for s in self.splits), Decimal("0"))
            if self.splits and total != self.amount:
                raise ValueError(f"my_share + split shares ({total}) must equal the amount ({self.amount})")
            if len({s.person_id for s in self.splits}) != len(self.splits):
                raise ValueError("each person can appear only once in a split")
            if self.splits:
                self.purpose = "shared"
        if self.paid_by_person_id and self.nature != "expense":
            raise ValueError("paid_by_person only applies to expenses")
        if self.paid_by_person_id and self.splits:
            raise ValueError("an expense paid by someone else cannot also be split by you")
        return self


class TransactionIn(TransactionBase):
    pass


class TransactionUpdate(BaseModel):
    """Partial update. Accounting validation runs on the merged result."""

    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    direction: Direction | None = None
    nature: Nature | None = None
    status: Status | None = None
    occurred_at: datetime | None = None
    counterparty: str | None = None
    upi_id: str | None = None
    payment_method: PaymentMethod | None = None
    account_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    subcategory: str | None = None
    description: str | None = None
    reference_number: str | None = None
    notes: str | None = None
    tags: list[str] | None = None
    purpose: Purpose | None = None
    person_id: uuid.UUID | None = None
    my_share: Decimal | None = None
    paid_by_person_id: uuid.UUID | None = None
    splits: list[SplitIn] | None = None
    verification_status: Verification | None = None
    learn: bool = True  # store category/purpose corrections as a reusable rule
    apply_to_similar: bool = False


class TransactionOut(ORM):
    id: uuid.UUID
    amount: Decimal
    direction: str
    nature: str
    status: str
    occurred_at: datetime
    counterparty: str | None
    upi_id: str | None
    payment_method: str
    account_id: uuid.UUID | None
    category_id: uuid.UUID | None
    category: CategoryBrief | None
    subcategory: str | None
    description: str | None
    reference_number: str | None
    source: str
    notes: str | None
    tags: list[str]
    confidence: Decimal
    verification_status: str
    purpose: str
    person_id: uuid.UUID | None
    person: PersonBrief | None
    my_share: Decimal | None
    paid_by_person_id: uuid.UUID | None
    related_transaction_id: uuid.UUID | None
    reported_balance: Decimal | None
    splits: list[SplitOut]
    is_demo: bool
    created_at: datetime


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int
    pages: int


class BulkAction(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    action: Literal["delete", "categorize", "set_purpose", "verify", "add_tag"]
    category_id: uuid.UUID | None = None
    purpose: Purpose | None = None
    tag: str | None = Field(default=None, max_length=40)


# ------------------------------------------------------------------- ingestion
class IngestIn(BaseModel):
    text: str = Field(min_length=5, max_length=2000)
    channel: Literal["sms", "notification", "paste"] = "paste"
    sender: str | None = Field(default=None, max_length=64)
    app_package: str | None = Field(default=None, max_length=120)
    received_at: datetime | None = None


class IngestBatchIn(BaseModel):
    events: list[IngestIn] = Field(min_length=1, max_length=100)


class IngestResult(BaseModel):
    event_id: uuid.UUID
    status: str
    message_type: str
    reason: str | None = None
    confidence: float
    transaction: TransactionOut | None = None
    parsed: dict | None = None
    # For a newly captured payment: the Yes/No question the phone shows,
    # e.g. "You spent ₹20 at Ravi Stores, right?".
    question: str | None = None


class SpendCheckIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    upi_id: str | None = Field(default=None, max_length=120)
    person_id: uuid.UUID | None = None


class CaptureAnswerIn(BaseModel):
    answer: Literal["yes", "no"]


class ParsePreviewOut(BaseModel):
    message_type: str
    is_transaction: bool
    parsed: dict


class ReviewEventOut(ORM):
    id: uuid.UUID
    channel: str
    message_type: str
    status: str
    parsed: dict
    confidence: Decimal
    reason: str | None
    received_at: datetime
    transaction_id: uuid.UUID | None


# ---------------------------------------------------------------------- budgets
class AllocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    due_date: date | None = None


class AllocationOut(ORM):
    id: uuid.UUID
    name: str
    amount: Decimal
    due_date: date | None
    is_done: bool


class BudgetIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    period_type: Literal["monthly", "weekly", "custom"] = "monthly"
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    category_id: uuid.UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    rollover: bool = False

    @model_validator(mode="after")
    def custom_dates(self):
        if self.period_type == "custom" and (not self.start_date or not self.end_date or self.end_date < self.start_date):
            raise ValueError("custom budgets need start_date <= end_date")
        return self


class BudgetUpdate(BaseModel):
    name: str | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    rollover: bool | None = None
    is_active: bool | None = None
    start_date: date | None = None
    end_date: date | None = None


class BudgetOut(ORM):
    id: uuid.UUID
    name: str
    period_type: str
    amount: Decimal
    category_id: uuid.UUID | None
    category: CategoryBrief | None
    start_date: date | None
    end_date: date | None
    rollover: bool
    is_active: bool
    allocations: list[AllocationOut]
    # computed for the current period
    period_start: date | None = None
    period_end: date | None = None
    spent: Decimal | None = None
    carried_over: Decimal | None = None
    remaining: Decimal | None = None
    utilization: float | None = None
    status: str | None = None


# ------------------------------------------------------------------------ goals
class GoalIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    target_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    target_date: date | None = None
    icon: str = "target"


class GoalUpdate(BaseModel):
    name: str | None = None
    target_amount: Decimal | None = Field(default=None, gt=0)
    target_date: date | None = None
    icon: str | None = None
    is_archived: bool | None = None


class ContributionIn(BaseModel):
    amount: Decimal = Field(max_digits=14, decimal_places=2)
    contributed_on: date | None = None
    note: str | None = Field(default=None, max_length=200)

    @field_validator("amount")
    @classmethod
    def nonzero(cls, v):
        if v == 0:
            raise ValueError("amount cannot be zero")
        return v


class ContributionOut(ORM):
    id: uuid.UUID
    amount: Decimal
    contributed_on: date
    note: str | None


class GoalOut(ORM):
    id: uuid.UUID
    name: str
    target_amount: Decimal
    target_date: date | None
    icon: str
    is_archived: bool
    contributions: list[ContributionOut]
    saved: Decimal = Decimal("0")
    remaining: Decimal = Decimal("0")
    progress: float = 0
    recommended_weekly: Decimal | None = None
    recommended_monthly: Decimal | None = None
    days_left: int | None = None


# -------------------------------------------------------------------- recurring
class RecurringIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    direction: Direction = "debit"
    expected_amount: Decimal = Field(gt=0)
    cadence: Literal["weekly", "monthly", "yearly"] = "monthly"
    next_due_date: date
    category_id: uuid.UUID | None = None
    kind: Literal["subscription", "bill", "regular", "income"] = "regular"


class RecurringUpdate(BaseModel):
    name: str | None = None
    expected_amount: Decimal | None = Field(default=None, gt=0)
    cadence: Literal["weekly", "monthly", "yearly"] | None = None
    next_due_date: date | None = None
    status: Literal["suggested", "confirmed", "rejected"] | None = None
    category_id: uuid.UUID | None = None
    kind: Literal["subscription", "bill", "regular", "income"] | None = None


class RecurringOut(ORM):
    id: uuid.UUID
    name: str
    match_key: str
    direction: str
    expected_amount: Decimal
    cadence: str
    next_due_date: date | None
    last_seen_date: date | None
    occurrences: int
    status: str
    kind: str
    category: CategoryBrief | None


# ---------------------------------------------------------------------- rules
class RuleIn(BaseModel):
    match_type: Literal["upi", "merchant", "keyword"]
    pattern: str = Field(min_length=2, max_length=120)
    category_id: uuid.UUID | None = None
    purpose: Purpose | None = None
    person_id: uuid.UUID | None = None


class RuleOut(ORM):
    id: uuid.UUID
    match_type: str
    pattern: str
    category_id: uuid.UUID | None
    purpose: str | None
    person_id: uuid.UUID | None
    origin: str
    hit_count: int


# ------------------------------------------------------------------- assistant
class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=300)


class AskOut(BaseModel):
    answer: str
    intent: str
    data: dict | None = None
    sources: list[str] = []
    suggestions: list[str] = []
