"""Pydantic schemas for accounts, transfers, categories, and transactions."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


VALID_ACCOUNT_TYPES = {"bank", "cash", "credit_card", "digital_wallet", "savings"}
VALID_TX_TYPES = {"income", "expense"}


class AccountCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    account_type: str = Field(..., min_length=2, max_length=32)
    currency: str = Field(default="INR", min_length=3, max_length=8)
    institution: Optional[str] = Field(default=None, max_length=100)
    opening_balance: Decimal = Field(default=Decimal("0.00"), decimal_places=2)

    @field_validator("account_type")
    @classmethod
    def check_account_type(cls, v: str) -> str:
        if v not in VALID_ACCOUNT_TYPES:
            raise ValueError(f"account_type must be one of {sorted(VALID_ACCOUNT_TYPES)}")
        return v

    @field_validator("currency")
    @classmethod
    def upper_currency(cls, v: str) -> str:
        return v.upper()


class AccountUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    institution: Optional[str] = Field(default=None, max_length=100)
    is_archived: Optional[bool] = None


class AccountReconcileRequest(BaseModel):
    actual_balance: Decimal = Field(..., decimal_places=2)
    note: Optional[str] = Field(default="Balance reconciliation adjustment", max_length=255)


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    account_type: str
    currency: str
    institution: Optional[str]
    opening_balance: Decimal
    current_balance: Decimal
    is_archived: bool
    last_reconciled_at: Optional[datetime]
    created_at: datetime


class TransferCreate(BaseModel):
    from_account_id: str
    to_account_id: str
    amount: Decimal = Field(..., gt=Decimal("0.00"), decimal_places=2)
    description: str = Field(default="Internal account transfer", min_length=1, max_length=255)
    transaction_date: Optional[datetime] = None


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    kind: str = Field(default="expense", pattern="^(income|expense|both)$")
    color: str = Field(default="#0D9488", max_length=16)


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    kind: str
    color: str
    is_system: bool


class TransactionCreate(BaseModel):
    account_id: str
    category_id: Optional[str] = None
    amount: Decimal = Field(..., gt=Decimal("0.00"), decimal_places=2)
    transaction_type: str = Field(..., pattern="^(income|expense)$")
    merchant: Optional[str] = Field(default=None, max_length=120)
    description: str = Field(..., min_length=1, max_length=500)
    transaction_date: datetime
    payment_method: str = Field(default="upi", max_length=40)
    tags: List[str] = Field(default_factory=list)
    notes: Optional[str] = None
    auto_categorize: bool = True


class TransactionUpdate(BaseModel):
    category_id: Optional[str] = None
    amount: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"), decimal_places=2)
    merchant: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = Field(default=None, min_length=1, max_length=500)
    transaction_date: Optional[datetime] = None
    payment_method: Optional[str] = Field(default=None, max_length=40)
    tags: Optional[List[str]] = None
    notes: Optional[str] = None
    needs_manual_review: Optional[bool] = None


class BulkCategorizeRequest(BaseModel):
    transaction_ids: List[str] = Field(..., min_length=1)
    category_id: str


class TagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    account_id: str
    account_name: Optional[str] = None
    category_id: Optional[str]
    category_name: Optional[str] = None
    amount: Decimal
    transaction_type: str
    currency: str
    merchant: Optional[str]
    description: str
    transaction_date: datetime
    payment_method: str
    receipt_filename: Optional[str]
    transfer_group_id: Optional[str]
    is_reversed: bool
    predicted_category_name: Optional[str]
    prediction_confidence: Optional[float]
    needs_manual_review: bool
    notes: Optional[str]
    tags: List[TagResponse] = Field(default_factory=list)
    created_at: datetime


class PaginatedTransactionsResponse(BaseModel):
    items: List[TransactionResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
