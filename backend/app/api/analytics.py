"""Dashboard, financial analytics, deterministic insights, forecasting, and anomaly routes."""

from datetime import date, datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_write_access
from app.database.session import get_db
from app.models.intelligence import AnomalyRecord
from app.models.user import User
from app.schemas.planning import AnomalyResponse, AnomalyReviewRequest
from app.services.analytics_service import (
    generate_deterministic_insights,
    get_dashboard_overview,
    get_detailed_analytics,
)
from app.services.categorizer_service import categorizer_service
from app.services.ml_engine_service import detect_anomalies, generate_expense_forecast

router = APIRouter(tags=["Analytics & Intelligence"])


@router.get("/dashboard")
def dashboard_overview(
    currency: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    curr = (currency or current_user.default_currency).upper()
    return get_dashboard_overview(db, current_user.id, currency=curr, start_date=start_date, end_date=end_date)


@router.get("/analytics/expenses")
def analytics_expenses(
    currency: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    curr = (currency or current_user.default_currency).upper()
    return get_detailed_analytics(db, current_user.id, currency=curr, start_date=start_date, end_date=end_date)


@router.get("/analytics/cashflow")
def analytics_cashflow(
    currency: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    curr = (currency or current_user.default_currency).upper()
    data = get_detailed_analytics(db, current_user.id, currency=curr, start_date=start_date, end_date=end_date)
    return {
        "currency": curr,
        "monthly_cashflow": data["monthly_cashflow"],
        "financial_year_comparison": data["financial_year_comparison"],
    }


@router.get("/analytics/categories")
def analytics_categories(
    currency: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    curr = (currency or current_user.default_currency).upper()
    data = get_detailed_analytics(db, current_user.id, currency=curr, start_date=start_date, end_date=end_date)
    return {
        "currency": curr,
        "top_categories": data["top_categories"],
        "merchant_spending": data["merchant_spending"],
    }


@router.get("/insights")
def get_insights(
    currency: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    curr = (currency or current_user.default_currency).upper()
    return {"currency": curr, "insights": generate_deterministic_insights(db, current_user.id, currency=curr)}


@router.get("/forecasts")
def get_expense_forecast(
    currency: Optional[str] = None,
    horizon_months: int = Query(default=3, ge=1, le=12),
    category: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    curr = (currency or current_user.default_currency).upper()
    return generate_expense_forecast(
        db,
        current_user.id,
        currency=curr,
        horizon_months=horizon_months,
        category_name=category,
    )


def _anomaly_to_response(rec: AnomalyRecord) -> AnomalyResponse:
    tx = rec.transaction
    return AnomalyResponse(
        id=rec.id,
        transaction_id=rec.transaction_id,
        anomaly_score=rec.anomaly_score,
        detection_method=rec.detection_method,
        reason=rec.reason,
        review_status=rec.review_status,
        detected_at=rec.detected_at,
        reviewed_at=rec.reviewed_at,
        amount=tx.amount,
        merchant=tx.merchant,
        description=tx.description,
        transaction_date=tx.transaction_date,
        category_name=tx.category.name if tx and tx.category else None,
    )


@router.get("/anomalies", response_model=List[AnomalyResponse])
def list_anomalies(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(AnomalyRecord)
        .options(joinedload(AnomalyRecord.transaction))
        .filter(AnomalyRecord.user_id == current_user.id)
        .order_by(AnomalyRecord.detected_at.desc())
        .all()
    )
    return [_anomaly_to_response(r) for r in rows]


@router.post("/anomalies/scan", response_model=List[AnomalyResponse])
def scan_anomalies(
    currency: Optional[str] = None,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    curr = (currency or current_user.default_currency).upper()
    rows = detect_anomalies(db, current_user.id, currency=curr)
    return [_anomaly_to_response(r) for r in rows]


@router.patch("/anomalies/{anomaly_id}/review", response_model=AnomalyResponse)
def review_anomaly(
    anomaly_id: str,
    payload: AnomalyReviewRequest,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(AnomalyRecord)
        .options(joinedload(AnomalyRecord.transaction))
        .filter(AnomalyRecord.id == anomaly_id, AnomalyRecord.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Anomaly record not found")
    rec.review_status = payload.review_status
    rec.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(rec)
    return _anomaly_to_response(rec)


@router.get("/ml/categorizer-metrics")
def get_categorizer_metrics(current_user: User = Depends(get_current_user)):
    return categorizer_service.get_metrics()
