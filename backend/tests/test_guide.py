"""Money guide: spend check before paying, nudges, debt reminders, Yes/No on captured payments."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import update

from app.models import Person
from app.services.guide import money
from tests.conftest import add_person, add_txn, set_balance
from tests.test_ingestion import ingest, today_str


def D(x) -> Decimal:
    return Decimal(str(x))


def test_money_formatting():
    assert money(D("20")) == "₹20"
    assert money(D("12.5")) == "₹12.50"
    assert money(D("123456")) == "₹1,23,456"
    assert money(D("-2600")) == "-₹2,600"
    assert money(D("1234567.8"), "USD") == "$1,234,567.80"


def test_spend_check_matches_the_3000_limit_example(client, auth):
    """₹3,000 limit, a friend paid ₹200 for me (so I owe ₹200), now paying ₹200 -> ₹2,600 left."""
    set_balance(client, auth, "3000", budget="3000")
    client.patch("/api/settings", json={"emergency_reserve": "0"}, headers=auth)
    rahul = add_person(client, auth, "Rahul", upi_id="rahul@okaxis")
    add_txn(client, auth, amount="200", counterparty="Dominos", paid_by_person_id=rahul["id"], payment_method="other")

    r = client.post("/api/guide/spend-check", json={"amount": "200"}, headers=auth).json()
    assert D(r["limit"]) == D("3000")
    assert D(r["you_owe"]) == D("200")
    assert r["owe_to"][0]["name"] == "Rahul"
    assert D(r["left_now"]) == D("2800")
    assert D(r["left_after"]) == D("2600")
    assert any("you still owe Rahul ₹200" in m["text"] for m in r["messages"])


def test_spend_check_never_optimistic_owed_cash_is_set_aside(client, auth):
    """Borrowed cash sits in my account but is not mine: the cash view must exclude it."""
    set_balance(client, auth, "1000", budget="3000")
    client.patch("/api/settings", json={"emergency_reserve": "0"}, headers=auth)
    asha = add_person(client, auth, "Asha")
    add_txn(client, auth, amount="500", direction="credit", nature="borrowed", person_id=asha["id"], counterparty="Asha")
    r = client.post("/api/guide/spend-check", json={"amount": "900"}, headers=auth).json()
    # Cash 1500 minus the 500 I owe = 1000 free; budget left is 3000. The smaller one wins.
    assert D(r["cash_free"]) == D("1000")
    assert D(r["left_after"]) == D("100")
    over = client.post("/api/guide/spend-check", json={"amount": "1200"}, headers=auth).json()
    assert over["verdict"] == "over" and D(over["left_after"]) == D("-200")
    assert any("past what you can spend" in m["text"] for m in over["messages"])


def test_spend_check_recognises_paying_back_a_friend(client, auth):
    set_balance(client, auth, "3000")
    rahul = add_person(client, auth, "Rahul", upi_id="rahul@okaxis")
    add_txn(client, auth, amount="200", counterparty="Dominos", paid_by_person_id=rahul["id"], payment_method="other")
    r = client.post("/api/guide/spend-check", json={"amount": "200", "upi_id": "Rahul@OKAXIS"}, headers=auth).json()
    assert r["payee"]["name"] == "Rahul"
    assert "settlement" in r["messages"][0]["text"]


def test_spend_check_rejects_bad_amounts(client, auth):
    assert client.post("/api/guide/spend-check", json={"amount": "0"}, headers=auth).status_code == 422
    assert client.post("/api/guide/spend-check", json={"amount": "-5"}, headers=auth).status_code == 422


def test_reminders_respect_interval(client, auth, db):
    set_balance(client, auth, "3000")
    rahul = add_person(client, auth, "Rahul", remind_every_days=3)
    priya = add_person(client, auth, "Priya", remind_every_days=0)  # reminders off
    add_txn(client, auth, amount="200", counterparty="Dominos", paid_by_person_id=rahul["id"], payment_method="other")
    add_txn(client, auth, amount="150", nature="loan_given", person_id=priya["id"], counterparty="Priya")

    r = client.get("/api/guide/reminders", headers=auth).json()
    assert [x["name"] for x in r["outstanding"]] == ["Rahul", "Priya"]  # what I owe comes first
    assert r["outstanding"][0]["text"] == "You still owe Rahul ₹200."
    assert r["outstanding"][1]["text"] == "Priya still owes you ₹150."
    assert [x["name"] for x in r["due"]] == ["Rahul"]

    assert client.post(f"/api/guide/reminders/{rahul['id']}/shown", headers=auth).status_code == 204
    assert client.get("/api/guide/reminders", headers=auth).json()["due"] == []
    # Three days later it is due again.
    db.execute(update(Person).values(last_reminded_at=datetime.now(timezone.utc) - timedelta(days=3, minutes=1)))
    db.commit()
    assert [x["name"] for x in client.get("/api/guide/reminders", headers=auth).json()["due"]] == ["Rahul"]


def test_reminder_for_other_users_person_is_404(client, auth, other_auth):
    p = add_person(client, auth, "Rahul")
    assert client.post(f"/api/guide/reminders/{p['id']}/shown", headers=other_auth).status_code == 404


def _capture(client, auth, ref="433599990011", amount="20.00", to="RAVI STORES"):
    client.patch("/api/settings", json={"ingestion_consent": True}, headers=auth)
    sms = f"Sent Rs.{amount} From HDFC Bank A/C *1234 To {to} On {today_str('%d/%m/%y')} Ref {ref}"
    return ingest(client, auth, sms, channel="sms", sender="HDFCBK")


def test_captured_payment_asks_and_yes_confirms(client, auth):
    set_balance(client, auth, "3000", budget="3000")
    r = _capture(client, auth)
    assert r["status"] == "created"
    assert r["question"] == f"You spent ₹20 at {r['transaction']['counterparty']}, right?"
    pending = client.get("/api/guide/captures/pending", headers=auth).json()
    assert [p["event_id"] for p in pending] == [r["event_id"]]

    yes = client.post(f"/api/guide/captures/{r['event_id']}/answer", json={"answer": "yes"}, headers=auth).json()
    assert yes["status"] == "confirmed" and yes["messages"]
    assert client.get(f"/api/transactions/{r['transaction']['id']}", headers=auth).json()["verification_status"] == "verified"
    assert client.get("/api/guide/captures/pending", headers=auth).json() == []
    # Changing your mind later is allowed: No still removes it, and then it's settled.
    assert client.post(f"/api/guide/captures/{r['event_id']}/answer", json={"answer": "no"},
                       headers=auth).json()["status"] == "removed"
    again = client.post(f"/api/guide/captures/{r['event_id']}/answer", json={"answer": "yes"}, headers=auth)
    assert again.status_code == 422


def test_no_removes_the_captured_payment_and_it_stays_removed(client, auth):
    set_balance(client, auth, "3000")
    r = _capture(client, auth, ref="433599990012")
    no = client.post(f"/api/guide/captures/{r['event_id']}/answer", json={"answer": "no"}, headers=auth).json()
    assert no["status"] == "removed"
    assert client.get(f"/api/transactions/{r['transaction']['id']}", headers=auth).status_code == 404
    # The same SMS delivered again (phone retry) must not bring it back.
    assert _capture(client, auth, ref="433599990012")["status"] == "duplicate"
    assert client.get("/api/transactions", headers=auth).json()["total"] == 0


def test_other_user_cannot_answer_my_capture(client, auth, other_auth):
    set_balance(client, auth, "3000")
    r = _capture(client, auth, ref="433599990013")
    assert client.post(f"/api/guide/captures/{r['event_id']}/answer", json={"answer": "no"},
                       headers=other_auth).status_code == 404


def test_nudge_mentions_debts(client, auth):
    set_balance(client, auth, "3000", budget="3000")
    rahul = add_person(client, auth, "Rahul")
    add_txn(client, auth, amount="200", counterparty="Dominos", paid_by_person_id=rahul["id"], payment_method="other")
    msgs = client.get("/api/guide/nudges", headers=auth).json()
    assert any(m["text"].startswith("₹2,800 left of ₹3,000") for m in msgs)
    assert any("You still owe Rahul ₹200." == m["text"] for m in msgs)
