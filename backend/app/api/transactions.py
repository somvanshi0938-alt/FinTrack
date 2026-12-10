"""Transactions, categories, ML categorization preview/feedback, bulk updates, and CSV export."""

from datetime import date, datetime, timezone
from decimal import Decimal
import math
from pathlib import Path
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_client_ip, get_current_user, require_write_access
from app.core.cache import cache
from app.core.config import get_settings
from app.database.session import get_db
from app.models.finance import Account, Tag, Transaction, TransactionCategory
from app.models.intelligence import CategorizationFeedback
from app.models.user import User
from app.schemas.finance import (
    BulkCategorizeRequest,
    CategoryCreate,
    CategoryResponse,
    PaginatedTransactionsResponse,
    TransactionCreate,
    TransactionResponse,
    TransactionUpdate,
)
from app.schemas.planning import CategorizePreviewRequest, CategorizePreviewResponse
from app.services.categorizer_service import categorizer_service
from app.services.finance_service import (
    create_ledger_transaction,
    quantize_money,
    recompute_account_balance,
)
from app.services.import_export_service import export_transactions_csv

router = APIRouter(prefix="/transactions", tags=["Transactions"])


def _to_tx_response(tx: Transaction) -> TransactionResponse:
    return TransactionResponse(
        id=tx.id,
        account_id=tx.account_id,
        account_name=tx.account.name if tx.account else None,
        category_id=tx.category_id,
        category_name=tx.category.name if tx.category else None,
        amount=tx.amount,
        transaction_type=tx.transaction_type,
        currency=tx.currency,
        merchant=tx.merchant,
        description=tx.description,
        transaction_date=tx.transaction_date,
        payment_method=tx.payment_method,
        receipt_filename=tx.receipt_filename,
        transfer_group_id=tx.transfer_group_id,
        is_reversed=tx.is_reversed,
        predicted_category_name=tx.predicted_category_name,
        prediction_confidence=tx.prediction_confidence,
        needs_manual_review=tx.needs_manual_review,
        notes=tx.notes,
        tags=[{"id": t.id, "name": t.name} for t in tx.tags],
        created_at=tx.created_at,
    )


@router.get("/categories", response_model=List[CategoryResponse])
def list_categories(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(TransactionCategory)
        .filter((TransactionCategory.is_system.is_(True)) | (TransactionCategory.user_id == current_user.id))
        .order_by(TransactionCategory.is_system.desc(), TransactionCategory.name.asc())
        .all()
    )


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    exists = (
        db.query(TransactionCategory)
        .filter(
            TransactionCategory.user_id == current_user.id,
            TransactionCategory.name == payload.name.strip(),
            TransactionCategory.kind == payload.kind,
        )
        .first()
    )
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Custom category already exists")
    cat = TransactionCategory(
        user_id=current_user.id,
        name=payload.name.strip(),
        kind=payload.kind,
        color=payload.color,
        is_system=False,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.post("/categorize-preview", response_model=CategorizePreviewResponse)
def preview_categorization(
    payload: CategorizePreviewRequest,
    current_user: User = Depends(get_current_user),
):
    result = categorizer_service.predict(payload.description, payload.merchant)
    return CategorizePreviewResponse(**result)


@router.get("", response_model=PaginatedTransactionsResponse)
def list_transactions(
    search: Optional[str] = None,
    account_id: Optional[str] = None,
    category_id: Optional[str] = None,
    transaction_type: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    min_amount: Optional[Decimal] = None,
    max_amount: Optional[Decimal] = None,
    needs_review: Optional[bool] = None,
    sort_by: str = Query(default="transaction_date", pattern="^(transaction_date|amount|created_at)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Transaction)
        .options(joinedload(Transaction.account), joinedload(Transaction.category), joinedload(Transaction.tags))
        .filter(Transaction.user_id == current_user.id)
    )
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Transaction.description.ilike(term), Transaction.merchant.ilike(term), Transaction.notes.ilike(term)))
    if account_id:
        q = q.filter(Transaction.account_id == account_id)
    if category_id:
        q = q.filter(Transaction.category_id == category_id)
    if transaction_type:
        q = q.filter(Transaction.transaction_type == transaction_type)
    if start_date:
        q = q.filter(Transaction.transaction_date >= datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc))
    if end_date:
        q = q.filter(Transaction.transaction_date <= datetime.combine(end_date, datetime.max.time(), tzinfo=timezone.utc))
    if min_amount is not None:
        q = q.filter(Transaction.amount >= min_amount)
    if max_amount is not None:
        q = q.filter(Transaction.amount <= max_amount)
    if needs_review is not None:
        q = q.filter(Transaction.needs_manual_review.is_(needs_review))

    total = q.count()
    sort_col = getattr(Transaction, sort_by)
    q = q.order_by(desc(sort_col) if sort_order == "desc" else asc(sort_col))
    rows = q.offset((page - 1) * page_size).limit(page_size).all()

    return PaginatedTransactionsResponse(
        items=[_to_tx_response(t) for t in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/export")
def export_csv(
    search: Optional[str] = None,
    account_id: Optional[str] = None,
    category_id: Optional[str] = None,
    transaction_type: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Transaction)
        .options(joinedload(Transaction.account), joinedload(Transaction.category), joinedload(Transaction.tags))
        .filter(Transaction.user_id == current_user.id)
    )
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Transaction.description.ilike(term), Transaction.merchant.ilike(term)))
    if account_id:
        q = q.filter(Transaction.account_id == account_id)
    if category_id:
        q = q.filter(Transaction.category_id == category_id)
    if transaction_type:
        q = q.filter(Transaction.transaction_type == transaction_type)
    if start_date:
        q = q.filter(Transaction.transaction_date >= datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc))
    if end_date:
        q = q.filter(Transaction.transaction_date <= datetime.combine(end_date, datetime.max.time(), tzinfo=timezone.utc))

    txs = q.order_by(Transaction.transaction_date.desc()).all()
    csv_text = export_transactions_csv(txs)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="fintrackk_transactions.csv"'},
    )


