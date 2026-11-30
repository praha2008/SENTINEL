from datetime import datetime, timedelta, timezone
from decimal import Decimal

from tests.conftest import add_person, set_balance

SPEC_SMS = ("Your A/c XX1234 is debited by Rs.180.00 on {d} through UPI to RAHUL@OKAXIS. Avl Bal: Rs.2820.")


def today_str(fmt="%d-%b-%y", days_ago=0):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime(fmt)


def ingest(client, h, text, channel="paste", **kw):
    r = client.post("/api/ingest/message", json={"text": text, "channel": channel, **kw}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_spec_sms_end_to_end(client, auth):
    r = ingest(client, auth, SPEC_SMS.format(d=today_str()))
    assert r["status"] == "created"
    t = r["transaction"]
    assert t["amount"] == "180.00" and t["direction"] == "debit"
    assert t["counterparty"] == "Rahul" and t["upi_id"] == "rahul@okaxis"
    assert t["source"] == "sms"
    accounts = client.get("/api/accounts", headers=auth).json()
    acct = next(a for a in accounts if a["account_mask"] == "1234")
    # New account discovered from SMS: opening balance back-solved from "Avl Bal".
    assert Decimal(acct["balance"]) == Decimal("2820")
    dash = client.get("/api/dashboard", headers=auth).json()
    assert Decimal(dash["period"]["net_spending"]) == Decimal("180")


def test_same_message_twice_is_idempotent(client, auth):
    text = SPEC_SMS.format(d=today_str())
    assert ingest(client, auth, text)["status"] == "created"
    again = ingest(client, auth, text)
    assert again["status"] == "duplicate"
    assert client.get("/api/transactions", headers=auth).json()["total"] == 1


def test_sms_and_notification_for_same_payment_dedupe(client, auth):
    sms = f"Sent Rs.250.00 From HDFC Bank A/C *1234 To SWIGGY On {today_str('%d/%m/%y')} Ref 433599990001"
    gpay = "Paid ₹250.00 to Swiggy"
    assert ingest(client, auth, sms, sender="HDFCBK")["status"] == "created"
    r = ingest(client, auth, gpay)
    assert r["status"] == "duplicate"
    assert client.get("/api/transactions", headers=auth).json()["total"] == 1


def test_same_reference_different_text_is_duplicate(client, auth):
    a = f"Sent Rs.99.00 From HDFC Bank A/C *1234 To RAHUL On {today_str('%d/%m/%y')} Ref 433500000077"
    b = f"Dear UPI user A/C X1234 debited by 99.0 on date {today_str('%d%b%y')} trf to RAHUL Refno 433500000077 -SBI"
    assert ingest(client, auth, a)["status"] == "created"
    assert ingest(client, auth, b)["status"] == "duplicate"


def test_two_genuine_payments_same_amount_are_kept(client, auth):
    a = f"Sent Rs.40.00 From HDFC Bank A/C *1234 To CANTEEN On {today_str('%d/%m/%y')} Ref 433500000101"
    b = f"Sent Rs.40.00 From HDFC Bank A/C *1234 To CANTEEN On {today_str('%d/%m/%y')} Ref 433500000102"
    assert ingest(client, auth, a)["status"] == "created"
    assert ingest(client, auth, b)["status"] == "created"


def test_non_transactions_ignored(client, auth):
    for text in ["482913 is your OTP for Rs.95.00 at Amazon. Do not share it with anyone.",
                 "Congratulations! You are pre-approved for an instant loan of Rs.50,000. Apply now!",
                 f"The available balance in your A/c XX1234 is Rs.2,820.00 as on {today_str()}.",
                 "Your transaction of Rs.250.00 to SWIGGY has failed."]:
        assert ingest(client, auth, text)["status"] == "ignored", text
    assert client.get("/api/transactions", headers=auth).json()["total"] == 0


def test_refund_is_linked_and_reduces_spending_not_income(client, auth):
    d = today_str("%d-%m-%y")
    ingest(client, auth, f"Rs.799.00 debited from A/c XX1234 on {d} to AMAZON Ref 433500000201")
    r = ingest(client, auth, f"Refund of Rs.799.00 for your Amazon order has been credited to your A/c XX1234 on {d}.")
    assert r["status"] == "created"
    refund = r["transaction"]
    assert refund["nature"] == "refund" and refund["related_transaction_id"] is not None
    dash = client.get("/api/dashboard", headers=auth).json()
    assert Decimal(dash["period"]["net_spending"]) == 0
    assert Decimal(dash["period"]["income"]) == 0


def test_reversal_restores_balance(client, auth):
    set_balance(client, auth, "500")
    d = today_str("%d-%m-%y")
    ingest(client, auth, f"Rs.180.00 debited from your A/c on {d} to rahul@okaxis Ref 433500000301")
    r = ingest(client, auth, f"Rs.180.00 debited on {d} has been reversed and credited back to your A/c. "
                             "Ref 433500000301")
    assert r["transaction"]["nature"] == "reversal"
    total = sum(Decimal(a["balance"]) for a in client.get("/api/accounts", headers=auth).json())
    assert total == Decimal("500")
    dash = client.get("/api/dashboard", headers=auth).json()
    assert Decimal(dash["period"]["net_spending"]) == 0


def test_pending_then_success_then_failed(client, auth):
    r = ingest(client, auth, "Your payment of Rs.300 to priya@okicici is pending.")
    assert r["transaction"]["status"] == "pending"
    r2 = ingest(client, auth, "Rs.300.00 debited from your A/c to priya@okicici. UPI Ref 433500000401")
    assert r2["status"] == "updated" and r2["transaction"]["status"] == "success"
    ingest(client, auth, "Your payment of Rs.75 to chai@ybl is pending.")
    r3 = ingest(client, auth, "Your payment of Rs.75 to chai@ybl has failed.")
    assert r3["status"] == "updated" and r3["transaction"]["status"] == "failed"


def test_known_person_classified_as_social(client, auth):
    add_person(client, auth, "Rahul", upi_id="rahul@okaxis")
    r = ingest(client, auth, SPEC_SMS.format(d=today_str()))
    t = r["transaction"]
    assert t["purpose"] == "friends" and t["person"]["name"] == "Rahul"
    assert t["category"]["slug"] == "social"


def test_automatic_channels_require_consent(client, auth):
    text = SPEC_SMS.format(d=today_str())
    r = client.post("/api/ingest/message", json={"text": text, "channel": "notification"}, headers=auth)
    assert r.status_code == 403
    client.patch("/api/settings", json={"ingestion_consent": True}, headers=auth)
    assert ingest(client, auth, text, channel="notification")["status"] == "created"


def test_raw_message_is_not_stored(client, auth, db):
    from app.models import IngestionLog, NotificationEvent

    text = SPEC_SMS.format(d=today_str())
    ingest(client, auth, text)
    ev = db.query(NotificationEvent).one()
    assert "debited by" not in str(ev.parsed) and len(ev.content_hash) == 64
    assert all("debited" not in (log.detail or "") for log in db.query(IngestionLog).all())


def test_low_confidence_goes_to_review_queue(client, auth):
    assert ingest(client, auth, "debited 45 for stuff")["status"] == "needs_review"  # no amount at all
    r = ingest(client, auth, "Amount debited Rs 45")  # amount, but no account/party/date/ref
    assert r["status"] == "needs_review" and r["transaction"] is None
    evs = client.get("/api/ingest/events?status=needs_review", headers=auth).json()
    assert len(evs) == 2
    target = next(e for e in evs if e["parsed"]["amount"] == "45.00")
    c = client.post(f"/api/ingest/events/{target['id']}/confirm",
                    json={"counterparty": "Stall 7", "direction": "debit"}, headers=auth)
    assert c.status_code == 200 and c.json()["status"] == "created"
    other = next(e for e in evs if e["id"] != target["id"])
    assert client.post(f"/api/ingest/events/{other['id']}/reject", headers=auth).status_code == 204
    assert client.get("/api/transactions", headers=auth).json()["total"] == 1


def test_batch_endpoint_is_idempotent(client, auth):
    client.patch("/api/settings", json={"ingestion_consent": True}, headers=auth)
    ev = {"text": SPEC_SMS.format(d=today_str()), "channel": "sms", "sender": "SBIUPI"}
    r = client.post("/api/ingest/batch", json={"events": [ev, ev]}, headers=auth)
    assert [x["status"] for x in r.json()] == ["created", "duplicate"]


def test_parse_preview_does_not_save(client, auth):
    r = client.post("/api/ingest/parse", json={"text": SPEC_SMS.format(d=today_str())}, headers=auth)
    assert r.json()["parsed"]["amount"] == "180.00"
    assert client.get("/api/transactions", headers=auth).json()["total"] == 0
