"""Read mappings for existing ml tables."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CHAR,
    DateTime,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db.models.base import Base


class Model(Base):
    """Registered model metadata."""

    __tablename__ = "models"
    __table_args__ = {"schema": "ml"}

    model_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_type: Mapped[str] = mapped_column(String(50), nullable=False)
    mlflow_model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_when: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class ModelVersion(Base):
    """Model version and MLflow registry metadata."""

    __tablename__ = "model_versions"
    __table_args__ = {"schema": "ml"}

    model_version_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    model_id: Mapped[str] = mapped_column(String(50), nullable=False)
    mlflow_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    mlflow_run_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    feature_version: Mapped[str] = mapped_column(String(50), nullable=False)
    preprocessing_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    feature_list: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    alias: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    activated_when: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_when: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class ChurnPrediction(Base):
    """Current churn prediction for a customer."""

    __tablename__ = "churn_predictions"
    __table_args__ = {"schema": "ml"}

    customer_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    model_version_id: Mapped[str] = mapped_column(String(50), nullable=False)
    feature_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    churn_probability: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(10), nullable=False)
    trigger_reason: Mapped[str] = mapped_column(String(30), nullable=False)
    feature_schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    preprocessing_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class ChurnPredictionHistory(Base):
    """Historical churn prediction for a customer."""

    __tablename__ = "churn_prediction_history"
    __table_args__ = {"schema": "ml"}

    prediction_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(20), nullable=False)
    model_version_id: Mapped[str] = mapped_column(String(50), nullable=False)
    feature_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    churn_probability: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(10), nullable=False)
    trigger_reason: Mapped[str] = mapped_column(String(30), nullable=False)
    feature_schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    preprocessing_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class PredictionRun(Base):
    """Batch run of customer predictions."""

    __tablename__ = "prediction_runs"
    __table_args__ = {"schema": "ml"}

    run_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    model_version_id: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    total_customers: Mapped[int] = mapped_column(Integer, nullable=False)
    processed: Mapped[int] = mapped_column(Integer, nullable=False)
    skipped: Mapped[int] = mapped_column(Integer, nullable=False)
    failed: Mapped[int] = mapped_column(Integer, nullable=False)
    triggered_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class PredictionRunItem(Base):
    """Outcome for one customer in a prediction run."""

    __tablename__ = "prediction_run_items"
    __table_args__ = {"schema": "ml"}

    run_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    trigger_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
