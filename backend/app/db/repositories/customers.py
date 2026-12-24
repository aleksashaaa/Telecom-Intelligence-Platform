"""Customer list queries."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.models.analytics import CustomerAnalytics
from backend.app.db.models.core import (
    ContractType, Customer, CustomerBilling, CustomerStatus, Location,
    PaymentMethod, Product, ServiceInstance,
)
from backend.app.db.models.ml import ChurnPrediction, ChurnPredictionHistory


def list_customers(
    db: Session,
    *,
    limit: int,
    offset: int,
    status: str | None,
    contract_type: str | None,
    risk_level: str | None,
    search: str | None,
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

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(Customer.customer_id).limit(limit).offset(offset))
    return [dict(row) for row in rows.mappings()], total or 0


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
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(
        query.order_by(ChurnPredictionHistory.predicted_at.desc(),
                       ChurnPredictionHistory.prediction_id.desc())
        .limit(limit).offset(offset)
    ).all()
    return items, total
