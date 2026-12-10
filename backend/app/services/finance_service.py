"""Core financial ledger, atomic transfers, budget tracking, and goal services."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import threading
from typing import Iterable, List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.models.finance import Account, Tag, Transaction, TransactionCategory
from app.models.intelligence import Notification
from app.models.planning import (
    Budget,
    BudgetAlert,
    GoalContribution,
    RecurringOccurrence,
    RecurringRule,
    SavingsGoal,
)
from app.services.categorizer_service import categorizer_service


TWO_PLACES = Decimal("0.01")
_ACCOUNT_LOCKS_GUARD = threading.Lock()
_ACCOUNT_LOCKS: dict[str, threading.Lock] = {}


def _get_account_lock(account_id: str) -> threading.Lock:
    with _ACCOUNT_LOCKS_GUARD:
        lock = _ACCOUNT_LOCKS.get(account_id)
        if lock is None:
            lock = threading.Lock()
            _ACCOUNT_LOCKS[account_id] = lock
        return lock


def quantize_money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def compute_tx_fingerprint(
    user_id: str,
    account_id: str,
    tx_date: datetime,
    amount: Decimal,
    tx_type: str,
    description: str,
) -> str:
    norm = f"{user_id}|{account_id}|{tx_date.date().isoformat()}|{quantize_money(amount)}|{tx_type}|{description.strip().lower()}"
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def recompute_account_balance(db: Session, account: Account) -> Decimal:
    """Recompute account balance strictly from opening_balance + ledger entries."""
    rows = (
        db.query(Transaction.transaction_type, func.coalesce(func.sum(Transaction.amount), 0))
        .filter(Transaction.account_id == account.id)
        .group_by(Transaction.transaction_type)
        .all()
    )
    balance = Decimal(account.opening_balance)
    for tx_type, total in rows:
        amt = Decimal(str(total))
        if tx_type in ("income", "transfer_in"):
            balance += amt
        elif tx_type in ("expense", "transfer_out"):
            balance -= amt
    account.current_balance = quantize_money(balance)
    return account.current_balance


def _resolve_category(
    db: Session,
    user_id: str,
    category_id: Optional[str],
    tx_type: str,
    description: str,
    merchant: Optional[str],
    auto_categorize: bool,
) -> tuple[Optional[str], Optional[str], Optional[float], bool]:
    if category_id:
        cat = (
            db.query(TransactionCategory)
            .filter(
                TransactionCategory.id == category_id,
                (TransactionCategory.user_id == user_id) | (TransactionCategory.is_system.is_(True)),
            )
            .first()
        )
        if not cat:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
        return cat.id, cat.name, None, False

    if tx_type == "income":
        salary_cat = (
            db.query(TransactionCategory)
            .filter(TransactionCategory.name == "Salary", TransactionCategory.is_system.is_(True))
            .first()
        )
        if "salary" in description.lower() or "payroll" in description.lower() or "stipend" in description.lower():
            if salary_cat:
                return salary_cat.id, salary_cat.name, 0.95, False

    if auto_categorize:
        pred = categorizer_service.predict(description, merchant)
        cat = (
            db.query(TransactionCategory)
            .filter(
                TransactionCategory.name == pred["predicted_category"],
                (TransactionCategory.user_id == user_id) | (TransactionCategory.is_system.is_(True)),
            )
            .first()
        )
        return (
            cat.id if cat else None,
            pred["predicted_category"],
            float(pred["confidence"]),
            bool(pred["needs_manual_review"]),
        )
    return None, None, None, False


def _sync_tags(db: Session, user_id: str, tag_names: Iterable[str]) -> List[Tag]:
    cleaned = sorted({t.strip().lower() for t in tag_names if t and t.strip()})[:10]
    if not cleaned:
        return []
    existing = db.query(Tag).filter(Tag.user_id == user_id, Tag.name.in_(cleaned)).all()
    by_name = {t.name: t for t in existing}
    tags: List[Tag] = []
    for name in cleaned:
        tag = by_name.get(name)
        if not tag:
            tag = Tag(user_id=user_id, name=name)
            db.add(tag)
            db.flush()
        tags.append(tag)
    return tags


def create_notification_once(
    db: Session,
    user_id: str,
    notification_type: str,
    title: str,
    message: str,
    dedup_key: Optional[str] = None,
) -> Optional[Notification]:
    if dedup_key:
        existing = db.query(Notification).filter(Notification.dedup_key == dedup_key).first()
        if existing:
            return None
    notif = Notification(
        user_id=user_id,
        notification_type=notification_type,
        title=title,
        message=message,
        dedup_key=dedup_key,
    )
    db.add(notif)
    return notif


def evaluate_budget_alerts(db: Session, user_id: str, tx_date: date) -> None:
    """Evaluate active budgets overlapping tx_date and create idempotent threshold alerts."""
    budgets = (
        db.query(Budget)
        .filter(
            Budget.user_id == user_id,
            Budget.is_active.is_(True),
            Budget.start_date <= tx_date,
            Budget.end_date >= tx_date,
        )
        .all()
    )
    for b in budgets:
        spent = calculate_budget_spent(db, b)
        eff_limit = Decimal(b.limit_amount) + (Decimal(b.rollover_amount) if b.rollover_enabled else Decimal("0.00"))
        if eff_limit <= 0:
            continue
        util = quantize_money((spent / eff_limit) * Decimal("100"))
        period_key = f"{b.start_date.isoformat()}_{b.end_date.isoformat()}"
        thresholds = []
        for raw in b.alert_thresholds.split(","):
            raw = raw.strip()
            if raw.isdigit():
                thresholds.append(int(raw))
        for thr in sorted(set(thresholds)):
            if util >= Decimal(thr):
                exists = (
                    db.query(BudgetAlert)
                    .filter(
                        BudgetAlert.budget_id == b.id,
                        BudgetAlert.threshold_percent == thr,
                        BudgetAlert.period_key == period_key,
                    )
                    .first()
                )
                if not exists:
                    db.add(
                        BudgetAlert(
                            budget_id=b.id,
                            user_id=user_id,
                            threshold_percent=thr,
                            period_key=period_key,
                            utilization_percent=util,
                        )
                    )
                    create_notification_once(
                        db,
                        user_id=user_id,
                        notification_type="budget_alert",
                        title=f"Budget Alert: {b.name} ({thr}%)",
                        message=f"Your budget '{b.name}' has reached {util}% utilization ({spent} {b.currency} of {eff_limit} {b.currency}).",
                        dedup_key=f"budget:{b.id}:{period_key}:{thr}",
                    )


def calculate_budget_spent(db: Session, budget: Budget) -> Decimal:
    start_dt = datetime.combine(budget.start_date, datetime.min.time(), tzinfo=timezone.utc)
    end_dt = datetime.combine(budget.end_date, datetime.max.time(), tzinfo=timezone.utc)
    q = db.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == budget.user_id,
        Transaction.transaction_type == "expense",
        Transaction.currency == budget.currency,
        Transaction.is_reversed.is_(False),
        Transaction.transaction_date >= start_dt,
        Transaction.transaction_date <= end_dt,
    )
    if budget.category_id:
        q = q.filter(Transaction.category_id == budget.category_id)
    val = q.scalar() or 0
    return quantize_money(Decimal(str(val)))


def create_ledger_transaction(
    db: Session,
    *,
    user_id: str,
    account_id: str,
    amount: Decimal,
    transaction_type: str,
    description: str,
    transaction_date: datetime,
    merchant: Optional[str] = None,
    category_id: Optional[str] = None,
    payment_method: str = "upi",
    tags: Optional[List[str]] = None,
    notes: Optional[str] = None,
    auto_categorize: bool = True,
    import_job_id: Optional[str] = None,
    allow_duplicate: bool = True,
    commit: bool = False,
) -> tuple[Transaction, bool]:
    """Create a transaction, update account balance atomically, and check budget thresholds."""
    with _get_account_lock(account_id):
        account = (
            db.query(Account)
            .filter(Account.id == account_id, Account.user_id == user_id)
            .with_for_update()
            .first()
        )
        if not account:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
        if account.is_archived:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot post to an archived account")

        tx_dt = transaction_date if transaction_date.tzinfo else transaction_date.replace(tzinfo=timezone.utc)
        amt = quantize_money(amount)
        fp = compute_tx_fingerprint(user_id, account_id, tx_dt, amt, transaction_type, description)

        is_dup = (
            db.query(Transaction)
            .filter(Transaction.user_id == user_id, Transaction.fingerprint == fp)
            .first()
            is not None
        )
        if is_dup and not allow_duplicate:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate transaction detected")

        cat_id, pred_name, pred_conf, needs_review = _resolve_category(
            db, user_id, category_id, transaction_type, description, merchant, auto_categorize
        )
        tag_objs = _sync_tags(db, user_id, tags or [])

        tx = Transaction(
            user_id=user_id,
            account_id=account.id,
            category_id=cat_id,
            amount=amt,
            transaction_type=transaction_type,
            currency=account.currency,
            merchant=merchant,
            description=description.strip(),
            transaction_date=tx_dt,
            payment_method=payment_method,
            predicted_category_name=pred_name,
            prediction_confidence=pred_conf,
            needs_manual_review=needs_review,
            fingerprint=fp,
            import_job_id=import_job_id,
            notes=notes,
            tags=tag_objs,
        )
        db.add(tx)
        db.flush()

        # Ledger is the single source of truth; recompute under lock
        recompute_account_balance(db, account)

        if transaction_type == "expense":
            evaluate_budget_alerts(db, user_id, tx_dt.date())

        if commit:
            db.commit()

        cache.invalidate_prefix(f"dash:{user_id}:")
        return tx, is_dup


def execute_atomic_transfer(
    db: Session,
    *,
    user_id: str,
    from_account_id: str,
    to_account_id: str,
    amount: Decimal,
    description: str,
    transaction_date: Optional[datetime] = None,
) -> tuple[Transaction, Transaction]:
    """Execute an atomic transfer between two same-currency accounts owned by the user."""
    if from_account_id == to_account_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source and destination accounts must differ")

    # Consistent lock ordering prevents deadlocks under concurrent transfers
    ordered_ids = sorted([from_account_id, to_account_id])
    locked = (
        db.query(Account)
        .filter(Account.user_id == user_id, Account.id.in_(ordered_ids))
        .order_by(Account.id)
        .with_for_update()
        .all()
    )
    by_id = {a.id: a for a in locked}
    src = by_id.get(from_account_id)
    dst = by_id.get(to_account_id)

    if not src or not dst:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or both accounts not found")
    if src.is_archived or dst.is_archived:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot transfer involving archived account")
    if src.currency != dst.currency:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Currency mismatch ({src.currency} vs {dst.currency}); direct cross-currency transfer requires explicit conversion",
        )

    amt = quantize_money(amount)
    tx_dt = transaction_date or datetime.now(timezone.utc)
    if tx_dt.tzinfo is None:
        tx_dt = tx_dt.replace(tzinfo=timezone.utc)

    group_id = str(uuid.uuid4())
    out_tx = Transaction(
        user_id=user_id,
        account_id=src.id,
        amount=amt,
        transaction_type="transfer_out",
        currency=src.currency,
        merchant=dst.name,
        description=f"{description} (to {dst.name})",
        transaction_date=tx_dt,
        payment_method="internal_transfer",
        transfer_group_id=group_id,
    )
    in_tx = Transaction(
        user_id=user_id,
        account_id=dst.id,
        amount=amt,
        transaction_type="transfer_in",
        currency=dst.currency,
        merchant=src.name,
        description=f"{description} (from {src.name})",
        transaction_date=tx_dt,
        payment_method="internal_transfer",
        transfer_group_id=group_id,
    )
    db.add_all([out_tx, in_tx])
    src.current_balance = quantize_money(Decimal(src.current_balance) - amt)
    dst.current_balance = quantize_money(Decimal(dst.current_balance) + amt)
    db.commit()
    db.refresh(out_tx)
    db.refresh(in_tx)
    cache.invalidate_prefix(f"dash:{user_id}:")
    return out_tx, in_tx


def advance_recurring_date(current_date: date, frequency: str) -> date:
    if frequency == "weekly":
        return current_date + timedelta(days=7)
    if frequency == "monthly":
        month = current_date.month + 1
        year = current_date.year + (1 if month > 12 else 0)
        month = 1 if month > 12 else month
        day = min(current_date.day, [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
        return date(year, month, day)
    if frequency == "quarterly":
        d = current_date
        for _ in range(3):
            d = advance_recurring_date(d, "monthly")
        return d
    if frequency == "annual":
        try:
            return date(current_date.year + 1, current_date.month, current_date.day)
        except ValueError:
            return date(current_date.year + 1, current_date.month, 28)
    return current_date + timedelta(days=30)


def process_due_recurring_rules(db: Session, user_id: Optional[str] = None, as_of: Optional[date] = None) -> int:
    """Idempotently process due recurring subscriptions and generate reminders/ledger entries."""
    today = as_of or datetime.now(timezone.utc).date()
    q = db.query(RecurringRule).filter(RecurringRule.is_active.is_(True))
    if user_id:
        q = q.filter(RecurringRule.user_id == user_id)
    rules = q.all()
    processed_count = 0

    for rule in rules:
        # Reminder check
        days_until = (rule.next_payment_date - today).days
        if 0 <= days_until <= rule.reminder_days_before:
            create_notification_once(
                db,
                user_id=rule.user_id,
                notification_type="recurring_reminder",
                title=f"Upcoming Payment: {rule.name}",
                message=f"{rule.name} ({rule.amount} {rule.currency}) is due on {rule.next_payment_date.isoformat()}.",
                dedup_key=f"rec-rem:{rule.id}:{rule.next_payment_date.isoformat()}",
            )

        # Idempotent execution for due dates
        while rule.next_payment_date <= today:
            sched = rule.next_payment_date
            exists = (
                db.query(RecurringOccurrence)
                .filter(and_(RecurringOccurrence.rule_id == rule.id, RecurringOccurrence.scheduled_date == sched))
                .first()
            )
            if not exists:
                tx_id = None
                if rule.auto_record_ledger:
                    tx, _ = create_ledger_transaction(
                        db,
                        user_id=rule.user_id,
                        account_id=rule.account_id,
                        amount=Decimal(rule.amount),
                        transaction_type="expense",
                        description=f"Recurring: {rule.name}",
                        merchant=rule.merchant or rule.name,
                        category_id=rule.category_id,
                        transaction_date=datetime.combine(sched, datetime.min.time(), tzinfo=timezone.utc),
                        payment_method="auto_debit",
                        auto_categorize=False,
                    )
                    tx_id = tx.id
                db.add(
                    RecurringOccurrence(
                        rule_id=rule.id,
                        user_id=rule.user_id,
                        scheduled_date=sched,
                        transaction_id=tx_id,
                        status="processed",
                    )
                )
                processed_count += 1
            rule.next_payment_date = advance_recurring_date(sched, rule.frequency)

    db.commit()
    return processed_count
