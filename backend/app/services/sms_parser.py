"""Deterministic bank SMS / payment-notification parser.

This module is *pure*: text in, ``ParsedMessage`` out. No database, no network,
no AI. That makes it trivially unit-testable and safe — money amounts are only
ever extracted by explicit regular expressions.

Pipeline inside ``parse_message``:
  1. classify   -> what kind of message is this (debit, credit, refund, OTP, promo...)
  2. detect bank -> which institution's format (by sender id / keywords)
  3. extract    -> bank-specific template first, generic regexes fill the gaps
  4. normalise  -> Decimal amount, timezone-aware datetime, cleaned names
  5. validate   -> sanity checks; produce a confidence score in [0, 1]
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

# ----------------------------------------------------------------- message types
DEBIT = "debit"
CREDIT = "credit"
REFUND = "refund"
REVERSAL = "reversal"
FAILED = "failed"
PENDING = "pending"
OTP = "otp"
PROMO = "promotional"
BALANCE = "balance"
UNKNOWN = "unknown"

TRANSACTIONAL = {DEBIT, CREDIT, REFUND, REVERSAL}


@dataclass
class ParsedMessage:
    message_type: str
    amount: Decimal | None = None
    direction: str | None = None  # debit | credit
    counterparty: str | None = None
    upi_id: str | None = None
    account_mask: str | None = None
    reference: str | None = None
    occurred_at: datetime | None = None
    date_was_parsed: bool = False
    available_balance: Decimal | None = None
    payment_method: str | None = None
    bank: str | None = None
    template: str | None = None
    confidence: float = 0.0
    warnings: list[str] = field(default_factory=list)

    @property
    def is_transaction(self) -> bool:
        return self.message_type in TRANSACTIONAL

    def to_public_dict(self) -> dict:
        d = asdict(self)
        d["amount"] = str(self.amount) if self.amount is not None else None
        d["available_balance"] = str(self.available_balance) if self.available_balance is not None else None
        d["occurred_at"] = self.occurred_at.isoformat() if self.occurred_at else None
        return d


# ------------------------------------------------------------------ regex library
AMOUNT = r"(?:rs\.?|inr|₹)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)"
RE_AMOUNT = re.compile(AMOUNT, re.I)
RE_AMOUNT_AFTER_VERB = re.compile(
    r"(?:debited|credited|sent|paid|received|spent|withdrawn|refunded|reversed|deposited)\s+(?:by|for|with|of)?\s*"
    + AMOUNT,
    re.I,
)
RE_UPI_ID = re.compile(r"\b([a-z0-9][a-z0-9.\-_]{1,63}@[a-z][a-z0-9]{1,30})\b", re.I)
RE_ACCOUNT = re.compile(
    r"(?:a/c|ac|acct|account|a/c\s*no\.?|card)\s*(?:no\.?|number)?\s*[:\-]?\s*(?:ending\s*(?:with)?\s*)?[x*#]+\s*([0-9]{3,6})",
    re.I,
)
RE_REF = re.compile(
    r"(?:upi\s*ref(?:\.|erence)?\s*(?:no\.?|number)?|ref(?:erence)?\s*(?:no\.?|number|id)?|refno|rrn|utr|txn\s*id|upi)"
    r"\s*[:.\-]?\s*([0-9]{9,18})",
    re.I,
)
RE_UPI_PATH_REF = re.compile(r"UPI/(?:P2[AM]/)?([0-9]{9,18})", re.I)
RE_BALANCE = re.compile(
    r"(?:avl\.?\s*bal(?:ance)?|available\s*bal(?:ance)?|a/c\s*bal(?:ance)?|bal)\s*(?:is|:)?\s*[:\-]?\s*"
    r"(?:rs\.?|inr|₹)?\s*(-?[0-9][0-9,]*(?:\.[0-9]{1,2})?)",
    re.I,
)
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
RE_DATE_DMY_MON = re.compile(r"\b(\d{1,2})[\-\s/]?([A-Za-z]{3})[A-Za-z]*[\-\s/,]?\s?(\d{2,4})\b")
RE_DATE_NUMERIC = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b")
RE_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
RE_TIME = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?\s*(am|pm)?\b", re.I)

RE_OTP = re.compile(r"\b(otp|one[\s-]?time\s*password|verification\s*code|do not share)\b", re.I)
RE_PROMO = re.compile(
    r"(pre-?approved|offer|cashback\s+up\s*to|win\s|congratulations|apply\s+now|limited\s+period|"
    r"click\s+(?:here|the\s+link)|exclusive|upgrade\s+now|loan\s+(?:of|up\s*to)|instant\s+loan|reward\s+points?\s+expir)",
    re.I,
)
RE_FAILED = re.compile(r"\b(failed|declined|unsuccessful|could not be processed|was not successful|rejected)\b", re.I)
RE_PENDING = re.compile(r"\b(pending|under process|is being processed|awaiting|will be credited|initiated)\b", re.I)
RE_REFUND = re.compile(r"\b(refund(?:ed)?|cashback credited)\b", re.I)
RE_REVERSAL = re.compile(r"\b(revers(?:ed|al)|credited back|has been reverted)\b", re.I)
RE_DEBIT = re.compile(
    r"\b(debited|debit(?:ed)?\s+(?:by|for|with)|sent|paid\s+(?:to|rs|inr|₹)|spent|withdrawn|purchase|you\s+paid|transferred\s+to|payment\s+(?:of|to))\b",
    re.I,
)
RE_CREDIT = re.compile(r"\b(credited|received|deposited|added to)\b", re.I)
RE_BALANCE_ONLY = re.compile(r"\b(available balance|avl\.? bal|balance (?:in|of) (?:your )?a/c|balance enquiry|mini statement)\b", re.I)

# Counterparty patterns, tried in order.
_END = r"(?=\s+(?:on|ref|refno|via|upi|thru|through|avl|has|is|was|for|using|dated)\b|\s*[.,(;]|\s*$)"
_NAME = r"([A-Za-z][A-Za-z0-9 .&'\-]{1,40}?)"
COUNTERPARTY_PATTERNS = [
    re.compile(r"\btrf\s+to\s+" + _NAME + _END, re.I),
    re.compile(r";\s*" + _NAME + r"\s+credited", re.I),
    re.compile(r"\bto\s+(?:vpa\s+)?" + _NAME + _END, re.I),
    re.compile(r"\bfrom\s+(?:vpa\s+)?" + _NAME + _END, re.I),
    re.compile(r"\bfor\s+your\s+" + _NAME + r"\s+(?:order|purchase|booking)", re.I),
    re.compile(r"\bat\s+" + _NAME + _END, re.I),
    re.compile(r"\bby\s+" + _NAME + _END, re.I),
    re.compile(r"\bUPI/P2[AM]/\d+/([A-Za-z][A-Za-z0-9 .&'\-]{1,40}?)(?=\s|/|$)", re.I),
]
COUNTERPARTY_STOPWORDS = {
    "your", "a/c", "ac", "account", "bank", "hdfc bank", "sbi", "icici bank", "axis bank", "kotak bank",
    "you", "the", "upi", "vpa", "self", "card", "rs", "inr", "your a/c", "a",
}

# Well-known UPI handles / words -> merchant display names.
KNOWN_MERCHANTS = {
    "swiggy": "Swiggy", "zomato": "Zomato", "uber": "Uber", "ola": "Ola", "rapido": "Rapido",
    "irctc": "IRCTC", "amazon": "Amazon", "flipkart": "Flipkart", "myntra": "Myntra", "netflix": "Netflix",
    "spotify": "Spotify", "hotstar": "Disney+ Hotstar", "bookmyshow": "BookMyShow", "blinkit": "Blinkit",
    "zepto": "Zepto", "bigbasket": "BigBasket", "dmart": "DMart", "jio": "Jio", "airtel": "Airtel",
    "dominos": "Domino's", "starbucks": "Starbucks", "mcdonalds": "McDonald's", "kfc": "KFC",
    "youtube": "YouTube", "google": "Google", "apple": "Apple", "paytm": "Paytm", "phonepe": "PhonePe",
    "redbus": "redBus", "makemytrip": "MakeMyTrip", "metro": "Metro", "canteen": "Canteen",
    "chaipoint": "Chai Point", "pvr": "PVR", "inox": "INOX", "nykaa": "Nykaa", "decathlon": "Decathlon",
}


@dataclass(frozen=True)
class BankProfile:
    name: str
    sender_ids: tuple[str, ...]
    keywords: tuple[str, ...]
    templates: tuple[tuple[str, re.Pattern], ...]


def _t(name: str, pattern: str) -> tuple[str, re.Pattern]:
    return name, re.compile(pattern, re.I | re.S)


# Bank-specific templates. Named groups: amount, account, party, upi, date, ref, bal.
BANKS: tuple[BankProfile, ...] = (
    BankProfile(
        "HDFC Bank",
        ("HDFCBK", "HDFCBN"),
        ("hdfc bank",),
        (
            _t("hdfc_upi_sent",
               r"Sent\s+Rs\.?\s*(?P<amount>[\d,]+(?:\.\d+)?)\s+From\s+HDFC\s+Bank\s+A/?C\s*[x*]*(?P<account>\d{3,6})\s+"
               r"To\s+(?P<party>.+?)\s+On\s+(?P<date>[\d/\-]+)\s+Ref\s+(?P<ref>\d{9,18})"),
            _t("hdfc_credit_alert",
               r"Rs\.?\s*(?P<amount>[\d,]+(?:\.\d+)?)\s+credited\s+to\s+HDFC\s+Bank\s+A/?c\s*[x*]*(?P<account>\d{3,6})\s+"
               r"on\s+(?P<date>[\d/\-]+)\s+from\s+VPA\s+(?P<upi>\S+?)\s+\(UPI\s+(?P<ref>\d{9,18})\)"),
        ),
    ),
    BankProfile(
        "State Bank of India",
        ("SBIUPI", "SBIINB", "SBIPSG", "ATMSBI", "CBSSBI"),
        ("-sbi", " sbi ", "state bank"),
        (
            _t("sbi_upi_debit",
               r"A/?C\s*[x*]*(?P<account>\d{3,6})\s+debited\s+by\s+(?P<amount>[\d,]+(?:\.\d+)?)\s+on\s+date\s+(?P<date>\S+)\s+"
               r"trf\s+to\s+(?P<party>.+?)\s+Refno\s+(?P<ref>\d{9,18})"),
            _t("sbi_upi_credit",
               r"A/?c\s*[x*]*(?P<account>\d{3,6})[- ]credited\s+by\s+Rs\.?\s*(?P<amount>[\d,]+(?:\.\d+)?)\s+on\s+(?P<date>\S+)\s+"
               r"transfer\s+from\s+(?P<party>.+?)\s+Ref\s+No\s+(?P<ref>\d{9,18})"),
        ),
    ),
    BankProfile(
        "ICICI Bank",
        ("ICICIB", "ICICIT"),
        ("icici bank",),
        (
            _t("icici_upi_debit",
               r"ICICI\s+Bank\s+Acc?t\s*[x*]*(?P<account>\d{3,6})\s+debited\s+for\s+Rs\.?\s*(?P<amount>[\d,]+(?:\.\d+)?)\s+"
               r"on\s+(?P<date>\S+?);\s*(?P<party>.+?)\s+credited\.\s*UPI:\s*(?P<ref>\d{9,18})"),
        ),
    ),
    BankProfile(
        "Axis Bank",
        ("AXISBK", "AXISBN"),
        ("axis bank",),
        (
            _t("axis_upi_debit",
               r"INR\s*(?P<amount>[\d,]+(?:\.\d+)?)\s+debited\s+A/?c\s*no\.?\s*[x*]*(?P<account>\d{3,6})\s+(?P<date>[\d\-/]+)\s+"
               r"[\d:]+\s+UPI/P2[AM]/(?P<ref>\d{9,18})/(?P<party>[^\s/]+)"),
        ),
    ),
    BankProfile(
        "Kotak Bank",
        ("KOTAKB", "KOTAK"),
        ("kotak bank",),
        (
            _t("kotak_upi_sent",
               r"Sent\s+Rs\.?\s*(?P<amount>[\d,]+(?:\.\d+)?)\s+from\s+Kotak\s+Bank\s+A/?C\s*[x*]*(?P<account>\d{3,6})\s+"
               r"to\s+(?P<party>\S+?)\s+on\s+(?P<date>[\d\-/]+)\.?\s*UPI\s+Ref\s+(?P<ref>\d{9,18})"),
        ),
    ),
    BankProfile(
        "Google Pay",
        (),
        ("google pay", "gpay"),
        (_t("gpay_paid", r"(?:You\s+)?paid\s+₹\s*(?P<amount>[\d,]+(?:\.\d+)?)\s+to\s+(?P<party>.+?)(?:\s*$|\.|\s+using)"),),
    ),
    BankProfile(
        "PhonePe",
        (),
        ("phonepe",),
        (
            _t("phonepe_paid", r"Paid\s+₹\s*(?P<amount>[\d,]+(?:\.\d+)?)\s+to\s+(?P<party>.+?)(?:\s*$|\.)"),
            _t("phonepe_received", r"Received\s+₹\s*(?P<amount>[\d,]+(?:\.\d+)?)\s+from\s+(?P<party>.+?)(?:\s*$|\.)"),
        ),
    ),
)


# ------------------------------------------------------------------- normalisers
def parse_amount(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    try:
        value = Decimal(raw.replace(",", "").strip())
    except InvalidOperation:
        return None
    return value.quantize(Decimal("0.01"))


def _year(y: str) -> int:
    n = int(y)
    return 2000 + n if n < 100 else n


def parse_date(text: str, tz: ZoneInfo, now: datetime) -> tuple[datetime | None, bool]:
    """Find a date (and optionally a time) in ``text``. Returns (datetime, parsed_flag).
    Numeric dates are interpreted as DD/MM/YY (Indian convention)."""
    d = None
    m = RE_DATE_ISO.search(text)
    if m:
        try:
            d = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            d = None
    if d is None:
        for m in RE_DATE_DMY_MON.finditer(text):
            mon = MONTHS.get(m.group(2).lower()[:3])
            if not mon:
                continue
            try:
                d = datetime(_year(m.group(3)), mon, int(m.group(1)))
                break
            except ValueError:
                continue
    if d is None:
        m = RE_DATE_NUMERIC.search(text)
        if m:
            try:
                d = datetime(_year(m.group(3)), int(m.group(2)), int(m.group(1)))
            except ValueError:
                d = None
    if d is None:
        return None, False
    t = RE_TIME.search(text)
    hh, mm, ss = 12, 0, 0
    if t:
        hh, mm, ss = int(t.group(1)), int(t.group(2)), int(t.group(3) or 0)
        ampm = (t.group(4) or "").lower()
        if ampm == "pm" and hh < 12:
            hh += 12
        if ampm == "am" and hh == 12:
            hh = 0
    elif d.date() == now.astimezone(tz).date():
        # Same-day message without a time: use the receive time.
        local_now = now.astimezone(tz)
        hh, mm, ss = local_now.hour, local_now.minute, local_now.second
    return datetime.combine(d.date(), time(hh, mm, ss), tzinfo=tz), True


def name_from_upi(upi: str) -> str:
    handle = upi.split("@", 1)[0].lower()
    for key, display in KNOWN_MERCHANTS.items():
        if key in handle:
            return display
    handle = re.sub(r"[\d_]+", " ", handle)
    handle = re.sub(r"[.\-]+", " ", handle).strip()
    return handle.title() if handle else upi


def clean_party(raw: str | None) -> str | None:
    if not raw:
        return None
    s = re.sub(r"\s+", " ", raw).strip(" .,:;-")
    if not s or s.lower() in COUNTERPARTY_STOPWORDS or len(s) < 2:
        return None
    if RE_UPI_ID.fullmatch(s):
        return name_from_upi(s)
    lower = s.lower()
    for key, display in KNOWN_MERCHANTS.items():
        if lower == key or lower.startswith(key + " "):
            return display
    # Title-case SHOUTED names ("RAHUL KUMAR" -> "Rahul Kumar") but keep mixed case.
    return s.title() if s.isupper() or s.islower() else s


# --------------------------------------------------------------------- classify
def classify(text: str) -> str:
    """Decide what kind of message this is. Order matters: an OTP message that
    mentions an amount is still an OTP, a failed debit is not a debit."""
    has_amount = bool(RE_AMOUNT.search(text))
    if RE_OTP.search(text) and not re.search(r"\b(debited|credited)\b", text, re.I):
        return OTP
    if RE_FAILED.search(text):
        return FAILED
    if RE_REVERSAL.search(text):
        return REVERSAL
    if RE_REFUND.search(text) and re.search(r"credit|refund(ed)?\s+(of|rs|inr|₹)|has been refunded|processed", text, re.I):
        return REFUND
    is_debit = bool(RE_DEBIT.search(text))
    is_credit = bool(RE_CREDIT.search(text))
    if (is_debit or is_credit) and RE_PENDING.search(text):
        return PENDING
    if RE_PROMO.search(text) and not re.search(r"\b(debited|credited)\b.*\b(a/c|acct|account)\b", text, re.I):
        return PROMO
    if is_debit and is_credit:
        # e.g. ICICI "Acct XX1 debited ...; SWIGGY credited" -> debit from the user's view.
        first_debit = RE_DEBIT.search(text).start()
        first_credit = RE_CREDIT.search(text).start()
        return DEBIT if first_debit < first_credit else CREDIT
    if is_debit and has_amount:
        return DEBIT
    if is_credit and has_amount:
        return CREDIT
    if RE_BALANCE_ONLY.search(text):
        return BALANCE
    if is_debit or is_credit:
        return DEBIT if is_debit else CREDIT
    return UNKNOWN


def detect_bank(text: str, sender: str | None) -> BankProfile | None:
    s = (sender or "").upper()
    for bank in BANKS:
        if any(sid in s for sid in bank.sender_ids):
            return bank
    lower = f" {text.lower()} "
    for bank in BANKS:
        if any(k in lower for k in bank.keywords):
            return bank
    return None


# ------------------------------------------------------------------------ parse
def parse_message(
    text: str,
    sender: str | None = None,
    received_at: datetime | None = None,
    tz_name: str = "Asia/Kolkata",
) -> ParsedMessage:
    tz = ZoneInfo(tz_name)
    now = received_at or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    text = re.sub(r"\s+", " ", (text or "")).strip()
    mtype = classify(text)
    result = ParsedMessage(message_type=mtype)
    if mtype in (OTP, PROMO, UNKNOWN):
        result.confidence = 0.0 if mtype == UNKNOWN else 0.95  # confident it is NOT a transaction
        return result
    if mtype == BALANCE:
        # Balance enquiry: remember the balance + account, but it is not a transaction.
        m = RE_BALANCE.search(text) or RE_AMOUNT.search(text)
        result.available_balance = parse_amount(m.group(1)) if m else None
        m = RE_ACCOUNT.search(text)
        result.account_mask = m.group(1)[-4:] if m else None
        result.confidence = 0.9
        return result

    bank = detect_bank(text, sender)
    result.bank = bank.name if bank else None
    groups: dict[str, str] = {}
    if bank:
        for name, pattern in bank.templates:
            m = pattern.search(text)
            if m:
                groups = {k: v for k, v in m.groupdict().items() if v}
                result.template = name
                break

    # Amount: template > "verb + amount" > first currency amount that is not the balance.
    amount = parse_amount(groups.get("amount"))
    if amount is None:
        m = RE_AMOUNT_AFTER_VERB.search(text)
        amount = parse_amount(m.group(1)) if m else None
    if amount is None:
        bal_span = RE_BALANCE.search(text)
        for m in RE_AMOUNT.finditer(text):
            if bal_span and bal_span.start() <= m.start() <= bal_span.end():
                continue
            amount = parse_amount(m.group(1))
            break
    result.amount = amount

    if mtype in (DEBIT,):
        result.direction = "debit"
    elif mtype in (CREDIT, REFUND, REVERSAL):
        result.direction = "credit"
    elif mtype in (FAILED, PENDING):
        result.direction = "credit" if (RE_CREDIT.search(text) and not RE_DEBIT.search(text)) else "debit"

    # Account mask
    acct = groups.get("account")
    if not acct:
        m = RE_ACCOUNT.search(text)
        acct = m.group(1) if m else None
    result.account_mask = acct[-4:] if acct else None

    # UPI id (ignore anything that is part of an e-mail-ish URL)
    upi = groups.get("upi")
    if not upi:
        m = RE_UPI_ID.search(text)
        upi = m.group(1) if m else None
    if upi and "@" in (groups.get("party") or "") and not groups.get("upi"):
        upi = groups["party"]
    result.upi_id = upi.lower() if upi else None

    # Reference number
    ref = groups.get("ref")
    if not ref:
        m = RE_UPI_PATH_REF.search(text) or RE_REF.search(text)
        ref = m.group(1) if m else None
    result.reference = ref

    # Counterparty
    party = clean_party(groups.get("party"))
    if not party:
        for pat in COUNTERPARTY_PATTERNS:
            for m in pat.finditer(text):
                candidate = clean_party(m.group(1))
                if candidate and not re.fullmatch(r"(?i)(a/?c|acct|account).*", candidate):
                    party = candidate
                    break
            if party:
                break
    if not party and result.upi_id:
        party = name_from_upi(result.upi_id)
    result.counterparty = party

    # Balance
    m = RE_BALANCE.search(text)
    result.available_balance = parse_amount(m.group(1)) if m else None

    # Date
    occurred, parsed = parse_date(groups.get("date", "") + " " + text if groups.get("date") else text, tz, now)
    if occurred is None:
        occurred = now.astimezone(tz)
        result.warnings.append("date_not_found_used_receive_time")
    result.occurred_at = occurred
    result.date_was_parsed = parsed

    # Payment method
    lower = text.lower()
    if "upi" in lower or result.upi_id:
        result.payment_method = "upi"
    elif re.search(r"\b(card|pos)\b", lower):
        result.payment_method = "card"
    elif re.search(r"\b(neft|imps|rtgs)\b", lower):
        result.payment_method = "bank_transfer"
    elif "atm" in lower or "withdrawn" in lower:
        result.payment_method = "cash"
    else:
        result.payment_method = "other"

    _validate_and_score(result, now)
    return result


def _validate_and_score(r: ParsedMessage, now: datetime) -> None:
    if r.amount is None:
        r.warnings.append("amount_not_found")
    elif r.amount <= 0 or r.amount > Decimal("10000000"):
        r.warnings.append("amount_out_of_range")
        r.amount = None
    if r.occurred_at and r.occurred_at > now + timedelta(days=1):
        r.warnings.append("date_in_future")
    if r.occurred_at and r.occurred_at < now - timedelta(days=400):
        r.warnings.append("date_very_old")

    if r.amount is None:
        r.confidence = 0.0
        return
    score = 0.45  # amount + clear direction keyword
    score += 0.15 if r.template else 0.0
    score += 0.1 if r.reference else 0.0
    score += 0.1 if r.account_mask else 0.0
    score += 0.1 if r.counterparty else 0.0
    score += 0.05 if r.date_was_parsed else 0.0
    score += 0.05 if r.bank else 0.0
    score -= 0.15 * len([w for w in r.warnings if w in ("date_in_future", "date_very_old")])
    r.confidence = round(max(0.0, min(1.0, score)), 3)
