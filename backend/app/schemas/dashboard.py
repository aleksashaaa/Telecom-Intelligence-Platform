"""Dashboard summary response schemas."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LastPredictionRun(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: UUID
    model_version_id: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    total_customers: int
    processed: int
    skipped: int
    failed: int


class LastEtlBatch(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    batch_id: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    mode: str
    notes: str | None


class HighRiskPrediction(BaseModel):
    customer_id: str
    churn_probability: Decimal
    predicted_at: datetime


class RecentAnomaly(BaseModel):
    fragment_id: str
    start_time: datetime
    anomaly_score: Decimal
    predicted_at: datetime


class LastNetworkRun(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    started_at: datetime
    status: str
    total_fragments: int
    processed: int


class DashboardSummary(BaseModel):
    total_customers: int = Field(ge=0)
    high_risk_customers: int = Field(ge=0)
    risk_counts: dict[str, int]
    without_prediction: int = Field(ge=0)
    high_risk_share: float = Field(ge=0, le=1)
    last_prediction_run: LastPredictionRun | None
    last_etl_batch: LastEtlBatch | None
    high_risk_predictions: list[HighRiskPrediction]
    recent_anomalies: list[RecentAnomaly]
    last_network_run: LastNetworkRun | None
