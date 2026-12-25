"""Read mappings for existing network tables."""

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


class Dataset(Base):
    """Imported network dataset and provenance."""

    __tablename__ = "datasets"
    __table_args__ = {"schema": "network"}

    dataset_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    dataset_metadata: Mapped[dict[str, object]] = mapped_column(
        "metadata", JSONB, nullable=False
    )
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class SourceFile(Base):
    """Source file and dataset split information."""

    __tablename__ = "source_files"
    __table_args__ = {"schema": "network"}

    file_path: Mapped[str] = mapped_column(String(255), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(100), nullable=False)
    scenario: Mapped[str | None] = mapped_column(String(150), nullable=True)
    sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    n_windows: Mapped[int] = mapped_column(Integer, nullable=False)
    split: Mapped[str] = mapped_column(String(12), nullable=False)
    split_seed: Mapped[int] = mapped_column(Integer, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class Fragment(Base):
    """Metadata for a network time window."""

    __tablename__ = "fragments"
    __table_args__ = {"schema": "network"}

    fragment_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(100), nullable=False)
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sampling_rate_hz: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    num_timesteps: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    application: Mapped[str | None] = mapped_column(String(100), nullable=True)
    zone: Mapped[str | None] = mapped_column(String(100), nullable=True)
    mobility: Mapped[str | None] = mapped_column(String(100), nullable=True)
    congestion: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_when: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class PredictionRun(Base):
    """Batch run of network predictions."""

    __tablename__ = "prediction_runs"
    __table_args__ = {"schema": "network"}

    run_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    model_version_id: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    total_fragments: Mapped[int] = mapped_column(Integer, nullable=False)
    processed: Mapped[int] = mapped_column(Integer, nullable=False)
    skipped: Mapped[int] = mapped_column(Integer, nullable=False)
    failed: Mapped[int] = mapped_column(Integer, nullable=False)
    triggered_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class FragmentPrediction(Base):
    """Current anomaly prediction for a fragment."""

    __tablename__ = "fragment_predictions"
    __table_args__ = {"schema": "network"}

    fragment_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    model_version_id: Mapped[str] = mapped_column(String(50), nullable=False)
    anomaly_score: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, nullable=False)
    threshold: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    trigger_reason: Mapped[str] = mapped_column(String(30), nullable=False)
    feature_schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    preprocessing_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class FragmentPredictionHistory(Base):
    """Historical anomaly prediction for a fragment."""

    __tablename__ = "fragment_prediction_history"
    __table_args__ = {"schema": "network"}

    prediction_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    fragment_id: Mapped[str] = mapped_column(String(120), nullable=False)
    model_version_id: Mapped[str] = mapped_column(String(50), nullable=False)
    anomaly_score: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, nullable=False)
    threshold: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    trigger_reason: Mapped[str] = mapped_column(String(30), nullable=False)
    feature_schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    preprocessing_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class PredictionRunItem(Base):
    """Outcome for one fragment in a prediction run."""

    __tablename__ = "prediction_run_items"
    __table_args__ = {"schema": "network"}

    run_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    fragment_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    trigger_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
