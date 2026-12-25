"""Customer list queries."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.models.analytics import CustomerAnalytics
from backend.app.db.models.core import (
    ContractType, Customer, CustomerBilling, CustomerStatus, Location,
    PaymentMethod, Product, ServiceInstance,
)
from backend.app.db.models.ml import ChurnPrediction, ChurnPredictionHistory
from backend.app.db.repositories.query_utils import count_query_rows
from backend.app.schemas.customers import CustomerSortField, SortDirection


def list_customers(
    db: Session,
    *,
    limit: int,
    offset: int,
    status: str | None,
    contract_type: str | None,
    risk_level: str | None,
    search: str | None,
    tenure_min: int | None,
    tenure_max: int | None,
    churn_probability_min: Decimal | None,
    churn_probability_max: Decimal | None,
    sort_by: CustomerSortField | None,
    sort_order: SortDirection | None,
) -> tuple[list[dict], int]:
    query = (
        select(
            Customer.customer_id,
            Customer.tenure_months,
            ContractType.name.label("contract_type"),
            CustomerStatus.status,
            ChurnPrediction.risk_level,
            ChurnPrediction.churn_probability,
        )
        .select_from(Customer)
        .join(ContractType, Customer.contract_type_id == ContractType.contract_type_id)
        .outerjoin(CustomerStatus, Customer.customer_id == CustomerStatus.customer_id)
        .outerjoin(ChurnPrediction, Customer.customer_id == ChurnPrediction.customer_id)
    )
    if status is not None:
        query = query.where(CustomerStatus.status == status)
    if contract_type is not None:
        query = query.where(ContractType.name == contract_type)
    if risk_level is not None:
        query = query.where(ChurnPrediction.risk_level == risk_level)
    if search:
        query = query.where(Customer.customer_id.icontains(search, autoescape=True))
    if tenure_min is not None:
        query = query.where(Customer.tenure_months >= tenure_min)
    if tenure_max is not None:
        query = query.where(Customer.tenure_months <= tenure_max)
    if churn_probability_min is not None:
        query = query.where(
            ChurnPrediction.churn_probability >= churn_probability_min
        )
    if churn_probability_max is not None:
        query = query.where(
            ChurnPrediction.churn_probability <= churn_probability_max
        )

    total = count_query_rows(db, query)
    if sort_by is None:
        ordered_query = query.order_by(Customer.customer_id)
    else:
        sort_columns = {
            "contract_type": ContractType.name,
            "tenure_months": Customer.tenure_months,
            "risk_level": ChurnPrediction.risk_level,
            "churn_probability": ChurnPrediction.churn_probability,
        }
        sort_column = sort_columns[sort_by]
        ordering = (
            sort_column.desc()
            if sort_order == "desc"
            else sort_column.asc()
        )
        ordered_query = query.order_by(ordering.nulls_last(), Customer.customer_id)
    rows = db.execute(ordered_query.limit(limit).offset(offset))
    return [dict(row) for row in rows.mappings()], total


def get_customer(db: Session, customer_id: str) -> dict | None:
    row = db.execute(
        select(Customer, Location, ContractType.name, PaymentMethod.name,
               CustomerBilling, CustomerStatus, CustomerAnalytics, ChurnPrediction)
        .join(Location, Customer.zip_code == Location.zip_code)
        .join(ContractType, Customer.contract_type_id == ContractType.contract_type_id)
        .join(PaymentMethod, Customer.payment_method_id == PaymentMethod.payment_method_id)
        .outerjoin(CustomerBilling, Customer.customer_id == CustomerBilling.customer_id)
        .outerjoin(CustomerStatus, Customer.customer_id == CustomerStatus.customer_id)
        .outerjoin(CustomerAnalytics, Customer.customer_id == CustomerAnalytics.customer_id)
        .outerjoin(ChurnPrediction, Customer.customer_id == ChurnPrediction.customer_id)
        .where(Customer.customer_id == customer_id)
    ).one_or_none()
    if row is None:
        return None
    customer, location, contract, payment, billing, status, analytics, prediction = row
    services = db.execute(
        select(ServiceInstance, Product)
        .join(Product, ServiceInstance.product_id == Product.product_id)
        .where(ServiceInstance.customer_id == customer_id)
        .order_by(ServiceInstance.service_instance_id)
    ).all()
    return {
        "profile": customer, "location": location, "contract_type": contract,
        "payment_method": payment, "billing": billing, "status": status,
        "analytics": analytics, "prediction": prediction,
        "services": [{"service": service, "product": product} for service, product in services],
    }


def customer_exists(db: Session, customer_id: str) -> bool:
    """Return whether the customer exists."""
    return db.get(Customer, customer_id) is not None


def list_prediction_history(db: Session, customer_id: str, limit: int, offset: int):
    query = select(ChurnPredictionHistory).where(ChurnPredictionHistory.customer_id == customer_id)
    total = count_query_rows(db, query)
    items = db.scalars(
        query.order_by(ChurnPredictionHistory.predicted_at.desc(),
                       ChurnPredictionHistory.prediction_id.desc())
        .limit(limit).offset(offset)
    ).all()
    return items, total
