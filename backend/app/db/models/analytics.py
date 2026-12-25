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


class CustomerAnalytics(Base):
    """Customer attributes prepared for analytics."""

    __tablename__ = "customer_analytics"
    __table_args__ = {"schema": "analytics"}

    customer_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    zip_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    senior_citizen: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    partner: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    dependents: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    tenure_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contract_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    paperless_billing: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(50), nullable=True)
    internet_service_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    unlimited_data: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    referrals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    service_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_phone_service: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_multiple_lines: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_internet: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_online_security: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_online_backup: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_device_protection: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_tech_support: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_streaming_tv: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_streaming_movies: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_streaming_music: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    monthly_charge: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    monthly_adjustments: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    total_charges: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    total_refunds: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    total_extra_data_charges: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    total_long_dist_charges: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    total_revenue: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    avg_monthly_long_dist: Mapped[Decimal | None] = mapped_column(
        "avg_mothly_long_dist", Numeric(10, 2), nullable=True
    )
    avg_monthly_gb: Mapped[Decimal | None] = mapped_column(
        "avg_monthly_GB", Numeric(10, 2), nullable=True
    )
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    satisfaction_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    churn_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    churn_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    cltv: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class CustomerChurnFeatures(Base):
    """Model input features and observed churn outcome."""

    __tablename__ = "customer_churn_features"
    __table_args__ = {"schema": "analytics"}

    customer_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    senior_citizen: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    partner: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    dependents: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    tenure_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contract_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    paperless_billing: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(50), nullable=True)
    internet_service_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    unlimited_data: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    monthly_charge: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    total_charges: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    total_refunds: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    total_extra_data_charges: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    total_long_dist_charges: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    total_revenue: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    avg_monthly_long_dist: Mapped[Decimal | None] = mapped_column(
        "avg_mothly_long_dist", Numeric(10, 2), nullable=True
    )
    avg_monthly_gb: Mapped[Decimal | None] = mapped_column(
        "avg_monthly_GB", Numeric(10, 2), nullable=True
    )
    referrals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_phone_service: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_multiple_lines: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_internet: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_online_security: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_online_backup: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_device_protection: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_tech_support: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_streaming_tv: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_streaming_movies: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    has_streaming_music: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    target_churn: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    feature_schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    feature_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
