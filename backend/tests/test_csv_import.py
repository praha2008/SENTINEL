from decimal import Decimal

CSV = """Txn Date,Narration,Withdrawal Amt,Deposit Amt,Ref No
01/11/2026,UPI/DAD/dad@oksbi/Pocket money,,3000.00,433500000901
03/11/2026,UPI/SWIGGY/swiggy@icici/Food,245.00,,433500000902
04/11/2026,UPI/RAHUL/rahul@okaxis/chai,60.00,,433500000903
05/11/2026,bad row,abc,,433500000904
31/11/2026,invalid date,10,,433500000905
"""


def upload(client, h, path, data=CSV, **form):
    return client.post(f"/api/transactions/import/{path}", headers=h,
                       files={"file": ("statement.csv", data.encode(), "text/csv")}, data=form)


def test_preview_maps_columns_and_validates(client, auth):
    r = upload(client, auth, "preview")
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["mapping"]["date"] == "Txn Date" and rep["mapping"]["debit"] == "Withdrawal Amt"
    assert rep["valid"] == 3 and rep["failed"] == 2
    assert client.get("/api/transactions", headers=auth).json()["total"] == 0  # dry run saves nothing


def test_commit_imports_and_dedupes(client, auth):
    rep = upload(client, auth, "commit").json()
    assert rep["imported"] == 3 and rep["failed"] == 2
    errors = {r["row"]: r["reason"] for r in rep["rows"] if r["status"] == "error"}
    assert 5 in errors and 6 in errors
    items = client.get("/api/transactions?sort=date&order=asc", headers=auth).json()["items"]
    assert items[0]["direction"] == "credit" and Decimal(items[0]["amount"]) == 3000
    assert items[1]["category"]["slug"] == "restaurants"
    again = upload(client, auth, "commit").json()
    assert again["imported"] == 0 and again["duplicates"] == 3


def test_signed_amount_column_and_explicit_mapping(client, auth):
    data = "When,What,Value\n2026-11-02,Coffee,-80\n2026-11-03,Refund thing,50\n"
    import json

    r = upload(client, auth, "commit", data=data,
               mapping=json.dumps({"date": "When", "description": "What", "amount": "Value"}))
    rep = r.json()
    assert rep["imported"] == 2
    items = client.get("/api/transactions?sort=amount&order=desc", headers=auth).json()["items"]
    assert {(i["amount"], i["direction"]) for i in items} == {("80.00", "debit"), ("50.00", "credit")}


def test_missing_required_mapping(client, auth):
    r = upload(client, auth, "preview", data="foo,bar\n1,2\n")
    assert r.status_code == 422
