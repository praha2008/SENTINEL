"""Transaction ingestion pipeline (SMS / notification / pasted text).

    receive -> consent check -> idempotency (content hash) -> parse (deterministic)
      -> classify message type -> validate -> account mapping -> duplicate check
      -> refund/reversal linking -> categorise -> save -> audit log -> cache bust

Privacy: the raw text is used in memory only. We persist a SHA-256 hash (for
idempotency) and the parsed, structured fields — never the message body — and
the audit log records stage outcomes, not content.
"""
from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.cache import bump_user_version
from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.core.logging import log_event
from app.models import Account, IngestionLog, NotificationEvent, Transaction, User, UserSettings
from app.services import payees
from app.services import sms_parser as P
from app.services.categorizer import REVIEW_THRESHOLD, Categorizer, normalise
from app.services.transactions import auto_classify, default_account

log = logging.getLogger("sentinel.ingestion")
T = Transaction
PARSE_REVIEW_THRESHOLD = 0.5
DUP_WINDOW = timedelta(minutes=15)


def content_hash(user_id: uuid.UUID, text: str) -> str:
    norm = " ".join(text.split()).lower()
    return hashlib.sha256(f"{user_id}:{norm}".encode()).hexdigest()


class Pipeline:
    def __init__(self, db: Session, user: User, settings: UserSettings):
        self.db = db
        self.user = user
        self.settings = settings
        self._categorizer: Categorizer | None = None

    @property
    def categorizer(self) -> Categorizer:
        if self._categorizer is None:
            self._categorizer = Categorizer(self.db, self.user.id)
        return self._categorizer

    def _log(self, event: NotificationEvent | None, stage: str, outcome: str, detail: str | None = None):
        self.db.add(IngestionLog(user_id=self.user.id, event_id=event.id if event else None, stage=stage,
                                 outcome=outcome, detail=(detail or "")[:300] or None))

    # ------------------------------------------------------------------ main
    def ingest(self, text: str, channel: str = "paste", sender: str | None = None,
               app_package: str | None = None, received_at: datetime | None = None) -> dict:
        if channel in ("sms", "notification") and not self.settings.ingestion_consent:
            raise Forbidden("Automatic ingestion is disabled. Enable it in Settings > Data & privacy first.")
        received_at = received_at or datetime.now(timezone.utc)
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=timezone.utc)

        h = content_hash(self.user.id, text)
        existing = self.db.scalar(select(NotificationEvent).where(
            NotificationEvent.user_id == self.user.id, NotificationEvent.content_hash == h))
        if existing is not None:
            # Idempotent: the same message delivered twice (retry, SMS + re-upload) is a no-op.
            return self._result(existing, "duplicate", "Message already processed", existing_txn=True)

        parsed = P.parse_message(text, sender=sender, received_at=received_at, tz_name=self.settings.timezone)
        event = NotificationEvent(
            id=uuid.uuid4(), user_id=self.user.id, content_hash=h, channel=channel, sender=sender,
            app_package=app_package, received_at=received_at, message_type=parsed.message_type,
            status="processing", parsed=parsed.to_public_dict(), confidence=Decimal(str(parsed.confidence)),
        )
        self.db.add(event)
        self.db.flush()
        self._log(event, "parse", parsed.message_type, f"bank={parsed.bank} template={parsed.template}")
        log_event(log, "ingest_parsed", user=str(self.user.id), type=parsed.message_type,
                  confidence=parsed.confidence, channel=channel)

        try:
            outcome = self._route(event, parsed)
        except Exception:
            self.db.rollback()
            raise
        self.db.commit()
        bump_user_version(self.user.id)
        return outcome

    def _route(self, event: NotificationEvent, p: P.ParsedMessage) -> dict:
        if p.message_type in (P.OTP, P.PROMO):
            return self._finish(event, "ignored", f"{p.message_type} message - not a transaction")
        if p.message_type == P.BALANCE:
            if p.account_mask and p.available_balance is not None:
                acc = self._account_for_mask(p.account_mask, create=False)
                if acc:
                    acc.last_reported_balance = p.available_balance
                    acc.last_reported_at = event.received_at
            return self._finish(event, "ignored", "Balance enquiry - not a transaction")
        if p.message_type == P.UNKNOWN:
            return self._finish(event, "ignored", "Not recognised as a financial transaction")
        if p.amount is None or p.confidence < PARSE_REVIEW_THRESHOLD:
            return self._finish(event, "needs_review", "Low parsing confidence - please review")

        if p.message_type == P.FAILED:
            pending = self._find_match(p, statuses=("pending",))
            if pending is not None:
                pending.status = "failed"
                return self._finish(event, "updated", "Pending transaction marked as failed", pending)
            return self._finish(event, "ignored", "Failed transaction - no money moved")

        # Same payment reported again (e.g. bank SMS + GPay notification)?
        dup = self._find_match(p, statuses=("success", "pending"))
        if dup is not None:
            if dup.status == "pending" and p.message_type != P.PENDING:
                dup.status = "success"
                dup.reference_number = dup.reference_number or p.reference
                return self._finish(event, "updated", "Pending transaction confirmed", dup)
            self._log(event, "dedupe", "duplicate", f"matched={dup.id}")
            return self._finish(event, "duplicate", "Duplicate of an existing transaction", dup)

        txn = self._build_transaction(p, event)
        self.db.add(txn)
        self.db.flush()
        self._log(event, "save", "created", f"confidence={txn.confidence}")
        return self._finish(event, "created", None, txn)

    # -------------------------------------------------------------- helpers
    def _finish(self, event: NotificationEvent, status: str, reason: str | None, txn: Transaction | None = None):
        event.status = status
        event.reason = reason
        if txn is not None:
            event.transaction_id = txn.id
        self._log(event, "finish", status, reason)
        return self._result(event, status, reason)

    def _result(self, event: NotificationEvent, status: str, reason: str | None, existing_txn: bool = False):
        txn = self.db.get(Transaction, event.transaction_id) if event.transaction_id else None
        return {"event_id": event.id, "status": status, "message_type": event.message_type, "reason": reason,
                "confidence": float(event.confidence), "transaction": txn, "parsed": event.parsed}

    def _account_for_mask(self, mask: str | None, create: bool = True, reported: Decimal | None = None,
                          amount: Decimal | None = None, direction: str | None = None,
                          bank: str | None = None, when: datetime | None = None) -> Account:
        if mask:
            acc = self.db.scalar(select(Account).where(Account.user_id == self.user.id,
                                                       Account.account_mask == mask[-4:]))
            if acc is not None or not create:
                return acc
            # New account discovered from an SMS: back-solve the opening balance
            # from the reported balance so the computed balance matches the bank.
            opening = Decimal("0")
            if reported is not None and amount is not None:
                opening = reported + amount if direction == "debit" else reported - amount
            acc = Account(user_id=self.user.id, name=f"{bank or 'Bank'} ··{mask[-4:]}", kind="bank",
                          institution=bank, account_mask=mask[-4:], opening_balance=opening,
                          opening_date=(when or datetime.now(timezone.utc)).date())
            self.db.add(acc)
            self.db.flush()
            return acc
        return default_account(self.db, self.user.id)

    def _find_match(self, p: P.ParsedMessage, statuses: tuple[str, ...]) -> Transaction | None:
        base = [T.user_id == self.user.id, T.direction == p.direction, T.status.in_(statuses)]
        if p.reference:
            hit = self.db.scalar(select(T).where(*base, T.reference_number == p.reference))
            if hit is not None:
                return hit
        # Fallback: same amount + direction close in time, compatible counterparty/account,
        # and not carrying a *different* bank reference.
        window = DUP_WINDOW if p.date_was_parsed and p.occurred_at.hour != 12 else timedelta(hours=24)
        cands = self.db.scalars(select(T).where(
            *base, T.amount == p.amount,
            T.occurred_at.between(p.occurred_at - window, p.occurred_at + window),
        )).unique()
        cp = normalise(p.counterparty)
        # A renamed payee is stored under the user's name; compare against that too.
        alias = normalise(payees.lookup(self.db, self.user.id, p.upi_id, p.counterparty))
        for c in cands:
            if p.reference and c.reference_number and c.reference_number != p.reference:
                continue
            same_party = (not cp or not c.counterparty or normalise(c.counterparty).split(" ")[0] == cp.split(" ")[0]
                          or (alias and normalise(c.counterparty) == alias)
                          or (p.upi_id and c.upi_id and normalise(c.upi_id) == normalise(p.upi_id)))
            same_acct = not p.account_mask or not c.account or not c.account.account_mask \
                or c.account.account_mask == p.account_mask
            if same_party and same_acct:
                return c
        return None

    def _find_original(self, p: P.ParsedMessage) -> Transaction | None:
        """Locate the debit a refund/reversal belongs to."""
        base = [T.user_id == self.user.id, T.direction == "debit", T.status == "success", T.amount >= p.amount,
                T.occurred_at >= p.occurred_at - timedelta(days=60), T.occurred_at <= p.occurred_at]
        if p.reference:
            hit = self.db.scalar(select(T).where(T.user_id == self.user.id, T.direction == "debit",
                                                 T.reference_number == p.reference))
            if hit is not None:
                return hit
        conds = []
        if p.counterparty:
            conds.append(func.lower(T.counterparty).like(f"%{normalise(p.counterparty).split(' ')[0]}%"))
        if p.upi_id:
            conds.append(func.lower(T.upi_id) == normalise(p.upi_id))
        if conds:
            hit = self.db.scalar(select(T).where(*base, or_(*conds)).order_by(T.occurred_at.desc()).limit(1))
            if hit is not None:
                return hit
        # Exact amount, most recent, as a last resort (reversals rarely name the merchant).
        return self.db.scalar(select(T).where(*base, T.amount == p.amount).order_by(T.occurred_at.desc()).limit(1))

    def _build_transaction(self, p: P.ParsedMessage, event: NotificationEvent) -> Transaction:
        acc = self._account_for_mask(p.account_mask, reported=p.available_balance, amount=p.amount,
                                     direction=p.direction, bank=p.bank, when=p.occurred_at)
        if p.available_balance is not None:
            acc.last_reported_balance = p.available_balance
            acc.last_reported_at = event.received_at
        source = {"sms": "sms", "notification": "notification"}.get(event.channel, "sms")
        nature = {"refund": "refund", "reversal": "reversal"}.get(p.message_type,
                                                                 "expense" if p.direction == "debit" else "income")
        txn = Transaction(
            id=uuid.uuid4(), user_id=self.user.id, account_id=acc.id, amount=p.amount, direction=p.direction,
            nature=nature, status="pending" if p.message_type == P.PENDING else "success",
            occurred_at=p.occurred_at, counterparty=p.counterparty, upi_id=p.upi_id,
            payment_method=p.payment_method or "other", reference_number=p.reference, source=source,
            reported_balance=p.available_balance, description=f"Auto-captured from {p.bank or 'bank'} message",
            is_demo=self.user.is_demo, tags=[],
        )
        if nature in ("refund", "reversal"):
            original = self._find_original(p)
            if original is not None:
                txn.related_transaction_id = original.id
                txn.category_id = original.category_id
                txn.purpose = original.purpose
                txn.person_id = original.person_id
                txn.counterparty = txn.counterparty or original.counterparty
                txn.confidence = Decimal(str(min(p.confidence, 0.9)))
                txn.verification_status = "auto"
                self._log(event, "link", "refund_linked", f"original={original.id}")
                return txn
            self._log(event, "link", "refund_unlinked")
        payees.apply(self.db, self.user.id, txn)  # the name the user gave this payee, if any
        auto_classify(self.db, self.user.id, txn, self.categorizer)
        # Overall confidence = weakest link of parsing and categorisation.
        txn.confidence = Decimal(str(round(min(float(txn.confidence), p.confidence), 3)))
        txn.verification_status = "needs_review" if float(txn.confidence) < REVIEW_THRESHOLD else "auto"
        return txn


