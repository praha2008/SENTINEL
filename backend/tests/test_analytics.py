from decimal import Decimal

from tests.conftest import add_person, add_txn, now_iso, set_balance


def test_insufficient_data_is_stated(client, auth):
    add_txn(client, auth, amount="50")
    ins = client.get("/api/insights", headers=auth).json()["insights"]
    assert any(i["id"] == "insufficient_data" for i in ins)


def test_monthly_summary_and_categories(client, auth):
    set_balance(client, auth, "0")
    cats = {c["slug"]: c["id"] for c in client.get("/api/categories", headers=auth).json()}
    add_txn(client, auth, amount="3000", direction="credit", counterparty="Dad")
    add_txn(client, auth, amount="200", category_id=cats["restaurants"])
    add_txn(client, auth, amount="100", category_id=cats["transport"])
    s = client.get("/api/analytics/summary", headers=auth).json()
    assert Decimal(s["income"]) == 3000 and Decimal(s["net_spending"]) == 300 and Decimal(s["savings"]) == 2700
    rep = client.get("/api/analytics/report", headers=auth).json()
    assert [c["slug"] for c in rep["categories"]] == ["restaurants", "transport"]
    assert sum(Decimal(x["spending"]) for x in rep["series"]) == 300
    assert len(rep["weekday"]) == 7


def test_report_csv(client, auth):
    add_txn(client, auth, amount="120", counterparty="Swiggy")
    r = client.get("/api/reports/export.csv", headers=auth)
    assert r.status_code == 200 and "Net Spending" in r.text and "Swiggy" in r.text


def test_insights_from_real_history(client, auth):
    set_balance(client, auth, "5000", budget="3000")
    rahul = add_person(client, auth, "Rahul")
    for d in range(0, 20):
        add_txn(client, auth, amount="60", counterparty="Canteen", occurred_at=now_iso(days_ago=d))
    for d in (0, 1, 2):
        add_txn(client, auth, amount="150", counterparty="Rahul", purpose="friends", person_id=rahul["id"],
                occurred_at=now_iso(days_ago=d))
    ins = {i["id"]: i for i in client.get("/api/insights", headers=auth).json()["insights"]}
    assert "insufficient_data" not in ins
    assert "social_share" in ins and "%" in ins["social_share"]["message"]
    assert "top_category" in ins


def test_assistant_answers_from_data(client, auth):
    set_balance(client, auth, "2000", budget="3000")
    rahul = add_person(client, auth, "Rahul")
    cats = {c["slug"]: c["id"] for c in client.get("/api/categories", headers=auth).json()}
    add_txn(client, auth, amount="180", counterparty="Rahul", person_id=rahul["id"], purpose="friends")
    add_txn(client, auth, amount="250", category_id=cats["restaurants"])

    def ask(q):
        r = client.post("/api/assistant/ask", json={"question": q}, headers=auth)
        assert r.status_code == 200
        return r.json()

    a = ask("How much did I spend on Rahul this month?")
    assert a["intent"] == "spend_on_person" and "₹180" in a["answer"]
    a = ask("How much did I spend on others?")
    assert a["intent"] == "social_spending" and "₹180" in a["answer"]
    a = ask("Can I afford to spend ₹500 today?")
    assert a["intent"] == "affordability" and a["data"]["amount"] == "500"
    a = ask("Which category consumes most of my money?")
    assert a["intent"] == "top_category" and "Restaurants" in a["answer"]
    a = ask("Compare my food expenditure this month and last month")
    assert a["intent"] == "category_compare"
    a = ask("How much money do I have available until month-end?")
    assert a["intent"] == "available_funds"
    a = ask("what's the weather")
    assert a["intent"] == "help"


def test_weekday_pattern_ignores_refunds_and_history_skips_empty_months(client, auth):
    set_balance(client, auth, "1000")
    order = add_txn(client, auth, amount="400", counterparty="Amazon", occurred_at=now_iso(days_ago=3))
    add_txn(client, auth, amount="400", direction="credit", nature="refund", counterparty="Amazon",
            related_transaction_id=order["id"], occurred_at=now_iso(days_ago=1))
    rep = client.get("/api/analytics/report", headers=auth).json()
    # A refund must never make a weekday's spending negative; it is gross expense only.
    assert all(Decimal(w["total"]) >= 0 for w in rep["weekday"])
    assert sum(Decimal(w["total"]) for w in rep["weekday"]) == 400
    # A brand-new user has no earlier months, so history starts at the first month with data.
    # (Date-independent: the order may fall in the previous month near a month boundary.)
    perf = rep["budget_performance"]
    assert 1 <= len(perf) <= 2 and Decimal(perf[0]["spent"]) != 0 or len(perf) == 1
