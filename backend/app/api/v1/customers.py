"""Customer endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.api.dependencies import PaginationParams, get_pagination
from backend.app.api.errors import AppError
from backend.app.db.repositories.customers import (
    customer_exists,
    get_customer,
    list_customers,
    list_prediction_history,
)
from backend.app.db.session import get_db
from backend.app.schemas.common import CustomerStatus, Page, RiskLevel
from backend.app.schemas.customers import CustomerDetail, CustomerPage, PredictionHistoryPage

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=CustomerPage)
def get_customers(
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    status: CustomerStatus | None = None,
    contract_type: str | None = None,
    risk_level: RiskLevel | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
) -> CustomerPage:
    items, total = list_customers(
        db,
        limit=pagination.limit,
        offset=pagination.offset,
        status=status.value if status else None,
        contract_type=contract_type,
        risk_level=risk_level.value if risk_level else None,
        search=search,
    )
    return Page.create(items, total, pagination.limit, pagination.offset)


@router.get("/{customer_id}", response_model=CustomerDetail)
def customer_detail(customer_id: str, db: Session = Depends(get_db)):
    customer = get_customer(db, customer_id)
    if customer is None:
        raise AppError("Customer not found", code="not_found", status_code=404)
    return customer


@router.get("/{customer_id}/predictions", response_model=PredictionHistoryPage)
def customer_predictions(
    customer_id: str,
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    db: Session = Depends(get_db),
) -> PredictionHistoryPage:
    if not customer_exists(db, customer_id):
        raise AppError("Customer not found", code="not_found", status_code=404)
    items, total = list_prediction_history(db, customer_id, pagination.limit, pagination.offset)
    return Page.create(items, total, pagination.limit, pagination.offset)
