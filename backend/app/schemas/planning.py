"""Pydantic schemas for budgets, savings goals, recurring subscriptions, ML, and notifications."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class BudgetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    category_id: Optional[str] = None
    period_type: str = Field(default="monthly", pattern="^(monthly|weekly|custom)$")
    limit_amount: Decimal = Field(..., gt=Decimal("0.00"), decimal_places=2)
    rollover_enabled: bool = False
    currency: str = Field(default="INR", min_length=3, max_length=8)
    start_date: date
    end_date: date
    alert_thresholds: str = Field(default="50,75,90,100", max_length=64)


class BudgetUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    limit_amount: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"), decimal_places=2)
    rollover_enabled: Optional[bool] = None
    is_active: Optional[bool] = None
    alert_thresholds: Optional[str] = None


class BudgetStatusResponse(BaseModel):
    id: str
    name: str
    category_id: Optional[str]
    category_name: Optional[str]
    period_type: str
    limit_amount: Decimal
    rollover_enabled: bool
    rollover_amount: Decimal
    effective_limit: Decimal
    spent_amount: Decimal
    remaining_amount: Decimal
    utilization_percent: Decimal
    currency: str
    start_date: date
    end_date: date
    alert_thresholds: str
    is_active: bool
    triggered_thresholds: List[int] = Field(default_factory=list)


class SavingsGoalCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    category: str = Field(default="Emergency Fund", max_length=64)
    target_amount: Decimal = Field(..., gt=Decimal("0.00"), decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=8)
    target_date: date
    notes: Optional[str] = None


class GoalContributionCreate(BaseModel):
    account_id: Optional[str] = None
    amount: Decimal = Field(..., gt=Decimal("0.00"), decimal_places=2)
    contribution_date: Optional[date] = None
    note: Optional[str] = Field(default=None, max_length=255)


class GoalContributionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    account_id: Optional[str]
    amount: Decimal
    contribution_date: date
    note: Optional[str]
    created_at: datetime


class SavingsGoalResponse(BaseModel):
    id: str
    name: str
    category: str
    target_amount: Decimal
    current_amount: Decimal
    remaining_amount: Decimal
    progress_percent: Decimal
    estimated_monthly_contribution: Decimal
    currency: str
    target_date: date
    status: str
    notes: Optional[str]
    contributions: List[GoalContributionResponse] = Field(default_factory=list)
    disclaimer: str = "Estimated contribution is a simple linear projection, not a guaranteed investment return."


class RecurringRuleCreate(BaseModel):
    account_id: str
    category_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=120)
    merchant: Optional[str] = Field(default=None, max_length=120)
    subscription_type: str = Field(
        default="ott", pattern="^(ott|internet|mobile|rent|emi|software|insurance|other)$"
    )
    amount: Decimal = Field(..., gt=Decimal("0.00"), decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=8)
    frequency: str = Field(default="monthly", pattern="^(weekly|monthly|quarterly|annual)$")
    next_payment_date: date
    reminder_days_before: int = Field(default=3, ge=0, le=30)
    auto_record_ledger: bool = False


class RecurringRuleUpdate(BaseModel):
    amount: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"), decimal_places=2)
    frequency: Optional[str] = Field(default=None, pattern="^(weekly|monthly|quarterly|annual)$")
    next_payment_date: Optional[date] = None
    is_active: Optional[bool] = None
    auto_record_ledger: Optional[bool] = None


class RecurringRuleResponse(BaseModel):
    id: str
    account_id: str
    category_id: Optional[str]
    name: str
    merchant: Optional[str]
    subscription_type: str
    amount: Decimal
    currency: str
    frequency: str
    next_payment_date: date
    reminder_days_before: int
    is_active: bool
    auto_record_ledger: bool
    monthly_equivalent: Decimal
    annual_equivalent: Decimal
    due_soon: bool


class AnomalyReviewRequest(BaseModel):
    review_status: str = Field(..., pattern="^(reviewed|normal|flagged)$")


class AnomalyResponse(BaseModel):
    id: str
    transaction_id: str
    anomaly_score: float
    detection_method: str
    reason: str
    review_status: str
    detected_at: datetime
    reviewed_at: Optional[datetime]
    amount: Decimal
    merchant: Optional[str]
    description: str
    transaction_date: datetime
    category_name: Optional[str]
    disclaimer: str = "Flagged transactions indicate statistical deviation only and are not confirmed fraud."


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    notification_type: str
    title: str
    message: str
    is_read: bool
    created_at: datetime


class CategorizePreviewRequest(BaseModel):
    description: str = Field(..., min_length=1, max_length=500)
    merchant: Optional[str] = Field(default=None, max_length=120)


class CategorizePreviewResponse(BaseModel):
    predicted_category: str
    confidence: float
    source: str
    needs_manual_review: bool
    model_version: str


class ImportJobResponse(BaseModel):
    id: str
    account_id: str
    filename: str
    status: str
    total_rows: int
    imported_rows: int
    duplicate_rows: int
    failed_rows: int
    created_at: datetime
    errors: List[Dict[str, Any]] = Field(default_factory=list)
