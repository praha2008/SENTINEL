"""A user must never read or modify another user's data by changing an id."""
from tests.conftest import add_person, add_txn


def test_cannot_access_other_users_records(client, auth, other_auth):
    t = add_txn(client, auth, amount="999", counterparty="Secret")
    p = add_person(client, auth, "Rahul")
    b = client.post("/api/budgets", json={"name": "B", "amount": "100"}, headers=auth).json()
    g = client.post("/api/goals", json={"name": "G", "target_amount": "100"}, headers=auth).json()
    acc = client.get("/api/accounts", headers=auth).json()[0]

    for url in [f"/api/transactions/{t['id']}", f"/api/people/{p['id']}"]:
        assert client.get(url, headers=other_auth).status_code == 404
    assert client.patch(f"/api/transactions/{t['id']}", json={"amount": "1"}, headers=other_auth).status_code == 404
    assert client.delete(f"/api/transactions/{t['id']}", headers=other_auth).status_code == 404
    assert client.patch(f"/api/budgets/{b['id']}", json={"amount": "1"}, headers=other_auth).status_code == 404
    assert client.post(f"/api/goals/{g['id']}/contributions", json={"amount": "5"},
                       headers=other_auth).status_code == 404
    assert client.post(f"/api/people/{p['id']}/settle", json={"amount": "5", "direction": "paid"},
                       headers=other_auth).status_code == 404
    assert client.patch(f"/api/accounts/{acc['id']}", json={"name": "x"}, headers=other_auth).status_code == 404

    # Lists and aggregates never include the other user's rows
    assert client.get("/api/transactions", headers=other_auth).json()["total"] == 0
    assert client.get("/api/transactions?q=Secret", headers=other_auth).json()["total"] == 0
    assert client.get("/api/people", headers=other_auth).json() == []
    dash = client.get("/api/dashboard", headers=other_auth).json()
    assert dash["period"]["net_spending"] == "0"

    # Bulk ops silently ignore foreign ids
    r = client.post("/api/transactions/bulk", json={"ids": [t["id"]], "action": "delete"}, headers=other_auth)
    assert r.status_code == 404
    assert client.get(f"/api/transactions/{t['id']}", headers=auth).status_code == 200


def test_cannot_attach_foreign_references(client, auth, other_auth):
    p = add_person(client, auth, "Rahul")
    my_cat = client.get("/api/categories", headers=auth).json()[0]
    for extra in ({"person_id": p["id"], "purpose": "friends"}, {"category_id": my_cat["id"]},
                  {"nature": "loan_given", "person_id": p["id"]}):
        r = client.post("/api/transactions", json={"amount": "10", "direction": "debit",
                                                   "occurred_at": "2026-11-20T10:00:00+05:30", **extra},
                        headers=other_auth)
        assert r.status_code == 422, extra
