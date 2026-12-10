"""Budgets, savings goals, and recurring subscription routes."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_write_access
from app.core.cache import cache
from app.database.session import get_db
from app.models.finance import Account, TransactionCategory
from app.models.planning import Budget, BudgetAlert, GoalContribution, RecurringRule, SavingsGoal
from app.models.user import User
from app.schemas.planning import (
    BudgetCreate,
    BudgetStatusResponse,
    BudgetUpdate,
    GoalContributionCreate,
    GoalContributionResponse,
    RecurringRuleCreate,
    RecurringRuleResponse,
    RecurringRuleUpdate,
    SavingsGoalCreate,
    SavingsGoalResponse,
)
from app.services.finance_service import (
    calculate_budget_spent,
    create_notification_once,
    evaluate_budget_alerts,
    process_due_recurring_rules,
    quantize_money,
)

router = APIRouter(tags=["Planning"])


def _budget_to_status(db: Session, b: Budget) -> BudgetStatusResponse:
    spent = calculate_budget_spent(db, b)
    rollover = Decimal(b.rollover_amount) if b.rollover_enabled else Decimal("0.00")
    eff_limit = quantize_money(Decimal(b.limit_amount) + rollover)
    remaining = quantize_money(eff_limit - spent)
    util = quantize_money((spent / eff_limit) * Decimal("100")) if eff_limit > 0 else Decimal("0.00")
    period_key = f"{b.start_date.isoformat()}_{b.end_date.isoformat()}"
    alerts = (
        db.query(BudgetAlert.threshold_percent)
        .filter(BudgetAlert.budget_id == b.id, BudgetAlert.period_key == period_key)
        .order_by(BudgetAlert.threshold_percent.asc())
        .all()
    )
    return BudgetStatusResponse(
        id=b.id,
        name=b.name,
        category_id=b.category_id,
        category_name=b.category.name if b.category else "All Categories",
        period_type=b.period_type,
        limit_amount=b.limit_amount,
        rollover_enabled=b.rollover_enabled,
        rollover_amount=b.rollover_amount,
        effective_limit=eff_limit,
        spent_amount=spent,
        remaining_amount=remaining,
        utilization_percent=util,
        currency=b.currency,
        start_date=b.start_date,
        end_date=b.end_date,
        alert_thresholds=b.alert_thresholds,
        is_active=b.is_active,
        triggered_thresholds=[a[0] for a in alerts],
    )


@router.get("/budgets", response_model=List[BudgetStatusResponse])
def list_budgets(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    budgets = db.query(Budget).filter(Budget.user_id == current_user.id).order_by(Budget.start_date.desc()).all()
    return [_budget_to_status(db, b) for b in budgets]


@router.post("/budgets", response_model=BudgetStatusResponse, status_code=status.HTTP_201_CREATED)
def create_budget(
    payload: BudgetCreate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="end_date must be after start_date")
    if payload.category_id:
        cat = (
            db.query(TransactionCategory)
            .filter(
                TransactionCategory.id == payload.category_id,
                (TransactionCategory.is_system.is_(True)) | (TransactionCategory.user_id == current_user.id),
            )
            .first()
        )
        if not cat:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")

    rollover_amt = Decimal("0.00")
    if payload.rollover_enabled:
        prev = (
            db.query(Budget)
            .filter(
                Budget.user_id == current_user.id,
                Budget.category_id == payload.category_id,
                Budget.end_date < payload.start_date,
            )
            .order_by(Budget.end_date.desc())
            .first()
        )
        if prev:
            prev_spent = calculate_budget_spent(db, prev)
            leftover = Decimal(prev.limit_amount) - prev_spent
            if leftover > 0:
                rollover_amt = quantize_money(leftover)

    budget = Budget(
        user_id=current_user.id,
        name=payload.name.strip(),
        category_id=payload.category_id,
        period_type=payload.period_type,
        limit_amount=quantize_money(payload.limit_amount),
        rollover_enabled=payload.rollover_enabled,
        rollover_amount=rollover_amt,
        currency=payload.currency.upper(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        alert_thresholds=payload.alert_thresholds,
    )
    db.add(budget)
    db.flush()
    evaluate_budget_alerts(db, current_user.id, payload.start_date)
    db.commit()
    db.refresh(budget)
    cache.invalidate_prefix(f"dash:{current_user.id}:")
    return _budget_to_status(db, budget)


@router.patch("/budgets/{budget_id}", response_model=BudgetStatusResponse)
def update_budget(
    budget_id: str,
    payload: BudgetUpdate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    budget = db.query(Budget).filter(Budget.id == budget_id, Budget.user_id == current_user.id).first()
    if not budget:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(budget, k, quantize_money(v) if k == "limit_amount" else v)
    db.commit()
    db.refresh(budget)
    cache.invalidate_prefix(f"dash:{current_user.id}:")
    return _budget_to_status(db, budget)


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(
    budget_id: str,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    budget = db.query(Budget).filter(Budget.id == budget_id, Budget.user_id == current_user.id).first()
    if not budget:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")
    db.delete(budget)
    db.commit()
    cache.invalidate_prefix(f"dash:{current_user.id}:")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _goal_to_response(goal: SavingsGoal) -> SavingsGoalResponse:
    target = Decimal(goal.target_amount)
    current = Decimal(goal.current_amount)
    remaining = max(Decimal("0.00"), quantize_money(target - current))
    progress = min(Decimal("100.00"), quantize_money((current / target) * Decimal("100"))) if target > 0 else Decimal("0.00")

    today = datetime.now(timezone.utc).date()
    days_left = max(1, (goal.target_date - today).days)
    months_left = max(Decimal("1.0"), Decimal(str(days_left / 30.4375)))
    est_monthly = quantize_money(remaining / months_left) if remaining > 0 else Decimal("0.00")

    return SavingsGoalResponse(
        id=goal.id,
        name=goal.name,
        category=goal.category,
        target_amount=goal.target_amount,
        current_amount=goal.current_amount,
        remaining_amount=remaining,
        progress_percent=progress,
        estimated_monthly_contribution=est_monthly,
        currency=goal.currency,
        target_date=goal.target_date,
        status=goal.status,
        notes=goal.notes,
        contributions=[GoalContributionResponse.model_validate(c) for c in goal.contributions],
    )


@router.get("/goals", response_model=List[SavingsGoalResponse])
def list_goals(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == current_user.id).order_by(SavingsGoal.target_date.asc()).all()
    return [_goal_to_response(g) for g in goals]


@router.post("/goals", response_model=SavingsGoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: SavingsGoalCreate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    goal = SavingsGoal(
        user_id=current_user.id,
        name=payload.name.strip(),
        category=payload.category.strip(),
        target_amount=quantize_money(payload.target_amount),
        currency=payload.currency.upper(),
        target_date=payload.target_date,
        notes=payload.notes,
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return _goal_to_response(goal)


@router.post("/goals/{goal_id}/contributions", response_model=SavingsGoalResponse)
def add_goal_contribution(
    goal_id: str,
    payload: GoalContributionCreate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    goal = db.query(SavingsGoal).filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id).first()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Savings goal not found")
    if payload.account_id:
        acc = db.query(Account).filter(Account.id == payload.account_id, Account.user_id == current_user.id).first()
        if not acc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source account not found")

    amt = quantize_money(payload.amount)
    contrib = GoalContribution(
        goal_id=goal.id,
        user_id=current_user.id,
        account_id=payload.account_id,
        amount=amt,
        contribution_date=payload.contribution_date or datetime.now(timezone.utc).date(),
        note=payload.note,
    )
    db.add(contrib)
    goal.current_amount = quantize_money(Decimal(goal.current_amount) + amt)
    if goal.current_amount >= goal.target_amount:
        goal.status = "completed"
        create_notification_once(
            db,
            user_id=current_user.id,
            notification_type="goal_achieved",
            title=f"Savings Goal Reached: {goal.name}",
            message=f"You have reached your target of {goal.target_amount} {goal.currency} for '{goal.name}'.",
            dedup_key=f"goal-done:{goal.id}",
        )
    db.commit()
    db.refresh(goal)
    return _goal_to_response(goal)


@router.delete("/goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(
    goal_id: str,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    goal = db.query(SavingsGoal).filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id).first()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Savings goal not found")
    db.delete(goal)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _rule_to_response(rule: RecurringRule) -> RecurringRuleResponse:
    amt = Decimal(rule.amount)
    if rule.frequency == "weekly":
        monthly = quantize_money(amt * Decimal("4.3333"))
        annual = quantize_money(amt * Decimal("52"))
    elif rule.frequency == "monthly":
        monthly = amt
        annual = quantize_money(amt * Decimal("12"))
    elif rule.frequency == "quarterly":
        monthly = quantize_money(amt / Decimal("3"))
        annual = quantize_money(amt * Decimal("4"))
    else:
        monthly = quantize_money(amt / Decimal("12"))
        annual = amt

    today = datetime.now(timezone.utc).date()
    due_soon = rule.is_active and (rule.next_payment_date - today) <= timedelta(days=rule.reminder_days_before)

    return RecurringRuleResponse(
        id=rule.id,
        account_id=rule.account_id,
        category_id=rule.category_id,
        name=rule.name,
        merchant=rule.merchant,
        subscription_type=rule.subscription_type,
        amount=rule.amount,
        currency=rule.currency,
        frequency=rule.frequency,
        next_payment_date=rule.next_payment_date,
        reminder_days_before=rule.reminder_days_before,
        is_active=rule.is_active,
        auto_record_ledger=rule.auto_record_ledger,
        monthly_equivalent=monthly,
        annual_equivalent=annual,
        due_soon=due_soon,
    )


@router.get("/subscriptions", response_model=List[RecurringRuleResponse])
def list_subscriptions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rules = (
        db.query(RecurringRule)
        .filter(RecurringRule.user_id == current_user.id)
        .order_by(RecurringRule.next_payment_date.asc())
        .all()
    )
    return [_rule_to_response(r) for r in rules]


@router.post("/subscriptions", response_model=RecurringRuleResponse, status_code=status.HTTP_201_CREATED)
def create_subscription(
    payload: RecurringRuleCreate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    acc = db.query(Account).filter(Account.id == payload.account_id, Account.user_id == current_user.id).first()
    if not acc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    dup = (
        db.query(RecurringRule)
        .filter(
            RecurringRule.user_id == current_user.id,
            RecurringRule.name == payload.name.strip(),
            RecurringRule.amount == quantize_money(payload.amount),
            RecurringRule.frequency == payload.frequency,
            RecurringRule.is_active.is_(True),
        )
        .first()
    )
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Matching active subscription already exists")

    rule = RecurringRule(
        user_id=current_user.id,
        account_id=acc.id,
        category_id=payload.category_id,
        name=payload.name.strip(),
        merchant=payload.merchant.strip() if payload.merchant else payload.name.strip(),
        subscription_type=payload.subscription_type,
        amount=quantize_money(payload.amount),
        currency=payload.currency.upper(),
        frequency=payload.frequency,
        next_payment_date=payload.next_payment_date,
        reminder_days_before=payload.reminder_days_before,
        auto_record_ledger=payload.auto_record_ledger,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return _rule_to_response(rule)


@router.patch("/subscriptions/{rule_id}", response_model=RecurringRuleResponse)
def update_subscription(
    rule_id: str,
    payload: RecurringRuleUpdate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    rule = db.query(RecurringRule).filter(RecurringRule.id == rule_id, RecurringRule.user_id == current_user.id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription rule not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(rule, k, quantize_money(v) if k == "amount" else v)
    db.commit()
    db.refresh(rule)
    return _rule_to_response(rule)


@router.post("/subscriptions/process-due")
def run_recurring_processor(
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    count = process_due_recurring_rules(db, user_id=current_user.id)
    return {"processed_occurrences": count}


@router.delete("/subscriptions/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subscription(
    rule_id: str,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    rule = db.query(RecurringRule).filter(RecurringRule.id == rule_id, RecurringRule.user_id == current_user.id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription rule not found")
    db.delete(rule)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
