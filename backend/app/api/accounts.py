"""Financial accounts, reconciliation, statement export, and atomic transfers."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_write_access
from app.core.cache import cache
from app.database.session import get_db
from app.models.finance import Account, Transaction
from app.models.user import User
from app.schemas.finance import (
    AccountCreate,
    AccountReconcileRequest,
    AccountResponse,
    AccountUpdate,
    TransactionResponse,
    TransferCreate,
)
from app.services.audit_service import record_audit
from app.services.finance_service import (
    create_ledger_transaction,
    execute_atomic_transfer,
    quantize_money,
    recompute_account_balance,
)
from app.services.import_export_service import export_transactions_csv

router = APIRouter(prefix="/accounts", tags=["Accounts"])


@router.get("", response_model=List[AccountResponse])
def list_accounts(
    include_archived: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Account).filter(Account.user_id == current_user.id)
    if not include_archived:
        q = q.filter(Account.is_archived.is_(False))
    return q.order_by(Account.created_at.desc()).all()


@router.post("", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    request: Request,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    opening = quantize_money(payload.opening_balance)
    account = Account(
        user_id=current_user.id,
        name=payload.name.strip(),
        account_type=payload.account_type,
        currency=payload.currency.upper(),
        institution=payload.institution.strip() if payload.institution else None,
        opening_balance=opening,
        current_balance=opening,
    )
    db.add(account)
    db.flush()
    record_audit(
        db,
        user_id=current_user.id,
        actor_role=current_user.role,
        action="account_created",
        resource_type="account",
        resource_id=account.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(account)
    cache.invalidate_prefix(f"dash:{current_user.id}:")
    return account


@router.patch("/{account_id}", response_model=AccountResponse)
def update_account(
    account_id: str,
    payload: AccountUpdate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    account = db.query(Account).filter(Account.id == account_id, Account.user_id == current_user.id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    if payload.name is not None:
        account.name = payload.name.strip()
    if payload.institution is not None:
        account.institution = payload.institution.strip()
    if payload.is_archived is not None:
        account.is_archived = payload.is_archived
    db.commit()
    db.refresh(account)
    cache.invalidate_prefix(f"dash:{current_user.id}:")
    return account


@router.post("/{account_id}/reconcile", response_model=AccountResponse)
def reconcile_account(
    account_id: str,
    payload: AccountReconcileRequest,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    account = db.query(Account).filter(Account.id == account_id, Account.user_id == current_user.id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    recompute_account_balance(db, account)
    target = quantize_money(payload.actual_balance)
    diff = quantize_money(target - Decimal(account.current_balance))

    if diff != Decimal("0.00"):
        tx_type = "income" if diff > 0 else "expense"
        create_ledger_transaction(
            db,
            user_id=current_user.id,
            account_id=account.id,
            amount=abs(diff),
            transaction_type=tx_type,
            description=payload.note or "Balance reconciliation adjustment",
            merchant="Reconciliation",
            transaction_date=datetime.now(timezone.utc),
            payment_method="adjustment",
            auto_categorize=False,
        )
    account.last_reconciled_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(account)
    cache.invalidate_prefix(f"dash:{current_user.id}:")
    return account


@router.get("/{account_id}/statement")
def export_account_statement(
    account_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = db.query(Account).filter(Account.id == account_id, Account.user_id == current_user.id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    txs = (
        db.query(Transaction)
        .filter(Transaction.account_id == account.id, Transaction.user_id == current_user.id)
        .order_by(Transaction.transaction_date.desc())
        .all()
    )
    csv_text = export_transactions_csv(txs)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="statement_{account.id[:8]}.csv"'},
    )


@router.post("/transfers", response_model=List[TransactionResponse], status_code=status.HTTP_201_CREATED)
def transfer_between_accounts(
    payload: TransferCreate,
    request: Request,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    out_tx, in_tx = execute_atomic_transfer(
        db,
        user_id=current_user.id,
        from_account_id=payload.from_account_id,
        to_account_id=payload.to_account_id,
        amount=payload.amount,
        description=payload.description,
        transaction_date=payload.transaction_date,
    )
    record_audit(
        db,
        user_id=current_user.id,
        actor_role=current_user.role,
        action="account_transfer",
        resource_type="transfer",
        resource_id=out_tx.transfer_group_id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return [
        TransactionResponse(
            **{
                **TransactionResponse.model_validate(t).model_dump(),
                "account_name": t.account.name if t.account else None,
                "category_name": None,
            }
        )
        for t in (out_tx, in_tx)
    ]