# --------------------------------------------------------------- review queue
def confirm_review_event(db: Session, user: User, settings: UserSettings, event_id: uuid.UUID,
                         overrides: dict) -> NotificationEvent:
    """Turn a needs_review event into a transaction using user-supplied fields."""
    from app.schemas import TransactionIn
    from app.services.transactions import create_transaction

    ev = db.scalar(select(NotificationEvent).where(NotificationEvent.id == event_id,
                                                   NotificationEvent.user_id == user.id))
    if ev is None:
        raise NotFound("Review item not found")
    if ev.status != "needs_review":
        raise ValidationFailed("This item has already been resolved")
    parsed = ev.parsed or {}
    base = {
        "amount": parsed.get("amount"), "direction": parsed.get("direction") or "debit",
        "occurred_at": parsed.get("occurred_at") or ev.received_at.isoformat(),
        "counterparty": parsed.get("counterparty"), "upi_id": parsed.get("upi_id"),
        "reference_number": parsed.get("reference"), "payment_method": parsed.get("payment_method") or "other",
    }
    base.update({k: v for k, v in overrides.items() if v is not None})
    txn = create_transaction(db, user, TransactionIn(**base), source="sms" if ev.channel == "sms" else "notification")
    ev.status = "created"
    ev.transaction_id = txn.id
    ev.reason = "Confirmed by user"
    db.commit()
    return ev


def reject_review_event(db: Session, user: User, event_id: uuid.UUID) -> None:
    ev = db.scalar(select(NotificationEvent).where(NotificationEvent.id == event_id,
                                                   NotificationEvent.user_id == user.id))
    if ev is None:
        raise NotFound("Review item not found")
    ev.status = "rejected"
    ev.reason = "Rejected by user"
    db.commit()
