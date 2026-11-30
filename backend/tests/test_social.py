"""Social spending accounting: gifts, loans, shared bills, reimbursements, settlements."""
from decimal import Decimal

from tests.conftest import add_person, add_txn, set_balance


def people(client, h):
    return {p["name"]: p for p in client.get("/api/people", headers=h).json()}


def dash(client, h):
    return client.get("/api/dashboard", headers=h).json()


def test_gift_is_expense_without_repayment(client, auth):
    sneha = add_person(client, auth, "Sneha")
    add_txn(client, auth, amount="400", counterparty="Sneha", purpose="gift", person_id=sneha["id"])
    p = people(client, auth)["Sneha"]
    assert Decimal(p["spent_for"]) == 400 and Decimal(p["balance"]) == 0
    assert Decimal(dash(client, auth)["period"]["social_spending"]) == 400


def test_loan_tracks_amount_owed_and_is_not_spending(client, auth):
    set_balance(client, auth, "1000")
    arjun = add_person(client, auth, "Arjun")
    add_txn(client, auth, amount="500", direction="debit", nature="loan_given", person_id=arjun["id"])
    p = people(client, auth)["Arjun"]
    assert Decimal(p["balance"]) == 500 and Decimal(p["lent"]) == 500
    d = dash(client, auth)
    assert Decimal(d["period"]["net_spending"]) == 0  # lending is not consumption
    assert Decimal(d["total_balance"]) == 500  # but the cash really left


def test_reimbursement_is_not_income_and_reduces_debt(client, auth):
    set_balance(client, auth, "1000")
    arjun = add_person(client, auth, "Arjun")
    add_txn(client, auth, amount="500", nature="loan_given", person_id=arjun["id"])
    add_txn(client, auth, amount="300", direction="credit", nature="reimbursement", person_id=arjun["id"])
    p = people(client, auth)["Arjun"]
    assert Decimal(p["balance"]) == 200
    d = dash(client, auth)
    assert Decimal(d["period"]["income"]) == 0
    assert Decimal(d["total_balance"]) == 800


def test_shared_expense_counts_only_my_share(client, auth):
    set_balance(client, auth, "1000")
    rahul, arjun = add_person(client, auth, "Rahul"), add_person(client, auth, "Arjun")
    t = add_txn(client, auth, amount="600", counterparty="Pizza Hut", my_share="200",
                splits=[{"person_id": rahul["id"], "share_amount": "200"},
                        {"person_id": arjun["id"], "share_amount": "200"}])
    assert t["purpose"] == "shared" and len(t["splits"]) == 2
    d = dash(client, auth)
    assert Decimal(d["period"]["net_spending"]) == 200
    assert Decimal(d["total_balance"]) == 400  # full 600 left my account
    ps = people(client, auth)
    assert Decimal(ps["Rahul"]["balance"]) == 200 and Decimal(ps["Arjun"]["balance"]) == 200
    # Rahul pays back his share: no income, debt cleared.
    add_txn(client, auth, amount="200", direction="credit", nature="reimbursement", person_id=rahul["id"])
    assert Decimal(people(client, auth)["Rahul"]["balance"]) == 0
    assert Decimal(dash(client, auth)["period"]["income"]) == 0
    social = client.get("/api/analytics/social", headers=auth).json()
    assert Decimal(social["fronted_for_others"]) == 400
    assert Decimal(social["outstanding_owed_to_me"]) == 200


def test_split_must_add_up(client, auth):
    rahul = add_person(client, auth, "Rahul")
    r = client.post("/api/transactions", headers=auth, json={
        "amount": "600", "direction": "debit", "occurred_at": "2026-11-20T12:00:00+05:30", "my_share": "200",
        "splits": [{"person_id": rahul["id"], "share_amount": "300"}]})
    assert r.status_code == 422


def test_paid_by_friend_is_my_spending_and_my_debt(client, auth):
    set_balance(client, auth, "1000")
    priya = add_person(client, auth, "Priya")
    add_txn(client, auth, amount="150", counterparty="PVR", paid_by_person_id=priya["id"], payment_method="other")
    d = dash(client, auth)
    assert Decimal(d["period"]["net_spending"]) == 150
    assert Decimal(d["total_balance"]) == 1000  # no cash moved from my account
    assert Decimal(people(client, auth)["Priya"]["balance"]) == -150
    r = client.post(f"/api/people/{priya['id']}/settle", json={"amount": "150", "direction": "paid"}, headers=auth)
    assert r.status_code == 201 and Decimal(r.json()["new_balance"]) == 0
    d = dash(client, auth)
    assert Decimal(d["period"]["net_spending"]) == 150  # repayment is not counted twice
    assert Decimal(d["total_balance"]) == 850


def test_settle_received_and_ledger_history(client, auth):
    rahul = add_person(client, auth, "Rahul")
    add_txn(client, auth, amount="300", nature="loan_given", person_id=rahul["id"])
    client.post(f"/api/people/{rahul['id']}/settle", json={"amount": "100", "direction": "received",
                                                           "note": "part 1"}, headers=auth)
    detail = client.get(f"/api/people/{rahul['id']}", headers=auth).json()
    assert Decimal(detail["person"]["balance"]) == 200
    assert [Decimal(r["running_balance"]) for r in detail["ledger"]] == [300, 200]
    assert detail["settlements"][0]["note"] == "part 1"


def test_cannot_delete_person_with_balance(client, auth):
    rahul = add_person(client, auth, "Rahul")
    add_txn(client, auth, amount="50", nature="loan_given", person_id=rahul["id"])
    assert client.delete(f"/api/people/{rahul['id']}", headers=auth).status_code == 409


def test_social_vs_personal_split(client, auth):
    add_txn(client, auth, amount="100", purpose="personal")
    add_txn(client, auth, amount="300", purpose="friends")
    s = client.get("/api/analytics/social", headers=auth).json()
    assert Decimal(s["social_total"]) == 300 and Decimal(s["personal_total"]) == 100
    assert abs(s["social_share"] - 0.75) < 1e-9
