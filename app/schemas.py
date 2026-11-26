from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

SUPPORTED_CURRENCIES = frozenset({"USD", "EUR", "GBP", "CAD", "AUD", "JPY", "CHF"})
TransactionType = Literal["deposit", "withdrawal", "fee", "transfer"]


def normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class TransactionCreate(BaseModel):
    client_ref: str = Field(..., min_length=1, max_length=128)
    target_client_ref: Optional[str] = Field(default=None, min_length=1, max_length=128)
    transaction_type: TransactionType
    amount: Decimal = Field(..., gt=Decimal("0"), max_digits=18, decimal_places=4)
    currency: str = Field(..., min_length=3, max_length=3)
    source: str = Field(default="api", min_length=1, max_length=64)
    external_transaction_id: str = Field(..., min_length=1, max_length=128)
    occurred_at: Optional[datetime] = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        code = value.upper().strip()
        if code not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Unsupported currency '{value}'. Supported: {sorted(SUPPORTED_CURRENCIES)}")
        return code

    @field_validator("occurred_at")
    @classmethod
    def validate_occurred_at(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        utc_dt = normalize_utc(value)
        if utc_dt > datetime.now(timezone.utc):
            raise ValueError("Transaction date cannot be in the future")
        return utc_dt

    @model_validator(mode="after")
    def validate_transfer_accounts(self) -> "TransactionCreate":
        if self.transaction_type == "transfer":
            if not self.target_client_ref:
                raise ValueError("target_client_ref is required for transfer transactions")
            if self.target_client_ref == self.client_ref:
                raise ValueError("Transfer cannot target the same account")
        elif self.target_client_ref is not None:
            raise ValueError("target_client_ref is only allowed for transfer transactions")
        return self


class TransactionResponse(BaseModel):
    id: int
    client_ref: str
    target_client_ref: Optional[str] = None
    transaction_type: str
    amount: Decimal
    currency: str
    source: str
    external_transaction_id: str
    occurred_at: datetime
    created_at: datetime


class BulkTransactionRequest(BaseModel):
    transactions: list[dict[str, Any]] = Field(..., min_length=1, max_length=100)


class BulkRowResult(BaseModel):
    index: int
    external_transaction_id: Optional[str] = None
    status: Literal["success", "duplicate", "invalid", "failed"]
    transaction_id: Optional[int] = None
    error: Optional[str] = None


class BulkTransactionResponse(BaseModel):
    total: int
    successful: int
    invalid: int
    duplicate: int
    failed: int
    results: list[BulkRowResult]


class BalanceResponse(BaseModel):
    client_ref: str
    currency: str
    balance: Decimal
    as_of: Optional[datetime] = None

