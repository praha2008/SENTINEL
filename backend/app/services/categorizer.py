"""Intelligent categorisation engine (rule based, explainable).

Order of evaluation — the first confident match wins:
  1. User rules on exact UPI id            (learned from corrections)  conf 0.98
  2. User rules on exact merchant name                                  conf 0.95
  3. Known person (UPI id / name match)  -> Social spending, purpose     conf 0.90
  4. User keyword rules                                                 conf 0.85
  5. Built-in merchant dictionary                                       conf 0.85
  6. Built-in keyword match on description / counterparty              conf 0.65
  7. "Looks like a person" heuristic (P2P UPI)  -> Social spending      conf 0.45
  8. Fallback "Other"                                                   conf 0.20

Anything below REVIEW_THRESHOLD lands in the review queue. When the user
corrects a category we store a rule (see ``learn_from_correction``) so the
next similar transaction is classified the user's way.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category, Merchant, Person, TransactionRule

REVIEW_THRESHOLD = 0.6

DEFAULT_CATEGORIES: list[tuple[str, str, str, str]] = [
    # slug, name, lucide icon, colour
    ("food", "Food & Beverages", "coffee", "#f59e0b"),
    ("restaurants", "Restaurants", "utensils", "#f97316"),
    ("groceries", "Groceries", "shopping-basket", "#84cc16"),
    ("transport", "Travel & Transport", "bus", "#06b6d4"),
    ("shopping", "Shopping", "shopping-bag", "#ec4899"),
    ("entertainment", "Entertainment", "clapperboard", "#a855f7"),
    ("education", "Education", "graduation-cap", "#3b82f6"),
    ("healthcare", "Healthcare", "heart-pulse", "#ef4444"),
    ("accommodation", "Accommodation", "home", "#14b8a6"),
    ("subscriptions", "Subscriptions", "repeat", "#8b5cf6"),
    ("utilities", "Utilities", "zap", "#eab308"),
    ("social", "Social Spending", "users", "#e11d48"),
    ("personal", "Personal Purchases", "user", "#0ea5e9"),
    ("family", "Family Expenses", "house-heart", "#22c55e"),
    ("income", "Income", "wallet", "#10b981"),
    ("transfers", "Transfers", "arrow-left-right", "#64748b"),
    ("other", "Other", "circle-dashed", "#94a3b8"),
]

MERCHANT_CATEGORY: dict[str, str] = {
    "swiggy": "restaurants", "zomato": "restaurants", "dominos": "restaurants", "domino": "restaurants",
    "mcdonald": "restaurants", "kfc": "restaurants", "pizza hut": "restaurants", "burger king": "restaurants",
    "starbucks": "food", "chai point": "food", "canteen": "food", "cafe": "food", "bakery": "food",
    "juice": "food", "tea": "food",
    "blinkit": "groceries", "zepto": "groceries", "bigbasket": "groceries", "dmart": "groceries",
    "instamart": "groceries", "jiomart": "groceries", "kirana": "groceries",
    "uber": "transport", "ola": "transport", "rapido": "transport", "irctc": "transport", "metro": "transport",
    "redbus": "transport", "makemytrip": "transport", "indigo": "transport", "petrol": "transport",
    "fuel": "transport",
    "amazon": "shopping", "flipkart": "shopping", "myntra": "shopping", "ajio": "shopping", "nykaa": "shopping",
    "decathlon": "shopping", "meesho": "shopping",
    "bookmyshow": "entertainment", "pvr": "entertainment", "inox": "entertainment", "steam": "entertainment",
    "netflix": "subscriptions", "spotify": "subscriptions", "hotstar": "subscriptions", "youtube": "subscriptions",
    "prime video": "subscriptions", "apple.com": "subscriptions", "icloud": "subscriptions",
    "jio": "utilities", "airtel": "utilities", "vi ": "utilities", "electricity": "utilities", "bescom": "utilities",
    "recharge": "utilities", "broadband": "utilities",
    "pharmacy": "healthcare", "apollo": "healthcare", "medplus": "healthcare", "1mg": "healthcare",
    "hospital": "healthcare", "clinic": "healthcare",
    "hostel": "accommodation", "pg ": "accommodation", "rent": "accommodation",
    "college": "education", "university": "education", "udemy": "education", "coursera": "education",
    "stationery": "education", "xerox": "education", "books": "education", "exam fee": "education",
}

KEYWORD_CATEGORY: dict[str, str] = {
    "food": "food", "snack": "food", "lunch": "restaurants", "dinner": "restaurants", "breakfast": "food",
    "coffee": "food", "grocery": "groceries", "vegetable": "groceries", "milk": "groceries",
    "cab": "transport", "auto": "transport", "bus": "transport", "train": "transport", "ticket": "transport",
    "movie": "entertainment", "game": "entertainment", "concert": "entertainment",
    "subscription": "subscriptions", "bill": "utilities", "medicine": "healthcare", "doctor": "healthcare",
    "fees": "education", "course": "education", "gift": "social", "treat": "social", "birthday": "social",
    "salary": "income", "stipend": "income", "pocket money": "income", "allowance": "income",
}

MERCHANT_WORDS = re.compile(
    r"(pvt|ltd|limited|store|stores|mart|enterprises|services|traders|restaurant|hotel|cafe|shop|"
    r"technologies|payments|bank|retail|foods|merchant|@paytm|@ybl\.merchant|razorpay|billdesk)",
    re.I,
)


@dataclass
class Classification:
    category_slug: str
    confidence: float
    reason: str
    purpose: str | None = None
    person_id: uuid.UUID | None = None
    rule_id: uuid.UUID | None = None

    @property
    def needs_review(self) -> bool:
        return self.confidence < REVIEW_THRESHOLD


def normalise(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def looks_like_person_upi(upi: str | None, counterparty: str | None) -> bool:
    """P2P UPI ids are usually <name or phone>@<bank handle>; merchants usually
    carry business words. This is a heuristic, hence its low confidence."""
    if not upi and not counterparty:
        return False
    text = f"{upi or ''} {counterparty or ''}"
    if MERCHANT_WORDS.search(text):
        return False
    lower = text.lower()
    if any(k in lower for k in MERCHANT_CATEGORY):
        return False
    if upi:
        handle = upi.split("@")[0]
        return bool(re.fullmatch(r"[a-z][a-z.\-_]{1,30}\d{0,4}|\d{10}", handle))
    return bool(counterparty and re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+){0,2}", counterparty.strip()))


class Categorizer:
    """Loads one user's rules/people/categories once, then classifies many
    transactions (CSV import, ingestion) without extra queries."""

    def __init__(self, db: Session, user_id: uuid.UUID):
        self.db = db
        self.user_id = user_id
        self.rules = list(db.scalars(select(TransactionRule).where(TransactionRule.user_id == user_id)))
        self.people = list(
            db.scalars(select(Person).where(Person.user_id == user_id, Person.is_archived.is_(False)))
        )
        self.categories = {
            c.slug: c for c in db.scalars(select(Category).where(Category.user_id == user_id))
        }
        self.categories_by_id = {c.id: c for c in self.categories.values()}
        self._merchants: dict[str, Merchant] | None = None

    def merchant_for(self, name: str | None, upi_id: str | None, category_id: uuid.UUID | None) -> Merchant | None:
        """Upsert the merchant directory entry for a payee (used for top-merchant
        analytics and future per-merchant defaults). Cached per instance so bulk
        imports don't issue one query per row."""
        key = normalise(name)
        if not key:
            return None
        if self._merchants is None:
            self._merchants = {m.normalized_name: m for m in self.db.scalars(
                select(Merchant).where(Merchant.user_id == self.user_id))}
        m = self._merchants.get(key)
        if m is None:
            m = Merchant(id=uuid.uuid4(), user_id=self.user_id, name=name[:120], normalized_name=key[:120],
                         upi_id=upi_id, default_category_id=category_id)
            self.db.add(m)
            self._merchants[key] = m
        return m

    def category_id(self, slug: str) -> uuid.UUID | None:
        c = self.categories.get(slug) or self.categories.get("other")
        return c.id if c else None

    def _rule_result(self, rule: TransactionRule, conf: float, reason: str) -> Classification:
        cat = self.categories_by_id.get(rule.category_id) if rule.category_id else None
        return Classification(
            category_slug=cat.slug if cat else "other",
            confidence=conf,
            reason=reason,
            purpose=rule.purpose,
            person_id=rule.person_id,
            rule_id=rule.id,
        )

    def match_person(self, upi: str | None, counterparty: str | None) -> Person | None:
        upi_n = normalise(upi)
        cp = normalise(counterparty)
        for p in self.people:
            if upi_n and p.upi_id and normalise(p.upi_id) == upi_n:
                return p
        for p in self.people:
            name = normalise(p.name)
            if cp and name and (cp == name or cp.split(" ")[0] == name.split(" ")[0] and len(name) > 2):
                return p
        return None

    def classify(
        self, *, direction: str, counterparty: str | None, upi_id: str | None, description: str | None
    ) -> Classification:
        upi_n = normalise(upi_id)
        cp_n = normalise(counterparty)
        text = f"{cp_n} {upi_n} {normalise(description)}"

        for r in self.rules:
            if r.match_type == "upi" and upi_n and r.pattern == upi_n:
                return self._rule_result(r, 0.98, f"Your rule for UPI {upi_id}")
        for r in self.rules:
            if r.match_type == "merchant" and cp_n and r.pattern == cp_n:
                return self._rule_result(r, 0.95, f"Your rule for '{counterparty}'")

        person = self.match_person(upi_id, counterparty)
        if person is not None:
            purpose = "family" if person.relationship_type == "family" else "friends"
            if direction == "credit":
                return Classification("income" if purpose == "family" else "transfers", 0.8,
                                      f"Money from {person.name}", purpose, person.id)
            slug = "family" if purpose == "family" else "social"
            return Classification(slug, 0.9, f"Payment to {person.name}", purpose, person.id)

        for r in self.rules:
            if r.match_type == "keyword" and r.pattern and r.pattern in text:
                return self._rule_result(r, 0.85, f"Your keyword rule '{r.pattern}'")

        if direction == "credit":
            for kw, slug in KEYWORD_CATEGORY.items():
                if slug == "income" and kw in text:
                    return Classification("income", 0.75, f"Keyword '{kw}'")
            return Classification("income", 0.5, "Incoming money (unclassified source)")

        for kw, slug in MERCHANT_CATEGORY.items():
            if kw in text:
                return Classification(slug, 0.85, f"Known merchant '{kw.strip()}'")
        for kw, slug in KEYWORD_CATEGORY.items():
            if kw in text and slug != "income":
                return Classification(slug, 0.65, f"Keyword '{kw}'")
        if looks_like_person_upi(upi_id, counterparty):
            return Classification("social", 0.45, "Looks like a payment to a person", "friends")
        return Classification("other", 0.2, "No rule matched")


def learn_from_correction(
    db: Session,
    user_id: uuid.UUID,
    *,
    upi_id: str | None,
    counterparty: str | None,
    category_id: uuid.UUID | None,
    purpose: str | None,
    person_id: uuid.UUID | None,
) -> TransactionRule | None:
    """Persist the user's correction as a reusable preference (upsert)."""
    if upi_id:
        match_type, pattern = "upi", normalise(upi_id)
    elif counterparty:
        match_type, pattern = "merchant", normalise(counterparty)
    else:
        return None
    rule = db.scalar(
        select(TransactionRule).where(
            TransactionRule.user_id == user_id,
            TransactionRule.match_type == match_type,
            TransactionRule.pattern == pattern,
        )
    )
    if rule is None:
        rule = TransactionRule(user_id=user_id, match_type=match_type, pattern=pattern, origin="correction")
        db.add(rule)
    if category_id is not None:
        rule.category_id = category_id
    if purpose is not None:
        rule.purpose = purpose
    if person_id is not None:
        rule.person_id = person_id
    return rule
