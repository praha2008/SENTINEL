"""Remembered payee names ("call this Geetham") and Reset all data."""
from tests.conftest import add_person, add_txn, set_balance
from tests.test_ingestion import ingest, today_str


def _sms(client, auth, ref, amount="300.00", to="GEETHAM REST PVT", upi=None):
    client.patch("/api/settings", json={"ingestion_consent": True}, headers=auth)
    if upi:
        text = f"Rs.{amount} debited from A/c XX1234 on {today_str('%d-%m-%y')} to VPA {upi} (UPI Ref No {ref})"
    else:
        text = f"Sent Rs.{amount} From HDFC Bank A/C *1234 To {to} On {today_str('%d/%m/%y')} Ref {ref}"
    return ingest(client, auth, text, channel="sms", sender="HDFCBK")


def _rename(client, auth, txn_id, name):
    r = client.patch(f"/api/transactions/{txn_id}", json={"counterparty": name}, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def test_unnamed_payee_keeps_the_message_name(client, auth):
    r = _sms(client, auth, "500000000001")
    assert r["transaction"]["counterparty"].lower().startswith("geetham")


def test_rename_by_upi_applies_to_future_and_past_payments(client, auth):
    first = _sms(client, auth, "500000000002", upi="geetham.rest@okicici")
    assert first["status"] == "created", first
    earlier = _sms(client, auth, "500000000003", amount="120.00", upi="geetham.rest@okicici")
    _rename(client, auth, first["transaction"]["id"], "Hotel Geetham")
    # Earlier payment to the same UPI id is renamed too.
    assert client.get(f"/api/transactions/{earlier['transaction']['id']}", headers=auth).json()["counterparty"] == "Hotel Geetham"
    # And the next one arrives already named, with the question using that name.
    nxt = _sms(client, auth, "500000000004", amount="80.00", upi="geetham.rest@okicici")
    assert nxt["transaction"]["counterparty"] == "Hotel Geetham"
    assert nxt["question"] == "You spent ₹80 at Hotel Geetham, right?"


def test_rename_without_upi_uses_the_message_name(client, auth):
    first = _sms(client, auth, "500000000005", to="SRI MURUGAN TIFFIN")
    _rename(client, auth, first["transaction"]["id"], "Murugan Idli")
    nxt = _sms(client, auth, "500000000006", amount="60.00", to="SRI MURUGAN TIFFIN")
    assert nxt["transaction"]["counterparty"] == "Murugan Idli"
    # A different shop is untouched.
    other = _sms(client, auth, "500000000007", amount="45.00", to="ANNAPOORNA")
    assert other["transaction"]["counterparty"] != "Murugan Idli"


def test_renamed_payee_still_dedupes_sms_and_app_notification(client, auth):
    first = _sms(client, auth, "500000000008", to="SRI MURUGAN TIFFIN")
    _rename(client, auth, first["transaction"]["id"], "Murugan Idli")
    sms = _sms(client, auth, "500000000009", amount="75.00", to="SRI MURUGAN TIFFIN")
    assert sms["status"] == "created"
    # Same payment again from another source without a reference number.
    gpay = ingest(client, auth, "You paid ₹75.00 to SRI MURUGAN TIFFIN", channel="notification",
                  app_package="com.google.android.apps.nbu.paisa.user")
    assert gpay["status"] in ("duplicate", "ignored"), gpay


def test_renames_are_private_per_user(client, auth, other_auth):
    first = _sms(client, auth, "500000000010", upi="geetham.rest@okicici")
    _rename(client, auth, first["transaction"]["id"], "Hotel Geetham")
    theirs = _sms(client, other_auth, "500000000010", upi="geetham.rest@okicici")
    assert theirs["transaction"]["counterparty"] != "Hotel Geetham"


def test_manual_entry_name_is_respected(client, auth):
    first = _sms(client, auth, "500000000011", upi="geetham.rest@okicici")
    _rename(client, auth, first["transaction"]["id"], "Hotel Geetham")
    t = add_txn(client, auth, amount="50", counterparty="Lunch with team", upi_id="geetham.rest@okicici")
    assert t["counterparty"] == "Lunch with team"


def test_reset_all_data(client, auth):
    set_balance(client, auth, "3000")
    rahul = add_person(client, auth, "Rahul")
    add_txn(client, auth, amount="200", counterparty="Dominos", paid_by_person_id=rahul["id"], payment_method="other")
    first = _sms(client, auth, "500000000012", upi="geetham.rest@okicici")
    _rename(client, auth, first["transaction"]["id"], "Hotel Geetham")

    assert client.post("/api/privacy/reset", json={"password": "wrong"}, headers=auth).status_code == 403
    assert client.post("/api/privacy/reset", json={"password": "secret123"}, headers=auth).status_code == 204

    assert client.get("/api/transactions", headers=auth).json()["total"] == 0
    assert client.get("/api/people", headers=auth).json() == []
    s = client.get("/api/settings", headers=auth).json()
    assert s["onboarded"] is False and s["ingestion_consent"] is False
    assert len(client.get("/api/categories", headers=auth).json()) > 5  # defaults are back
    assert len(client.get("/api/accounts", headers=auth).json()) == 1
    # Still signed in, and the remembered names are gone.
    assert client.get("/api/auth/me", headers=auth).status_code == 200
    again = _sms(client, auth, "500000000013", upi="geetham.rest@okicici")
    assert again["transaction"]["counterparty"] != "Hotel Geetham"


def test_reset_does_not_touch_other_users(client, auth, other_auth):
    add_txn(client, other_auth, amount="99", counterparty="Theirs")
    client.post("/api/privacy/reset", json={"password": "secret123"}, headers=auth)
    assert client.get("/api/transactions", headers=other_auth).json()["total"] == 1
