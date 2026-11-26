from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models import Account, AuditEvent, Firm, LedgerEntry, Transaction
from app.schemas import (
    BalanceResponse,
    BulkRowResult,
    BulkTransactionResponse,
    TransactionCreate,
    TransactionResponse,
    normalize_utc,
)


class NotFoundError(Exception):
    pass


class DomainValidationError(Exception):
    pass


class ConflictError(Exception):
    pass


def to_transaction_response(tx: Transaction) -> TransactionResponse:
    return TransactionResponse(
        id=tx.id,
        client_ref=tx.account.client_ref,
        target_client_ref=tx.target_account.client_ref if tx.target_account else None,
        transaction_type=tx.transaction_type,
        amount=Decimal(tx.amount),
        currency=tx.currency,
        source=tx.source,
        external_transaction_id=tx.external_transaction_id,
        occurred_at=normalize_utc(tx.occurred_at),
        created_at=normalize_utc(tx.created_at),
    )


def _get_firm_account(db: Session, firm_id: int, client_ref: str) -> Optional[Account]:
    return db.scalar(
        select(Account).where(Account.firm_id == firm_id, Account.client_ref == client_ref)
    )


def _is_identical_transaction(
    existing: Transaction,
    payload: TransactionCreate,
    account_id: int,
    target_account_id: Optional[int],
) -> bool:
    if (
        existing.transaction_type != payload.transaction_type
        or Decimal(existing.amount) != payload.amount
        or existing.currency != payload.currency
        or existing.account_id != account_id
        or existing.target_account_id != target_account_id
    ):
        return False
    if payload.occurred_at is not None:
        if normalize_utc(existing.occurred_at) != normalize_utc(payload.occurred_at):
            return False
    return True


def create_transaction(db: Session, firm: Firm, payload: TransactionCreate) -> tuple[Transaction, bool]:
    account = _get_firm_account(db, firm.id, payload.client_ref)
    if account is None:
        raise NotFoundError(f"Account '{payload.client_ref}' not found")
    if account.currency != payload.currency:
        raise DomainValidationError(
            f"Currency '{payload.currency}' does not match account currency '{account.currency}'"
        )

    target_account: Optional[Account] = None
    if payload.transaction_type == "transfer":
        assert payload.target_client_ref is not None
        target_account = _get_firm_account(db, firm.id, payload.target_client_ref)
        if target_account is None:
            raise NotFoundError(f"Target account '{payload.target_client_ref}' not found")
        if target_account.currency != payload.currency:
            raise DomainValidationError(
                f"Currency '{payload.currency}' does not match target account currency '{target_account.currency}'"
            )

    occurred_at = payload.occurred_at or datetime.now(timezone.utc)

    try:
        with db.begin_nested():
            tx = Transaction(
                firm_id=firm.id,
                account_id=account.id,
                target_account_id=target_account.id if target_account else None,
                transaction_type=payload.transaction_type,
                amount=payload.amount,
                currency=payload.currency,
                source=payload.source,
                external_transaction_id=payload.external_transaction_id,
                occurred_at=occurred_at,
            )
            db.add(tx)
            db.flush()

            if payload.transaction_type == "deposit":
                db.add(
                    LedgerEntry(
                        firm_id=firm.id,
                        transaction_id=tx.id,
                        account_id=account.id,
                        signed_amount=payload.amount,
                        currency=payload.currency,
                        occurred_at=occurred_at,
                    )
                )
            elif payload.transaction_type in ("withdrawal", "fee"):
                db.add(
                    LedgerEntry(
                        firm_id=firm.id,
                        transaction_id=tx.id,
                        account_id=account.id,
                        signed_amount=-payload.amount,
                        currency=payload.currency,
                        occurred_at=occurred_at,
                    )
                )
            elif payload.transaction_type == "transfer":
                assert target_account is not None
                db.add_all(
                    [
                        LedgerEntry(
                            firm_id=firm.id,
                            transaction_id=tx.id,
                            account_id=account.id,
                            signed_amount=-payload.amount,
                            currency=payload.currency,
                            occurred_at=occurred_at,
                        ),
                        LedgerEntry(
                            firm_id=firm.id,
                            transaction_id=tx.id,
                            account_id=target_account.id,
                            signed_amount=payload.amount,
                            currency=payload.currency,
                            occurred_at=occurred_at,
                        ),
                    ]
                )

            db.add(
                AuditEvent(
                    firm_id=firm.id,
                    actor=f"firm:{firm.id}:{firm.name}",
                    action="transaction.created",
                    entity_type="transaction",
                    entity_id=str(tx.id),
                )
            )
            db.flush()
        tx.account = account
        tx.target_account = target_account
        return tx, True
    except IntegrityError:
        existing = db.scalar(
            select(Transaction)
            .options(joinedload(Transaction.account), joinedload(Transaction.target_account))
            .where(
                Transaction.firm_id == firm.id,
                Transaction.source == payload.source,
                Transaction.external_transaction_id == payload.external_transaction_id,
            )
        )
        if existing is None:
            raise DomainValidationError("Transaction violated a database constraint")
        if _is_identical_transaction(
            existing,
            payload,
            account.id,
            target_account.id if target_account else None,
        ):
            return existing, False
        raise ConflictError(
            f"Conflicting transaction for source='{payload.source}' "
            f"and external_transaction_id='{payload.external_transaction_id}'"
        )


