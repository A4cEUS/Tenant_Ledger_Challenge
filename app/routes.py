from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.auth import get_current_firm, require_write_access
from app.database import get_db
from app.models import Firm
from app.schemas import (
    BalanceResponse,
    BulkTransactionRequest,
    BulkTransactionResponse,
    TransactionCreate,
    TransactionResponse,
)
from app.services import (
    ConflictError,
    DomainValidationError,
    NotFoundError,
    create_transaction,
    get_account_balance,
    get_transaction,
    list_transactions,
    process_bulk_transactions,
    to_transaction_response,
)

router = APIRouter(prefix="/api/v1")


@router.post(
    "/transactions",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_transaction(
    payload: TransactionCreate,
    response: Response,
    firm: Firm = Depends(require_write_access),
    db: Session = Depends(get_db),
) -> TransactionResponse:
    try:
        tx, created = create_transaction(db, firm, payload)
        if created:
            db.commit()
            response.status_code = status.HTTP_201_CREATED
        else:
            response.status_code = status.HTTP_200_OK
        return to_transaction_response(tx)
    except NotFoundError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except DomainValidationError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except ConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post(
    "/transactions/bulk",
    response_model=BulkTransactionResponse,
    status_code=status.HTTP_200_OK,
)
def post_bulk_transactions(
    payload: BulkTransactionRequest,
    firm: Firm = Depends(require_write_access),
    db: Session = Depends(get_db),
) -> BulkTransactionResponse:
    return process_bulk_transactions(db, firm, payload.transactions)


@router.get("/transactions", response_model=list[TransactionResponse])
def get_transactions_list(
    client_ref: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    firm: Firm = Depends(get_current_firm),
    db: Session = Depends(get_db),
) -> list[TransactionResponse]:
    txs = list_transactions(db, firm, client_ref=client_ref, limit=limit, offset=offset)
    return [to_transaction_response(tx) for tx in txs]


@router.get("/transactions/{transaction_id}", response_model=TransactionResponse)
def get_transaction_detail(
    transaction_id: int,
    firm: Firm = Depends(get_current_firm),
    db: Session = Depends(get_db),
) -> TransactionResponse:
    try:
        tx = get_transaction(db, firm, transaction_id)
        return to_transaction_response(tx)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/accounts/{client_ref}/balance", response_model=BalanceResponse)
def get_balance(
    client_ref: str,
    as_of: Optional[datetime] = Query(default=None),
    firm: Firm = Depends(get_current_firm),
    db: Session = Depends(get_db),
) -> BalanceResponse:
    try:
        return get_account_balance(db, firm, client_ref, as_of=as_of)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

