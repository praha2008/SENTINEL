"""CSV statement import: column auto-mapping, preview (dry run), validation,
duplicate detection, categorisation, commit and a per-row report."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import uuid
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.cache import bump_user_version
from app.core.errors import ValidationFailed
from app.models import Account, Category, Transaction, User, UserSettings
from app.services.categorizer import REVIEW_THRESHOLD, Categorizer, normalise
from app.services.sms_parser import RE_UPI_ID, clean_party
from app.services.transactions import auto_classify, default_account

MAX_ROWS = 5000
MAX_BYTES = 2 * 1024 * 1024
FIELDS = ("date", "time", "amount", "debit", "credit", "type", "description", "counterparty", "reference",
          "category", "payment_method", "notes")
SYNONYMS = {
    "date": ["date", "txn date", "transaction date", "value date", "posting date", "tran date"],
    "time": ["time", "txn time"],
    "amount": ["amount", "amt", "transaction amount", "value"],
    "debit": ["debit", "withdrawal", "withdrawal amt", "withdrawal amount", "dr", "debit amount", "paid out"],
    "credit": ["credit", "deposit", "deposit amt", "deposit amount", "cr", "credit amount", "paid in"],
    "type": ["type", "dr/cr", "cr/dr", "direction", "transaction type"],
    "description": ["description", "narration", "particulars", "remarks", "details", "transaction details"],
    "counterparty": ["counterparty", "merchant", "payee", "recipient", "name", "to/from"],
    "reference": ["reference", "ref", "ref no", "reference number", "chq/ref no", "utr", "transaction id", "ref no./cheque no."],
    "category": ["category"],
    "payment_method": ["payment method", "mode", "method"],
    "notes": ["notes", "note", "memo"],
}
DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%d-%b-%Y", "%d %b %Y", "%d-%b-%y",
                "%d %b %y", "%d.%m.%Y", "%Y/%m/%d", "%d %B %Y"]


def decode(raw: bytes) -> str:
    if len(raw) > MAX_BYTES:
        raise ValidationFailed("CSV file is too large (max 2 MB)")
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValidationFailed("Could not decode CSV file")


def read_rows(text: str) -> tuple[list[str], list[list[str]]]:
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows = [r for r in reader if any(c.strip() for c in r)]
    if not rows:
        raise ValidationFailed("CSV file is empty")
    headers = [h.strip() for h in rows[0]]
    body = rows[1:]
    if len(body) > MAX_ROWS:
        raise ValidationFailed(f"Too many rows (max {MAX_ROWS})")
    return headers, body


def suggest_mapping(headers: list[str]) -> dict[str, str | None]:
    lower = {h.lower().strip(): h for h in headers}
    mapping: dict[str, str | None] = {}
    for field in FIELDS:
        mapping[field] = None
        for syn in SYNONYMS[field]:
            if syn in lower:
                mapping[field] = lower[syn]
                break
    return mapping


def parse_money(v: str | None) -> Decimal | None:
    if v is None:
        return None
    s = v.strip().replace(",", "").replace("₹", "").replace("INR", "").replace("Rs.", "").replace("Rs", "").strip()
    if not s or s in ("-", "--"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"invalid amount '{v}'")
    return -d if neg else d


def parse_date_value(v: str, fmt: str | None) -> date:
    v = v.strip()
    formats = [fmt] if fmt else DATE_FORMATS
    candidates = [v]
    if " " in v and ":" in v:  # "2026-11-30 10:15:00" -> try the date part alone too
        candidates.append(v.rsplit(" ", 1)[0])
        candidates.append(v.split(" ", 1)[0])
    for f in formats:
        for c in candidates:
            try:
                return datetime.strptime(c, f).date()
            except ValueError:
                continue
    raise ValueError(f"unrecognised date '{v}'")


def _dedupe_key(user_id, d: date, amount: Decimal, direction: str, desc: str) -> str:
    return hashlib.sha256(f"{user_id}|{d}|{amount}|{direction}|{normalise(desc)}".encode()).hexdigest()


def process(db: Session, user: User, settings: UserSettings, raw: bytes, mapping: dict | None,
            account_id: uuid.UUID | None, date_format: str | None, dry_run: bool) -> dict:
    text = decode(raw)
    headers, body = read_rows(text)
    mapping = {**suggest_mapping(headers), **{k: v for k, v in (mapping or {}).items() if k in FIELDS}}
    idx = {f: headers.index(c) for f, c in mapping.items() if c and c in headers}
    if "date" not in idx:
        raise ValidationFailed("Map a date column", {"headers": headers, "mapping": mapping})
    if "amount" not in idx and not ("debit" in idx or "credit" in idx):
        raise ValidationFailed("Map an amount column, or debit/credit columns", {"headers": headers, "mapping": mapping})

    if account_id:
        acc = db.scalar(select(Account).where(Account.id == account_id, Account.user_id == user.id))
        if acc is None:
            raise ValidationFailed("Account not found")
    else:
        acc = default_account(db, user.id)
    tz = ZoneInfo(settings.timezone)
    categorizer = Categorizer(db, user.id)
    cats_by_name = {normalise(c.name): c for c in db.scalars(select(Category).where(Category.user_id == user.id))}

    seen_keys: set[str] = set()
    seen_refs: set[str] = set()
    report = {"total_rows": len(body), "valid": 0, "imported": 0, "duplicates": 0, "failed": 0,
              "rows": [], "headers": headers, "mapping": mapping}

    def cell(row, field):
        i = idx.get(field)
        return row[i].strip() if i is not None and i < len(row) else ""

    for n, row in enumerate(body, start=2):  # row 1 is the header
        try:
            d = parse_date_value(cell(row, "date"), date_format)
            t = time(12, 0)
            if cell(row, "time"):
                try:
                    t = datetime.strptime(cell(row, "time")[:5], "%H:%M").time()
                except ValueError:
                    pass
            occurred = datetime.combine(d, t, tz)
            direction = None
            if "amount" in idx:
                amt = parse_money(cell(row, "amount"))
                if amt is None:
                    raise ValueError("missing amount")
                typ = cell(row, "type").lower()
                if typ:
                    direction = "credit" if typ.startswith(("cr", "credit", "in", "dep")) else "debit"
                else:
                    direction = "credit" if amt > 0 else "debit"
                amount = abs(amt)
            else:
                dr, cr = parse_money(cell(row, "debit")), parse_money(cell(row, "credit"))
                if dr and dr != 0:
                    amount, direction = abs(dr), "debit"
                elif cr and cr != 0:
                    amount, direction = abs(cr), "credit"
                else:
                    raise ValueError("neither debit nor credit has a value")
            if amount <= 0:
                raise ValueError("amount must be greater than zero")
            if amount >= Decimal("1e12"):
                raise ValueError("amount too large")
            amount = amount.quantize(Decimal("0.01"))
            desc = cell(row, "description")[:500]
            ref = cell(row, "reference")[:64] or None
            upi_m = RE_UPI_ID.search(desc)
            upi = upi_m.group(1).lower() if upi_m else None
            cp = clean_party(cell(row, "counterparty")) if cell(row, "counterparty") else None
            if not cp and desc:
                parts = [p for p in re.split(r"[/|]", desc) if p.strip() and not re.fullmatch(r"\s*\d+\s*|\s*(UPI|IMPS|NEFT|P2[AM]|DR|CR)\s*", p, re.I)]
                cp = clean_party(parts[0]) if parts else None
            key = _dedupe_key(user.id, d, amount, direction, desc or cp or "")
            status, reason = "ok", None
            if ref and (ref in seen_refs or db.scalar(select(Transaction.id).where(
                    Transaction.user_id == user.id, Transaction.reference_number == ref,
                    Transaction.direction == direction))):
                status, reason = "duplicate", "reference number already imported"
            elif key in seen_keys or db.scalar(select(Transaction.id).where(
                    Transaction.user_id == user.id, Transaction.dedupe_key == key)):
                status, reason = "duplicate", "same date, amount and description already exists"
            seen_keys.add(key)
            if ref:
                seen_refs.add(ref)

            entry = {"row": n, "status": status, "reason": reason, "date": d.isoformat(), "amount": str(amount),
                     "direction": direction, "description": desc, "counterparty": cp, "reference": ref}
            if status == "duplicate":
                report["duplicates"] += 1
            else:
                report["valid"] += 1
                if not dry_run:
                    txn = Transaction(
                        user_id=user.id, account_id=acc.id, amount=amount, direction=direction,
                        nature="expense" if direction == "debit" else "income", status="success",
                        occurred_at=occurred, counterparty=cp, upi_id=upi, description=desc or None,
                        reference_number=ref, source="csv_import", dedupe_key=key, tags=["imported"],
                        payment_method=(cell(row, "payment_method").lower() or ("upi" if upi or "upi" in desc.lower() else "other")),
                        notes=cell(row, "notes") or None, is_demo=user.is_demo,
                    )
                    if txn.payment_method not in ("upi", "card", "cash", "netbanking", "wallet", "bank_transfer", "other"):
                        txn.payment_method = "other"
                    cat = cats_by_name.get(normalise(cell(row, "category"))) if cell(row, "category") else None
                    if cat:
                        txn.category_id, txn.confidence, txn.verification_status = cat.id, Decimal("1"), "verified"
                    else:
                        auto_classify(db, user.id, txn, categorizer)
                        txn.verification_status = "needs_review" if float(txn.confidence) < REVIEW_THRESHOLD else "auto"
                    db.add(txn)
                    report["imported"] += 1
                    entry["category"] = (cat.name if cat else categorizer.categories_by_id.get(txn.category_id).name
                                         if txn.category_id in categorizer.categories_by_id else None)
            report["rows"].append(entry)
        except ValueError as e:
            report["failed"] += 1
            report["rows"].append({"row": n, "status": "error", "reason": str(e)})

    if not dry_run:
        db.commit()
        bump_user_version(user.id)
    if dry_run:
        report["rows"] = report["rows"][:200]
    return report
