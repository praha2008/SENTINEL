from datetime import date, timedelta
from decimal import Decimal

from tests.conftest import add_txn, set_balance


def test_safe_to_spend_from_real_data(client, auth):
    set_balance(client, auth, "2000", budget="3000")
    add_txn(client, auth, amount="500")
    client.patch("/api/settings", json={"emergency_reserve": "300"}, headers=auth)
    s = client.get("/api/safe-to-spend", headers=auth).json()
    assert Decimal(s["current_funds"]) == 1500
    assert Decimal(s["available"]) == 1200
    assert Decimal(s["spent_this_period"]) == 500
    assert Decimal(s["budget_remaining"]) == 2500
    expected = (Decimal(1200) / s["days_remaining"]).quantize(Decimal("0.01"))
    assert Decimal(s["daily_allowance"]) == min(expected, (Decimal(2500) / s["days_remaining"]).quantize(Decimal("0.01")))


def test_historical_income_is_not_available_money(client, auth):
    set_balance(client, auth, "0", budget="3000")
    add_txn(client, auth, amount="3000", direction="credit", counterparty="Dad")
    add_txn(client, auth, amount="2900")
    s = client.get("/api/safe-to-spend", headers=auth).json()
    assert Decimal(s["current_funds"]) == 100  # not 3000


def test_planned_expense_and_recurring_reserved(client, auth):
    set_balance(client, auth, "2000", budget="3000")
    budget = client.get("/api/budgets", headers=auth).json()[0]
    end = date.fromisoformat(budget["period_end"])
    r = client.post(f"/api/budgets/{budget['id']}/allocations", json={"name": "Lab fee", "amount": "400",
                                                                      "due_date": end.isoformat()}, headers=auth)
    assert r.status_code == 201
    client.post("/api/recurring", json={"name": "Spotify", "expected_amount": "59", "cadence": "monthly",
                                        "next_due_date": end.isoformat(), "kind": "subscription"}, headers=auth)
    s = client.get("/api/safe-to-spend", headers=auth).json()
    assert Decimal(s["reserved_commitments"]) == Decimal("459")
    assert Decimal(s["available"]) == Decimal("1541")
    client.patch(f"/api/allocations/{r.json()['id']}", json={"is_done": True}, headers=auth)
    assert Decimal(client.get("/api/safe-to-spend", headers=auth).json()["reserved_commitments"]) == 59


def test_category_budget_and_refund(client, auth):
    cats = {c["slug"]: c["id"] for c in client.get("/api/categories", headers=auth).json()}
    b = client.post("/api/budgets", json={"name": "Food", "amount": "1000", "category_id": cats["restaurants"]},
                    headers=auth).json()
    order = add_txn(client, auth, amount="400", category_id=cats["restaurants"])
    add_txn(client, auth, amount="100", direction="credit", nature="refund", category_id=cats["restaurants"],
            related_transaction_id=order["id"])
    add_txn(client, auth, amount="999", category_id=cats["shopping"])
    b = next(x for x in client.get("/api/budgets", headers=auth).json() if x["id"] == b["id"])
    assert Decimal(b["spent"]) == 300 and Decimal(b["remaining"]) == 700 and b["status"] in ("on_track", "ahead_of_pace")


def test_weekly_and_custom_budgets(client, auth):
    r = client.post("/api/budgets", json={"name": "Week", "period_type": "weekly", "amount": "500"}, headers=auth)
    wk = r.json()
    assert (date.fromisoformat(wk["period_end"]) - date.fromisoformat(wk["period_start"])).days == 6
    bad = client.post("/api/budgets", json={"name": "Trip", "period_type": "custom", "amount": "500"}, headers=auth)
    assert bad.status_code == 422
    today = date.today()
    ok = client.post("/api/budgets", json={"name": "Trip", "period_type": "custom", "amount": "500",
                                           "start_date": (today - timedelta(days=2)).isoformat(),
                                           "end_date": (today + timedelta(days=5)).isoformat()}, headers=auth)
    assert ok.status_code == 201


def test_goals_contributions_and_recommendation(client, auth):
    g = client.post("/api/goals", json={"name": "Headphones", "target_amount": "2500",
                                        "target_date": (date.today() + timedelta(days=70)).isoformat()},
                    headers=auth).json()
    g = client.post(f"/api/goals/{g['id']}/contributions", json={"amount": "500"}, headers=auth).json()
    assert Decimal(g["saved"]) == 500 and g["progress"] == 0.2
    assert Decimal(g["recommended_weekly"]) == Decimal("200.00")
    assert client.post(f"/api/goals/{g['id']}/contributions", json={"amount": "-600"}, headers=auth).status_code == 422


def test_recurring_detection_and_confirmation(client, auth):
    from tests.conftest import now_iso

    for months_ago in (3, 2, 1, 0):
        add_txn(client, auth, amount="59", counterparty="Spotify", upi_id="spotify@hdfcbank",
                occurred_at=now_iso(days_ago=30 * months_ago + 1))
    found = client.post("/api/recurring/detect", headers=auth).json()
    spot = next(r for r in found if r["match_key"] == "spotify@hdfcbank")
    assert spot["cadence"] == "monthly" and spot["status"] == "suggested" and spot["kind"] == "subscription"
    r = client.patch(f"/api/recurring/{spot['id']}", json={"status": "rejected"}, headers=auth)
    assert r.json()["status"] == "rejected"
    again = client.post("/api/recurring/detect", headers=auth).json()
    assert next(r for r in again if r["id"] == spot["id"])["status"] == "rejected"
