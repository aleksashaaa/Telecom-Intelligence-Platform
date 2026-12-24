"""Dashboard summary response schemas."""

from datetime import datetime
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


class DashboardSummary(BaseModel):
    total_customers: int = Field(ge=0)
    high_risk_customers: int = Field(ge=0)
    high_risk_share: float = Field(ge=0, le=1)
    last_prediction_run: LastPredictionRun | None
    last_etl_batch: LastEtlBatch | None
