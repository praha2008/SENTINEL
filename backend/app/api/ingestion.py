import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.deps import get_current_user, get_user_settings, rate_limit
from app.models import IngestionLog, NotificationEvent, User, UserSettings
from app.schemas import IngestBatchIn, IngestIn, IngestResult, ParsePreviewOut, ReviewEventOut, TransactionOut
from app.services import guide, recurring
from app.services.ingestion import Pipeline, confirm_review_event, reject_review_event
from app.services.sms_parser import parse_message

router = APIRouter(prefix="/api/ingest", tags=["ingestion"])
limit = rate_limit("ingest", "ingest_rate_limit", "ingest_rate_window_seconds")


def _out(r: dict, currency: str = "INR") -> IngestResult:
    t = r.get("transaction")
    txn = TransactionOut.model_validate(t) if t is not None else None
    question = guide.question_for(t, currency) if t is not None and r["status"] == "created" else None
    return IngestResult(event_id=r["event_id"], status=r["status"], message_type=r["message_type"],
                        reason=r["reason"], confidence=r["confidence"], transaction=txn, parsed=r.get("parsed"),
                        question=question)


@router.post("/parse", response_model=ParsePreviewOut)
def parse_only(body: IngestIn, s: UserSettings = Depends(get_user_settings)):
    """Dry run: show what the parser extracts without saving anything."""
    p = parse_message(body.text, body.sender, body.received_at or datetime.now(timezone.utc), s.timezone)
    return ParsePreviewOut(message_type=p.message_type, is_transaction=p.is_transaction, parsed=p.to_public_dict())


@router.post("/message", response_model=IngestResult, dependencies=[Depends(limit)])
def ingest_one(body: IngestIn, bg: BackgroundTasks, user: User = Depends(get_current_user),
               s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    r = Pipeline(db, user, s).ingest(body.text, body.channel, body.sender, body.app_package, body.received_at)
    if r["status"] == "created":
        bg.add_task(recurring.run_detection_background, user.id)
    return _out(r, s.currency)


@router.post("/batch", response_model=list[IngestResult], dependencies=[Depends(limit)])
def ingest_batch(body: IngestBatchIn, bg: BackgroundTasks, user: User = Depends(get_current_user),
                 s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    """Used by the Android app to flush its offline queue. Idempotent per message."""
    pipe = Pipeline(db, user, s)
    out = [_out(pipe.ingest(e.text, e.channel, e.sender, e.app_package, e.received_at), s.currency)
           for e in body.events]
    bg.add_task(recurring.run_detection_background, user.id)
    return out


@router.get("/events", response_model=list[ReviewEventOut])
def list_events(status: str | None = None, limit_: int = Query(50, alias="limit", le=200),
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(NotificationEvent).where(NotificationEvent.user_id == user.id)
    if status:
        q = q.where(NotificationEvent.status == status)
    return list(db.scalars(q.order_by(NotificationEvent.created_at.desc()).limit(limit_)))


@router.get("/stats")
def stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(NotificationEvent.status, func.count()).where(NotificationEvent.user_id == user.id)
                      .group_by(NotificationEvent.status)).all()
    return {k: v for k, v in rows}


@router.post("/events/{event_id}/confirm", response_model=ReviewEventOut)
def confirm(event_id: uuid.UUID, body: dict, user: User = Depends(get_current_user),
            s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    allowed = {"amount", "direction", "counterparty", "occurred_at", "category_id", "purpose", "person_id", "nature"}
    return confirm_review_event(db, user, s, event_id, {k: v for k, v in body.items() if k in allowed})


@router.post("/events/{event_id}/reject", status_code=204)
def reject(event_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    reject_review_event(db, user, event_id)
    return Response(status_code=204)


@router.get("/logs")
def logs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(IngestionLog).where(IngestionLog.user_id == user.id)
                      .order_by(IngestionLog.id.desc()).limit(100))
    return [{"id": r.id, "event_id": r.event_id, "stage": r.stage, "outcome": r.outcome, "detail": r.detail,
             "created_at": r.created_at} for r in rows]
