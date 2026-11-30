"""Budgets, planned expenses, savings goals, recurring transactions, safe-to-spend."""
import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import bump_user_version
from app.core.db import get_db
from app.core.errors import NotFound
from app.deps import get_current_user, get_owned, get_user_settings
from app.models import (Budget, BudgetAllocation, Category, GoalContribution, RecurringTransaction, SavingsGoal, User,
                        UserSettings)
from app.schemas import (AllocationIn, AllocationOut, BudgetIn, BudgetOut, BudgetUpdate, ContributionIn, GoalIn,
                         GoalOut, GoalUpdate, RecurringIn, RecurringOut, RecurringUpdate)
from app.services import budget_engine, planning, recurring

router = APIRouter(prefix="/api", tags=["planning"])


# ------------------------------------------------------------------ budgets
def _budget_out(db, user, b: Budget, s: UserSettings) -> BudgetOut:
    o = BudgetOut.model_validate(b)
    ev = planning.evaluate_budget(db, user.id, b, s, planning.today_for(s))
    for k in ("period_start", "period_end", "spent", "carried_over", "remaining", "utilization", "status"):
        setattr(o, k, ev[k])
    return o


@router.get("/budgets", response_model=list[BudgetOut])
def list_budgets(user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
                 db: Session = Depends(get_db)):
    budgets = db.scalars(select(Budget).where(Budget.user_id == user.id)
                         .order_by(Budget.category_id.is_(None).desc(), Budget.created_at)).unique()
    return [_budget_out(db, user, b, s) for b in budgets]


@router.post("/budgets", response_model=BudgetOut, status_code=201)
def create_budget(body: BudgetIn, user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
                  db: Session = Depends(get_db)):
    if body.category_id:
        get_owned(db, Category, body.category_id, user)
    b = Budget(user_id=user.id, **body.model_dump())
    db.add(b)
    db.commit()
    db.refresh(b)
    bump_user_version(user.id)
    return _budget_out(db, user, b, s)


