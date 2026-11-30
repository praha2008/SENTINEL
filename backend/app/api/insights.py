"""Dashboard (Command Center), analytics/reports, insights and the assistant."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Response
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import cache_get, cache_set
from app.core.db import get_db
from app.core.errors import ValidationFailed
from app.deps import get_current_user, get_user_settings
from app.models import Transaction, User, UserSettings
from app.schemas import AskIn, AskOut, TransactionOut
from app.services import analytics, assistant, finance, insights, planning
from app.services.budget_engine import monthly_period

router = APIRouter(prefix="/api", tags=["analytics & insights"])


def _dates(start: date | None, end: date | None, s: UserSettings) -> tuple[date, date]:
    today = planning.today_for(s)
    if start is None and end is None:
        start, _ = monthly_period(today, s.budget_cycle_start_day)
        end = today
    start = start or (end - timedelta(days=29))
    end = end or today
    if end < start:
        raise ValidationFailed("end must be on or after start")
    if (end - start).days > 3660:
        raise ValidationFailed("date range too large (max 10 years)")
    return start, end


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
              db: Session = Depends(get_db)):
    cached = cache_get(user.id, "dashboard")
    if cached is not None:
        return cached
    tz = s.timezone
    today = planning.today_for(s)
    sts = planning.safe_to_spend(db, user.id, s, today)
    p_start, p_end = sts["period_start"], sts["period_end"]
    period = analytics.summary(db, user.id, p_start, min(today, p_end), tz)
    balances = finance.account_balances(db, user.id, tz)
    recent = db.scalars(select(Transaction).where(Transaction.user_id == user.id)
                        .order_by(Transaction.occurred_at.desc()).limit(8)).unique()
    six_back = monthly_period(p_start - timedelta(days=150), s.budget_cycle_start_day)[0]
    owed, i_owe = finance.outstanding_receivables(db, user.id)
    data = {
        "currency": s.currency,
        "is_demo": user.is_demo,
        "onboarded": s.onboarded,
        "today": today,
        "total_balance": sum((b.balance for b in balances), 0),
        "accounts": [{"id": b.account.id, "name": b.account.name, "kind": b.account.kind, "balance": b.balance,
                      "mask": b.account.account_mask, "reported_balance": b.account.last_reported_balance}
                     for b in balances],
        "expected_monthly_income": s.expected_monthly_income,
        "period": period,
        "safe_to_spend": sts,
        "recent_transactions": [TransactionOut.model_validate(t) for t in recent],
        "categories": analytics.by_category(db, user.id, p_start, min(today, p_end), tz),
        "income_vs_expense": analytics.monthly_social_comparison(db, user.id, s, 6),
        "weekly_trend": analytics.timeseries(db, user.id, today - timedelta(days=7 * 8 - 1), today, tz, "week"),
        "daily_trend": analytics.timeseries(db, user.id, p_start, min(today, p_end), tz, "day"),
        "social": {"social": period["social_spending"], "personal": period["personal_spending"],
                   "share": period["social_share"], "owed_to_me": owed, "i_owe": i_owe},
        "upcoming": planning.upcoming_recurring(db, user.id, today, today + timedelta(days=30)),
        "alerts": insights.alerts_from(sts, s),
        "insights": insights.generate(db, user.id, s, sts, today),
        "history_start": six_back,
    }
    data = jsonable_encoder(data)
    cache_set(user.id, "dashboard", data, ttl=60)
    return data


@router.get("/insights")
def get_insights(user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
                 db: Session = Depends(get_db)):
    today = planning.today_for(s)
    sts = planning.safe_to_spend(db, user.id, s, today)
    return {"insights": insights.generate(db, user.id, s, sts, today), "alerts": insights.alerts_from(sts, s)}


@router.get("/analytics/summary")
def summary(start: date | None = None, end: date | None = None, user: User = Depends(get_current_user),
            s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    a, b = _dates(start, end, s)
    return analytics.summary(db, user.id, a, b, s.timezone)


@router.get("/analytics/report")
def report(start: date | None = None, end: date | None = None,
           granularity: str = Query("auto", pattern="^(auto|day|week|month|year)$"),
           user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
           db: Session = Depends(get_db)):
    """Everything the Reports screen needs for a date range, in one round trip."""
    a, b = _dates(start, end, s)
    tz = s.timezone
    if granularity == "auto":
        days = (b - a).days
        granularity = "day" if days <= 45 else "week" if days <= 200 else "month"
    # Budget performance: overall budget across the last 6 periods
    perf = []
    budget = planning.overall_budget(db, user.id)
    for row in analytics.monthly_social_comparison(db, user.id, s, 6):
        perf.append({"label": row["label"], "spent": row["spending"],
                     "budget": budget.amount if budget else None, "income": row["income"]})
    return {
        "start": a, "end": b, "granularity": granularity,
        "summary": analytics.summary(db, user.id, a, b, tz),
        "series": analytics.timeseries(db, user.id, a, b, tz, granularity),
        "categories": analytics.by_category(db, user.id, a, b, tz),
        "merchants": analytics.top_counterparties(db, user.id, a, b, tz, "merchant", 10),
        "people": analytics.top_counterparties(db, user.id, a, b, tz, "person", 10),
        "weekday": analytics.weekday_pattern(db, user.id, a, b, tz),
        "budget_performance": perf,
    }


@router.get("/analytics/social")
def social(start: date | None = None, end: date | None = None, user: User = Depends(get_current_user),
           s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    a, b = _dates(start, end, s)
    data = analytics.social_breakdown(db, user.id, a, b, s.timezone)
    data["monthly"] = analytics.monthly_social_comparison(db, user.id, s, 6)
    return data


@router.get("/reports/export.csv")
def report_csv(start: date | None = None, end: date | None = None, user: User = Depends(get_current_user),
               s: UserSettings = Depends(get_user_settings), db: Session = Depends(get_db)):
    a, b = _dates(start, end, s)
    return Response(analytics.report_csv(db, user.id, a, b, s.timezone), media_type="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=sentinel-report-{a}-to-{b}.csv"})


@router.post("/assistant/ask", response_model=AskOut)
def ask(body: AskIn, user: User = Depends(get_current_user), s: UserSettings = Depends(get_user_settings),
        db: Session = Depends(get_db)):
    return jsonable_encoder(assistant.answer(db, user.id, s, body.question))
