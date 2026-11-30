import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.deps import get_current_user, get_owned, get_user_settings
from app.models import Transaction, User, UserSettings
from app.schemas import BulkAction, TransactionIn, TransactionOut, TransactionPage, TransactionUpdate
from app.services import csv_import, recurring
from app.services import transactions as svc

router = APIRouter(prefix="/api/transactions", tags=["transactions"])


def filters(
    q: str | None = Query(None, max_length=100), start: date | None = None, end: date | None = None,
    category_id: uuid.UUID | None = None, direction: Literal["debit", "credit"] | None = None,
    payment_method: str | None = None, person_id: uuid.UUID | None = None, purpose: str | None = None,
    status: str | None = None, verification: str | None = None, min_amount: Decimal | None = None,
    max_amount: Decimal | None = None, tag: str | None = None, account_id: uuid.UUID | None = None,
    source: str | None = None, nature: str | None = None,
):
    return {k: v for k, v in locals().items()}


@router.get("", response_model=TransactionPage)
def list_transactions(
    f: dict = Depends(filters), page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
    sort: Literal["date", "amount", "counterparty", "created"] = "date", order: Literal["asc", "desc"] = "desc",
    user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
    db: Session = Depends(get_db),
):
    return svc.list_transactions(db, user.id, page=page, page_size=page_size, sort=sort, order=order,
                                 tz=s.timezone, **f)


@router.get("/export.csv")
def export(f: dict = Depends(filters), user: User = Depends(get_current_user),
           s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    data = svc.export_csv(db, user.id, s, **f)
    return Response(data, media_type="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=sentinel-transactions-{date.today()}.csv"})


@router.post("", response_model=TransactionOut, status_code=201)
def create(body: TransactionIn, bg: BackgroundTasks, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    txn = svc.create_transaction(db, user, body)
    bg.add_task(recurring.run_detection_background, user.id)
    return txn


@router.get("/{txn_id}", response_model=TransactionOut)
def get_one(txn_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_owned(db, Transaction, txn_id, user)


@router.patch("/{txn_id}", response_model=TransactionOut)
def update(txn_id: uuid.UUID, body: TransactionUpdate, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    return svc.update_transaction(db, user, get_owned(db, Transaction, txn_id, user), body)


@router.delete("/{txn_id}", status_code=204)
def delete(txn_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    svc.delete_transaction(db, user, get_owned(db, Transaction, txn_id, user))
    return Response(status_code=204)


@router.post("/bulk")
def bulk(body: BulkAction, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"affected": svc.bulk_action(db, user, body)}


# --------------------------------------------------------------- CSV import
import json  # noqa: E402


def _mapping(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        m = json.loads(raw)
        return m if isinstance(m, dict) else None
    except json.JSONDecodeError:
        return None


@router.post("/import/preview")
async def import_preview(file: UploadFile = File(...), mapping: str | None = Form(None),
                         account_id: uuid.UUID | None = Form(None), date_format: str | None = Form(None),
                         user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
                         db: Session = Depends(get_db)):
    raw = await file.read(csv_import.MAX_BYTES + 1)
    return csv_import.process(db, user, s, raw, _mapping(mapping), account_id, date_format or None, dry_run=True)


@router.post("/import/commit")
async def import_commit(bg: BackgroundTasks, file: UploadFile = File(...), mapping: str | None = Form(None),
                        account_id: uuid.UUID | None = Form(None), date_format: str | None = Form(None),
                        user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
                        db: Session = Depends(get_db)):
    raw = await file.read(csv_import.MAX_BYTES + 1)
    report = csv_import.process(db, user, s, raw, _mapping(mapping), account_id, date_format or None, dry_run=False)
    bg.add_task(recurring.run_detection_background, user.id)
    report["rows"] = [r for r in report["rows"] if r["status"] != "ok"][:500]  # return problems only
    return report