@router.patch("/budgets/{budget_id}", response_model=BudgetOut)
def update_budget(budget_id: uuid.UUID, body: BudgetUpdate, user: User = Depends(get_current_user),
                  s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    b = get_owned(db, Budget, budget_id, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(b, k, v)
    db.commit()
    bump_user_version(user.id)
    return _budget_out(db, user, b, s)


@router.delete("/budgets/{budget_id}", status_code=204)
def delete_budget(budget_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(get_owned(db, Budget, budget_id, user))
    db.commit()
    bump_user_version(user.id)
    return Response(status_code=204)


@router.post("/budgets/{budget_id}/allocations", response_model=AllocationOut, status_code=201)
def add_allocation(budget_id: uuid.UUID, body: AllocationIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    b = get_owned(db, Budget, budget_id, user)
    a = BudgetAllocation(budget_id=b.id, **body.model_dump())
    db.add(a)
    db.commit()
    bump_user_version(user.id)
    return a


def _owned_allocation(db, user, allocation_id) -> BudgetAllocation:
    a = db.scalar(select(BudgetAllocation).join(Budget).where(BudgetAllocation.id == allocation_id,
                                                              Budget.user_id == user.id))
    if a is None:
        raise NotFound("Planned expense not found")
    return a


@router.patch("/allocations/{allocation_id}", response_model=AllocationOut)
def toggle_allocation(allocation_id: uuid.UUID, body: dict, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    a = _owned_allocation(db, user, allocation_id)
    if "is_done" in body:
        a.is_done = bool(body["is_done"])
    db.commit()
    bump_user_version(user.id)
    return a


@router.delete("/allocations/{allocation_id}", status_code=204)
def delete_allocation(allocation_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned_allocation(db, user, allocation_id))
    db.commit()
    bump_user_version(user.id)
    return Response(status_code=204)


@router.get("/safe-to-spend")
def safe_to_spend(on: date | None = None, user: User = Depends(get_current_user),
                  s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    return planning.safe_to_spend(db, user.id, s, on)


# -------------------------------------------------------------------- goals
def _goal_out(g: SavingsGoal, today: date) -> GoalOut:
    o = GoalOut.model_validate(g)
    saved = sum((c.amount for c in g.contributions), Decimal("0"))
    rec = budget_engine.goal_recommendation(g.target_amount, saved, today, g.target_date)
    o.saved, o.remaining, o.progress = saved, rec["remaining"], rec["progress"]
    o.recommended_weekly, o.recommended_monthly, o.days_left = rec["weekly"], rec["monthly"], rec["days_left"]
    return o


@router.get("/goals", response_model=list[GoalOut])
def list_goals(user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
               db: Session = Depends(get_db)):
    today = planning.today_for(s)
    return [_goal_out(g, today) for g in db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user.id)
                                                    .order_by(SavingsGoal.created_at)).unique()]


@router.post("/goals", response_model=GoalOut, status_code=201)
def create_goal(body: GoalIn, user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
                db: Session = Depends(get_db)):
    g = SavingsGoal(user_id=user.id, **body.model_dump())
    db.add(g)
    db.commit()
    db.refresh(g)
    return _goal_out(g, planning.today_for(s))


@router.patch("/goals/{goal_id}", response_model=GoalOut)
def update_goal(goal_id: uuid.UUID, body: GoalUpdate, user: User = Depends(get_current_user),
                s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    g = get_owned(db, SavingsGoal, goal_id, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(g, k, v)
    db.commit()
    bump_user_version(user.id)
    return _goal_out(g, planning.today_for(s))


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(get_owned(db, SavingsGoal, goal_id, user))
    db.commit()
    bump_user_version(user.id)
    return Response(status_code=204)


@router.post("/goals/{goal_id}/contributions", response_model=GoalOut, status_code=201)
def contribute(goal_id: uuid.UUID, body: ContributionIn, user: User = Depends(get_current_user),
               s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    g = get_owned(db, SavingsGoal, goal_id, user)
    saved = sum((c.amount for c in g.contributions), Decimal("0"))
    if saved + body.amount < 0:
        from app.core.errors import ValidationFailed

        raise ValidationFailed("You cannot withdraw more than has been saved for this goal")
    g.contributions.append(GoalContribution(amount=body.amount, note=body.note,
                                            contributed_on=body.contributed_on or planning.today_for(s)))
    db.commit()
    db.refresh(g)
    bump_user_version(user.id)
    return _goal_out(g, planning.today_for(s))


# ---------------------------------------------------------------- recurring
@router.get("/recurring", response_model=list[RecurringOut])
def list_recurring(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(RecurringTransaction).where(RecurringTransaction.user_id == user.id)
                           .order_by(RecurringTransaction.status, RecurringTransaction.next_due_date)).unique())


@router.post("/recurring/detect", response_model=list[RecurringOut])
def detect(user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
           db: Session = Depends(get_db)):
    recurring.detect(db, user.id, planning.today_for(s))
    return list_recurring(user, db)


@router.post("/recurring", response_model=RecurringOut, status_code=201)
def create_recurring(body: RecurringIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.category_id:
        get_owned(db, Category, body.category_id, user)
    key = body.name.lower().strip()
    r = RecurringTransaction(user_id=user.id, match_key=key, status="confirmed", occurrences=0, **body.model_dump())
    db.add(r)
    db.commit()
    bump_user_version(user.id)
    return r


@router.patch("/recurring/{rec_id}", response_model=RecurringOut)
def update_recurring(rec_id: uuid.UUID, body: RecurringUpdate, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    r = get_owned(db, RecurringTransaction, rec_id, user)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(r, k, v)
    db.commit()
    bump_user_version(user.id)
    return r


@router.delete("/recurring/{rec_id}", status_code=204)
def delete_recurring(rec_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(get_owned(db, RecurringTransaction, rec_id, user))
    db.commit()
    bump_user_version(user.id)
    return Response(status_code=204)
