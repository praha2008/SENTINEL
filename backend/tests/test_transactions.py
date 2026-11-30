from decimal import Decimal

from tests.conftest import add_txn, now_iso, set_balance


def balance(client, h) -> Decimal:
    return sum(Decimal(a["balance"]) for a in client.get("/api/accounts", headers=h).json())


def test_create_debit_and_credit_affect_balance(client, auth):
    set_balance(client, auth, "1000")
    add_txn(client, auth, amount="180.00", direction="debit", counterparty="Rahul")
    add_txn(client, auth, amount="500.00", direction="credit", counterparty="Dad")
    assert balance(client, auth) == Decimal("1320.00")
    dash = client.get("/api/dashboard", headers=auth).json()
    assert Decimal(dash["period"]["income"]) == Decimal("500")
    assert Decimal(dash["period"]["net_spending"]) == Decimal("180")


def test_money_is_exact_decimal(client, auth):
    set_balance(client, auth, "0.30")
    for _ in range(3):
        add_txn(client, auth, amount="0.10", direction="debit")
    assert balance(client, auth) == Decimal("0.00")
    t = add_txn(client, auth, amount="19.99")
    assert t["amount"] == "19.99"


def test_pending_and_failed_do_not_change_balance(client, auth):
    set_balance(client, auth, "1000")
    add_txn(client, auth, amount="300", status="pending")
    add_txn(client, auth, amount="200", status="failed")
    assert balance(client, auth) == Decimal("1000")


def test_update_and_delete_recalculate(client, auth):
    set_balance(client, auth, "1000")
    t = add_txn(client, auth, amount="100")
    r = client.patch(f"/api/transactions/{t['id']}", json={"amount": "250.50", "notes": "edited"}, headers=auth)
    assert r.status_code == 200 and r.json()["amount"] == "250.50"
    assert balance(client, auth) == Decimal("749.50")
    assert client.delete(f"/api/transactions/{t['id']}", headers=auth).status_code == 204
    assert balance(client, auth) == Decimal("1000")
    assert client.get(f"/api/transactions/{t['id']}", headers=auth).status_code == 404


def test_validation_rules(client, auth):
    bad = [
        {"amount": "-5", "direction": "debit", "occurred_at": now_iso()},
        {"amount": "0", "direction": "debit", "occurred_at": now_iso()},
        {"amount": "10.999", "direction": "debit", "occurred_at": now_iso()},
        {"amount": "10", "direction": "debit", "nature": "income", "occurred_at": now_iso()},
        {"amount": "10", "direction": "debit", "nature": "loan_given", "occurred_at": now_iso()},  # needs person
        {"amount": "10", "direction": "sideways", "occurred_at": now_iso()},
    ]
    for body in bad:
        assert client.post("/api/transactions", json=body, headers=auth).status_code == 422, body


def test_auto_categorisation_and_review(client, auth):
    swiggy = add_txn(client, auth, counterparty="Swiggy", upi_id="swiggy@icici")
    assert swiggy["category"]["slug"] == "restaurants"
    assert swiggy["verification_status"] == "auto"
    unknown = add_txn(client, auth, counterparty="XQZ 993")
    assert unknown["category"]["slug"] == "other"
    assert unknown["verification_status"] == "needs_review"


def test_correction_is_learned_for_future(client, auth):
    cats = {c["slug"]: c["id"] for c in client.get("/api/categories", headers=auth).json()}
    t1 = add_txn(client, auth, counterparty="Sharma Stores", upi_id="sharma.store@ybl")
    r = client.patch(f"/api/transactions/{t1['id']}", json={"category_id": cats["groceries"]}, headers=auth)
    assert r.json()["verification_status"] == "verified"
    t2 = add_txn(client, auth, counterparty="Sharma Stores", upi_id="sharma.store@ybl")
    assert t2["category"]["slug"] == "groceries"
    assert float(t2["confidence"]) >= 0.95
    rules = client.get("/api/rules", headers=auth).json()
    assert rules[0]["pattern"] == "sharma.store@ybl" and rules[0]["origin"] == "correction"


def test_custom_category(client, auth):
    r = client.post("/api/categories", json={"name": "Gym & Fitness", "icon": "dumbbell", "color": "#22d3ee"},
                    headers=auth)
    assert r.status_code == 201
    cid = r.json()["id"]
    t = add_txn(client, auth, category_id=cid)
    assert t["category"]["name"] == "Gym & Fitness" and t["verification_status"] == "verified"
    assert client.delete(f"/api/categories/{cid}", headers=auth).status_code == 204
    assert client.get(f"/api/transactions/{t['id']}", headers=auth).json()["category"]["slug"] == "other"


def test_search_filter_sort_paginate(client, auth):
    add_txn(client, auth, amount="50", counterparty="Campus Canteen", payment_method="cash", tags=["college"])
    add_txn(client, auth, amount="300", counterparty="Swiggy", upi_id="swiggy@icici")
    add_txn(client, auth, amount="3000", direction="credit", counterparty="Dad")
    add_txn(client, auth, amount="20", counterparty="Old thing", occurred_at=now_iso(days_ago=40))

    def get(qs):
        return client.get(f"/api/transactions?{qs}", headers=auth).json()

    assert get("q=canteen")["total"] == 1
    assert get("direction=credit")["total"] == 1
    assert get("payment_method=cash")["total"] == 1
    assert get("tag=college")["total"] == 1
    assert get("min_amount=100&max_amount=1000")["total"] == 1
    from datetime import date, timedelta

    start = (date.today() - timedelta(days=7)).isoformat()
    assert get(f"start={start}")["total"] == 3
    amounts = [t["amount"] for t in get("sort=amount&order=asc")["items"]]
    assert amounts == sorted(amounts, key=Decimal)
    page = get("page=2&page_size=3")
    assert page["total"] == 4 and len(page["items"]) == 1 and page["pages"] == 2
    cats = {c["slug"]: c["id"] for c in client.get("/api/categories", headers=auth).json()}
    assert get(f"category_id={cats['restaurants']}")["total"] == 1


def test_bulk_operations(client, auth):
    ids = [add_txn(client, auth, counterparty=f"Shop {i}")["id"] for i in range(3)]
    cats = {c["slug"]: c["id"] for c in client.get("/api/categories", headers=auth).json()}
    r = client.post("/api/transactions/bulk", json={"ids": ids, "action": "categorize",
                                                    "category_id": cats["shopping"]}, headers=auth)
    assert r.json()["affected"] == 3
    r = client.post("/api/transactions/bulk", json={"ids": ids[:2], "action": "add_tag", "tag": "Trip"}, headers=auth)
    assert r.json()["affected"] == 2
    assert client.get("/api/transactions?tag=trip", headers=auth).json()["total"] == 2
    client.post("/api/transactions/bulk", json={"ids": ids, "action": "delete"}, headers=auth)
    assert client.get("/api/transactions", headers=auth).json()["total"] == 0


def test_duplicate_reference_rejected(client, auth):
    add_txn(client, auth, reference_number="433512345678")
    r = client.post("/api/transactions", json={"amount": "100", "direction": "debit", "occurred_at": now_iso(),
                                               "reference_number": "433512345678"}, headers=auth)
    assert r.status_code == 409


def test_csv_export_with_injection_guard(client, auth):
    add_txn(client, auth, counterparty="Swiggy", description="=HYPERLINK(\"http://evil\")")
    r = client.get("/api/transactions/export.csv", headers=auth)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.text.strip().splitlines()
    assert lines[0].startswith("id,date,time,amount")
    assert "'=HYPERLINK" in lines[1]
