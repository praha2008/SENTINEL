"""Money guide endpoints: pre-payment check, nudges, debt reminders and the
Yes/No answer for captured payments. See ``app/services/guide.py``."""
import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.deps import get_current_user, get_user_settings
from app.models import User, UserSettings
from app.schemas import CaptureAnswerIn, SpendCheckIn
from app.services import guide

router = APIRouter(prefix="/api/guide", tags=["guide"])


@router.post("/spend-check")
def spend_check(body: SpendCheckIn, user: User = Depends(get_current_user),
                s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    """Before paying: what you'll still have this month if you pay this amount."""
    return guide.spend_check(db, user, s, body.amount, upi_id=body.upi_id, person_id=body.person_id)


@router.get("/nudges")
def nudges(user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
           db: Session = Depends(get_db)):
    """Short messages on where the month stands (budget left, pace, what you owe)."""
    return guide.spend_nudges(db, user, s)


@router.get("/reminders")
def reminders(user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
              db: Session = Depends(get_db)):
    """Open balances with people; ``due`` are the ones to remind about now."""
    return guide.reminders(db, user, s)


@router.post("/reminders/{person_id}/shown", status_code=204)
def reminder_shown(person_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The phone showed this reminder; the next one comes after the person's interval."""
    guide.mark_reminded(db, user, person_id)
    return Response(status_code=204)


@router.get("/captures/pending")
def pending_captures(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Captured payments not yet answered with Yes or No."""
    return guide.pending_captures(db, user)


@router.post("/captures/{event_id}/answer")
def answer_capture(event_id: uuid.UUID, body: CaptureAnswerIn, user: User = Depends(get_current_user),
                   s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    """Yes keeps the captured payment (confirmed); No removes it."""
    return guide.answer_capture(db, user, s, event_id, body.answer)
