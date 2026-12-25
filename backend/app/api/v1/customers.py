"""Customer endpoints."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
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
from backend.app.schemas.customers import (
    CustomerDetail,
    CustomerPage,
    CustomerSortField,
    PredictionHistoryPage,
    SortDirection,
)

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=CustomerPage)
def get_customers(
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    status: CustomerStatus | None = None,
    contract_type: str | None = None,
    risk_level: RiskLevel | None = None,
    search: str | None = None,
    tenure_min: Annotated[int | None, Query(ge=0)] = None,
    tenure_max: Annotated[int | None, Query(ge=0)] = None,
    churn_probability_min: Annotated[
        Decimal | None, Query(ge=Decimal("0"), le=Decimal("1"))
    ] = None,
    churn_probability_max: Annotated[
        Decimal | None, Query(ge=Decimal("0"), le=Decimal("1"))
    ] = None,
    sort_by: CustomerSortField | None = None,
    sort_order: SortDirection | None = None,
    db: Session = Depends(get_db),
) -> CustomerPage:
    if tenure_min is not None and tenure_max is not None and tenure_min > tenure_max:
        raise AppError("tenure_min must not exceed tenure_max", "invalid_filter", 422)
    if (
        churn_probability_min is not None
        and churn_probability_max is not None
        and churn_probability_min > churn_probability_max
    ):
        raise AppError(
            "churn_probability_min must not exceed churn_probability_max",
            "invalid_filter",
            422,
        )
    items, total = list_customers(
        db,
        limit=pagination.limit,
        offset=pagination.offset,
        status=status.value if status else None,
        contract_type=contract_type,
        risk_level=risk_level.value if risk_level else None,
        search=search,
        tenure_min=tenure_min,
        tenure_max=tenure_max,
        churn_probability_min=churn_probability_min,
        churn_probability_max=churn_probability_max,
        sort_by=sort_by,
        sort_order=sort_order,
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
