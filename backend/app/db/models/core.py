from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CHAR,
    Date,
    DateTime,
    Integer,
    Numeric,
    SmallInteger,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db.models.base import Base


class ContractType(Base):
    """Customer contract type."""

    __tablename__ = "contract_types"
    __table_args__ = {"schema": "core"}

    contract_type_id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)


class PaymentMethod(Base):
    """Customer payment method."""

    __tablename__ = "payment_methods"
    __table_args__ = {"schema": "core"}

    payment_method_id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)


class Location(Base):
    """Geographic location identified by postal code."""

    __tablename__ = "locations"
    __table_args__ = {"schema": "core"}

    zip_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(10, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(10, 6), nullable=False)


class Customer(Base):
    """Customer profile and contract information."""

    __tablename__ = "customers"
    __table_args__ = {"schema": "core"}

    customer_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    gender: Mapped[str] = mapped_column(String(20), nullable=False)
    senior_citizen: Mapped[bool] = mapped_column(Boolean, nullable=False)
    partner: Mapped[bool] = mapped_column(Boolean, nullable=False)
    dependents: Mapped[bool] = mapped_column(Boolean, nullable=False)
    zip_code: Mapped[str] = mapped_column(String(20), nullable=False)
    tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    contract_type_id: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    paperless_billing: Mapped[bool] = mapped_column(Boolean, nullable=False)
    payment_method_id: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    referrals: Mapped[int] = mapped_column(Integer, nullable=False)
    internet_service_type: Mapped[str] = mapped_column(String(20), nullable=False)
    unlimited_data: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_when: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    modified_when: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class Product(Base):
    """Product available in the catalog."""

    __tablename__ = "product_catalog"
    __table_args__ = {"schema": "core"}

    product_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)


class ServiceInstance(Base):
    """Product service associated with a customer."""

    __tablename__ = "service_instances"
    __table_args__ = {"schema": "core"}

    service_instance_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(20), nullable=False)
    product_id: Mapped[str] = mapped_column(String(32), nullable=False)
    monthly_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CustomerBilling(Base):
    """Customer billing amounts and usage."""

    __tablename__ = "customer_billing"
    __table_args__ = {"schema": "core"}

    customer_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    monthly_charge: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    monthly_adjustments: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    total_charges: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    total_refunds: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    total_extra_data_charges: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False
    )
    total_long_dist_charges: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False
    )
    total_revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    avg_monthly_long_dist: Mapped[Decimal] = mapped_column(
        "avg_mothly_long_dist", Numeric(10, 2), nullable=False
    )
    avg_monthly_gb: Mapped[Decimal] = mapped_column(
        "avg_monthly_GB", Numeric(10, 2), nullable=False
    )
    modified_when: Mapped[date | None] = mapped_column(Date, nullable=True)


class CustomerStatus(Base):
    """Customer status and observed churn details."""

    __tablename__ = "status"
    __table_args__ = {"schema": "core"}

    customer_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    satisfaction_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    churn_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    churn_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    cltv: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    modified_when: Mapped[date | None] = mapped_column(Date, nullable=True)
