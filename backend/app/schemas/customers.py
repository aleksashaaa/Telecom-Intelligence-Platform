"""Customer list response schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from backend.app.schemas.common import Page

CustomerSortField = Literal[
    "contract_type",
    "tenure_months",
    "risk_level",
    "churn_probability",
]
SortDirection = Literal["asc", "desc"]


class CustomerListItem(BaseModel):
    customer_id: str
    tenure_months: int
    contract_type: str
    status: str | None
    risk_level: str | None
    churn_probability: Decimal | None


CustomerPage = Page[CustomerListItem]


class ORMResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CustomerProfile(ORMResponse):
    customer_id: str
    gender: str
    senior_citizen: bool
    partner: bool
    dependents: bool
    zip_code: str
    tenure_months: int
    paperless_billing: bool
    referrals: int
    internet_service_type: str
    unlimited_data: bool
    created_when: datetime
    modified_when: datetime


class LocationResponse(ORMResponse):
    zip_code: str
    country: str
    state: str
    city: str
    latitude: Decimal
    longitude: Decimal


class BillingResponse(ORMResponse):
    monthly_charge: Decimal
    monthly_adjustments: Decimal | None
    total_charges: Decimal | None
    total_refunds: Decimal
    total_extra_data_charges: Decimal
    total_long_dist_charges: Decimal
    total_revenue: Decimal
    avg_monthly_long_dist: Decimal
    avg_monthly_gb: Decimal
    modified_when: date | None


class StatusResponse(ORMResponse):
    status: str
    satisfaction_score: int | None
    churn_category: str | None
    churn_reason: str | None
    cltv: Decimal | None
    modified_when: date | None


class ServiceResponse(ORMResponse):
    service_instance_id: str
    monthly_price: Decimal | None
    started_at: datetime | None
    ended_at: datetime | None


class ProductResponse(ORMResponse):
    product_id: str
    name: str
    type: str
    category: str
    price: Decimal | None
    is_active: bool


class CustomerService(BaseModel):
    service: ServiceResponse
    product: ProductResponse


class AnalyticsResponse(ORMResponse):
    service_count: int | None
    monthly_charge: Decimal | None
    total_revenue: Decimal | None
    status: str | None
    satisfaction_score: int | None
    cltv: Decimal | None
    updated_at: datetime


class PredictionResponse(ORMResponse):
    model_version_id: str
    churn_probability: Decimal
    risk_level: str
    trigger_reason: str
    feature_schema_version: str
    preprocessing_version: str | None
    predicted_at: datetime


class PredictionHistoryItem(PredictionResponse):
    prediction_id: int


PredictionHistoryPage = Page[PredictionHistoryItem]


class CustomerDetail(BaseModel):
    profile: CustomerProfile
    location: LocationResponse
    contract_type: str
    payment_method: str
    services: list[CustomerService]
    billing: BillingResponse | None
    status: StatusResponse | None
    analytics: AnalyticsResponse | None
    prediction: PredictionResponse | None