def process_bulk_transactions(
    db: Session, firm: Firm, raw_rows: list[dict[str, Any]]
) -> BulkTransactionResponse:
    results: list[BulkRowResult] = []
    successful = 0
    invalid = 0
    duplicate = 0
    failed = 0

    for idx, raw_row in enumerate(raw_rows):
        ext_id = raw_row.get("external_transaction_id") if isinstance(raw_row, dict) else None
        ext_id_str = str(ext_id) if ext_id is not None else None

        try:
            payload = TransactionCreate.model_validate(raw_row)
        except PydanticValidationError as exc:
            invalid += 1
            results.append(
                BulkRowResult(
                    index=idx,
                    external_transaction_id=ext_id_str,
                    status="invalid",
                    error=exc.errors()[0]["msg"] if exc.errors() else "Validation error",
                )
            )
            continue

        try:
            tx, created = create_transaction(db, firm, payload)
            if created:
                db.commit()
                successful += 1
                results.append(
                    BulkRowResult(
                        index=idx,
                        external_transaction_id=payload.external_transaction_id,
                        status="success",
                        transaction_id=tx.id,
                    )
                )
            else:
                duplicate += 1
                results.append(
                    BulkRowResult(
                        index=idx,
                        external_transaction_id=payload.external_transaction_id,
                        status="duplicate",
                        transaction_id=tx.id,
                    )
                )
        except (NotFoundError, DomainValidationError) as exc:
            db.rollback()
            invalid += 1
            results.append(
                BulkRowResult(
                    index=idx,
                    external_transaction_id=payload.external_transaction_id,
                    status="invalid",
                    error=str(exc),
                )
            )
        except ConflictError as exc:
            db.rollback()
            failed += 1
            results.append(
                BulkRowResult(
                    index=idx,
                    external_transaction_id=payload.external_transaction_id,
                    status="failed",
                    error=str(exc),
                )
            )
        except Exception as exc:
            db.rollback()
            failed += 1
            results.append(
                BulkRowResult(
                    index=idx,
                    external_transaction_id=payload.external_transaction_id,
                    status="failed",
                    error=str(exc),
                )
            )

    return BulkTransactionResponse(
        total=len(raw_rows),
        successful=successful,
        invalid=invalid,
        duplicate=duplicate,
        failed=failed,
        results=results,
    )


def list_transactions(
    db: Session,
    firm: Firm,
    client_ref: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Transaction]:
    stmt = (
        select(Transaction)
        .options(joinedload(Transaction.account), joinedload(Transaction.target_account))
        .where(Transaction.firm_id == firm.id)
        .order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    )
    if client_ref is not None:
        account = _get_firm_account(db, firm.id, client_ref)
        if account is None:
            return []
        stmt = stmt.where(
            (Transaction.account_id == account.id) | (Transaction.target_account_id == account.id)
        )
    return list(db.scalars(stmt).all())


def get_transaction(db: Session, firm: Firm, transaction_id: int) -> Transaction:
    tx = db.scalar(
        select(Transaction)
        .options(joinedload(Transaction.account), joinedload(Transaction.target_account))
        .where(Transaction.firm_id == firm.id, Transaction.id == transaction_id)
    )
    if tx is None:
        raise NotFoundError(f"Transaction {transaction_id} not found")
    return tx


def get_account_balance(
    db: Session, firm: Firm, client_ref: str, as_of: Optional[datetime] = None
) -> BalanceResponse:
    account = _get_firm_account(db, firm.id, client_ref)
    if account is None:
        raise NotFoundError(f"Account '{client_ref}' not found")

    stmt = select(func.coalesce(func.sum(LedgerEntry.signed_amount), 0)).where(
        LedgerEntry.firm_id == firm.id,
        LedgerEntry.account_id == account.id,
    )
    as_of_utc: Optional[datetime] = None
    if as_of is not None:
        as_of_utc = normalize_utc(as_of)
        stmt = stmt.where(LedgerEntry.occurred_at <= as_of_utc)

    raw_balance = db.scalar(stmt)
    balance = Decimal(str(raw_balance)) if raw_balance is not None else Decimal("0")
    return BalanceResponse(
        client_ref=account.client_ref,
        currency=account.currency,
        balance=balance,
        as_of=as_of_utc,
    )

