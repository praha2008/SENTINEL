"""Unit tests for the deterministic SMS/notification parser (no DB)."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.services.sms_parser import classify, name_from_upi, parse_message

NOW = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)


def test_spec_example_message():
    p = parse_message("Your A/c XX1234 is debited by Rs.180.00 on 30-Nov-26 through UPI to RAHUL@OKAXIS. "
                      "Avl Bal: Rs.2820.", received_at=NOW)
    assert p.message_type == "debit"
    assert p.amount == Decimal("180.00")
    assert p.direction == "debit"
    assert p.counterparty == "Rahul"
    assert p.upi_id == "rahul@okaxis"
    assert p.account_mask == "1234"
    assert p.occurred_at.date().isoformat() == "2026-11-30"
    assert p.available_balance == Decimal("2820")
    assert p.payment_method == "upi"
    assert p.confidence >= 0.6


@pytest.mark.parametrize("text,sender,amount,direction,party,ref,bank", [
    ("Sent Rs.180.00 From HDFC Bank A/C *1234 To RAHUL KUMAR On 30/11/26 Ref 433512345678 Not You? "
     "Call 18002586161", "VM-HDFCBK", "180.00", "debit", "Rahul Kumar", "433512345678", "HDFC Bank"),
    ("Credit Alert! Rs.3000.00 credited to HDFC Bank A/c XX1234 on 01-11-26 from VPA dad@oksbi (UPI 433512345670)",
     "HDFCBK", "3000.00", "credit", "Dad", "433512345670", "HDFC Bank"),
    ("Dear UPI user A/C X1234 debited by 180.0 on date 30Nov26 trf to RAHUL KUMAR Refno 433512345678. "
     "If not u? call 1800111109. -SBI", "SBIUPI", "180.00", "debit", "Rahul Kumar", "433512345678",
     "State Bank of India"),
    ("ICICI Bank Acct XX234 debited for Rs 250.00 on 29-Nov-26; SWIGGY credited. UPI:433512345679. Call 18002662",
     "ICICIB", "250.00", "debit", "Swiggy", "433512345679", "ICICI Bank"),
    ("INR 499.00 debited A/c no. XX1234 30-11-26 10:15:20 UPI/P2M/433512345680/NETFLIX Not you? Axis Bank",
     "AXISBK", "499.00", "debit", "Netflix", "433512345680", "Axis Bank"),
    ("Sent Rs.120.00 from Kotak Bank AC X1234 to rapido@ybl on 30-11-26.UPI Ref 433512345681.", "KOTAKB",
     "120.00", "debit", "Rapido", "433512345681", "Kotak Bank"),
])
def test_bank_templates(text, sender, amount, direction, party, ref, bank):
    p = parse_message(text, sender=sender, received_at=NOW)
    assert p.amount == Decimal(amount)
    assert p.direction == direction
    assert p.counterparty == party
    assert p.reference == ref
    assert p.bank == bank
    assert p.template is not None
    assert p.confidence >= 0.9


@pytest.mark.parametrize("text,expected", [
    ("123456 is your OTP for transaction of Rs.500 at Amazon. Do not share it with anyone.", "otp"),
    ("Congratulations! You are pre-approved for an instant loan of Rs.50,000. Apply now!", "promotional"),
    ("Your transaction of Rs.250.00 to SWIGGY has failed. Amount if debited will be refunded.", "failed"),
    ("Refund of Rs.799.00 for your Amazon order has been credited to your A/c XX1234 on 28-11-26.", "refund"),
    ("Rs.180.00 debited on 25-11-26 has been reversed and credited back to your A/c XX1234.", "reversal"),
    ("The available balance in your A/c XX1234 is Rs.2,820.00 as on 30-11-26.", "balance"),
    ("Your payment of Rs.300 to priya@okicici is pending. It will be credited within 24 hrs.", "pending"),
    ("Hi! Your college fest starts tomorrow, see you there.", "unknown"),
])
def test_message_classification(text, expected):
    assert classify(text) == expected


def test_otp_and_promo_never_yield_amounts():
    for text in ["482913 is your OTP for Rs.95.00. Do not share. -SBI",
                 "Get cashback up to Rs.500 on your next recharge! Click here"]:
        p = parse_message(text, received_at=NOW)
        assert not p.is_transaction
        assert p.amount is None


def test_refund_and_failed_details():
    p = parse_message("Refund of Rs.799.00 for your Amazon order has been credited to your A/c XX1234 on 28-11-26. "
                      "Ref 433512345690", received_at=NOW)
    assert (p.message_type, p.direction, p.amount, p.counterparty) == ("refund", "credit", Decimal("799.00"), "Amazon")
    f = parse_message("Your transaction of Rs.250.00 to SWIGGY has failed.", received_at=NOW)
    assert f.message_type == "failed" and f.amount == Decimal("250.00")


def test_balance_amount_is_not_mistaken_for_transaction_amount():
    p = parse_message("A/c XX1234 debited Rs.50.00 on 29-11-26 to canteen@ybl. Avl Bal Rs.12,345.67", received_at=NOW)
    assert p.amount == Decimal("50.00")
    assert p.available_balance == Decimal("12345.67")


def test_indian_amount_formatting():
    p = parse_message("Rs.1,25,000.00 credited to your A/c XX4321 on 01-11-26 from ACME TECHNOLOGIES PVT LTD "
                      "(salary). Ref 123456789012", received_at=NOW)
    assert p.amount == Decimal("125000.00")
    assert p.direction == "credit"


def test_missing_date_uses_receive_time_with_warning():
    p = parse_message("Paid ₹60 to Campus Canteen", received_at=NOW)
    assert p.amount == Decimal("60.00")
    assert p.counterparty == "Campus Canteen"
    assert "date_not_found_used_receive_time" in p.warnings
    assert p.occurred_at.date() == NOW.date()


def test_absurd_amount_rejected():
    p = parse_message("A/c XX1234 debited by Rs.999999999.00 on 30-11-26 to someone@ybl", received_at=NOW)
    assert p.amount is None and p.confidence == 0


def test_name_from_upi():
    assert name_from_upi("rahul.kumar99@okaxis") == "Rahul Kumar"
    assert name_from_upi("swiggy.stores@icici") == "Swiggy"