@router.post("", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    tx, _ = create_ledger_transaction(
        db,
        user_id=current_user.id,
        account_id=payload.account_id,
        amount=payload.amount,
        transaction_type=payload.transaction_type,
        description=payload.description,
        transaction_date=payload.transaction_date,
        merchant=payload.merchant,
        category_id=payload.category_id,
        payment_method=payload.payment_method,
        tags=payload.tags,
        notes=payload.notes,
        auto_categorize=payload.auto_categorize,
        commit=True,
    )
    db.refresh(tx)
    return _to_tx_response(tx)


@router.patch("/bulk-categorize")
def bulk_categorize(
    payload: BulkCategorizeRequest,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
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

    txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == current_user.id, Transaction.id.in_(payload.transaction_ids))
        .all()
    )
    for tx in txs:
        if tx.predicted_category_name and tx.predicted_category_name != cat.name:
            db.add(
                CategorizationFeedback(
                    user_id=current_user.id,
                    transaction_id=tx.id,
                    input_text=f"{tx.merchant or ''} {tx.description}".strip(),
                    predicted_category=tx.predicted_category_name,
                    corrected_category=cat.name,
                    confidence=tx.prediction_confidence,
                )
            )
        tx.category_id = cat.id
        tx.needs_manual_review = False
    db.commit()
    cache.invalidate_prefix(f"dash:{current_user.id}:")
    return {"updated_count": len(txs), "category": cat.name}


@router.patch("/{transaction_id}", response_model=TransactionResponse)
def update_transaction(
    transaction_id: str,
    payload: TransactionUpdate,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == transaction_id, Transaction.user_id == current_user.id)
        .first()
    )
    if not tx:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")

    if payload.category_id is not None:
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
        if tx.predicted_category_name and tx.predicted_category_name != cat.name:
            db.add(
                CategorizationFeedback(
                    user_id=current_user.id,
                    transaction_id=tx.id,
                    input_text=f"{tx.merchant or ''} {tx.description}".strip(),
                    predicted_category=tx.predicted_category_name,
                    corrected_category=cat.name,
                    confidence=tx.prediction_confidence,
                )
            )
        tx.category_id = cat.id
        tx.needs_manual_review = False

    if payload.amount is not None:
        tx.amount = quantize_money(payload.amount)
    if payload.merchant is not None:
        tx.merchant = payload.merchant
    if payload.description is not None:
        tx.description = payload.description.strip()
    if payload.transaction_date is not None:
        tx.transaction_date = (
            payload.transaction_date
            if payload.transaction_date.tzinfo
            else payload.transaction_date.replace(tzinfo=timezone.utc)
        )
    if payload.payment_method is not None:
        tx.payment_method = payload.payment_method
    if payload.notes is not None:
        tx.notes = payload.notes
    if payload.needs_manual_review is not None:
        tx.needs_manual_review = payload.needs_manual_review
    if payload.tags is not None:
        cleaned = sorted({t.strip().lower() for t in payload.tags if t.strip()})[:10]
        existing = db.query(Tag).filter(Tag.user_id == current_user.id, Tag.name.in_(cleaned)).all()
        by_name = {t.name: t for t in existing}
        new_tags = []
        for name in cleaned:
            tag = by_name.get(name) or Tag(user_id=current_user.id, name=name)
            if not tag.id:
                db.add(tag)
                db.flush()
            new_tags.append(tag)
        tx.tags = new_tags

    db.flush()
    recompute_account_balance(db, tx.account)
    db.commit()
    db.refresh(tx)
    cache.invalidate_prefix(f"dash:{current_user.id}:")
    return _to_tx_response(tx)


@router.post("/{transaction_id}/receipt", response_model=TransactionResponse)
async def upload_receipt(
    transaction_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    tx = db.query(Transaction).filter(Transaction.id == transaction_id, Transaction.user_id == current_user.id).first()
    if not tx:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".pdf"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported receipt format")
    content = await file.read()
    settings = get_settings()
    if len(content) > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Receipt exceeds max file size")
    upload_dir = Path(__file__).resolve().parents[2] / "uploads" / current_user.id
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}{ext}"
    (upload_dir / safe_name).write_bytes(content)
    tx.receipt_filename = safe_name
    db.commit()
    db.refresh(tx)
    return _to_tx_response(tx)


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: str,
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == transaction_id, Transaction.user_id == current_user.id)
        .first()
    )
    if not tx:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")

    if tx.transfer_group_id:
        paired = (
            db.query(Transaction)
            .filter(Transaction.user_id == current_user.id, Transaction.transfer_group_id == tx.transfer_group_id)
            .all()
        )
        affected_accounts = {p.account for p in paired}
        for p in paired:
            db.delete(p)
        db.flush()
        for acc in affected_accounts:
            recompute_account_balance(db, acc)
    else:
        acc = tx.account
        db.delete(tx)
        db.flush()
        recompute_account_balance(db, acc)

    db.commit()
    cache.invalidate_prefix(f"dash:{current_user.id}:")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
