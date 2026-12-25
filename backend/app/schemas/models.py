"""Model registry and prediction run responses."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.app.schemas.common import Page, PredictionDomain

PredictionRunSortField = Literal[
    "started_at",
    "model_version_id",
    "status",
    "total_inputs",
    "processed",
    "skipped",
    "failed",
]
RunSortDirection = Literal["asc", "desc"]


class ModelVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model_version_id: str
    alias: str | None
    is_active: bool
    mlflow_version: str | None
    mlflow_run_id: str | None
    feature_version: str
    preprocessing_version: str | None
    created_when: datetime
    algorithm: str | None = None
    validation_metrics: dict[str, float] = Field(default_factory=dict)


class ModelResponse(BaseModel):
    model_id: str
    name: str
    model_type: str
    domain: PredictionDomain | None
    versions: list[ModelVersionResponse]


class ChampionModelRequest(BaseModel):
    model_version_id: str = Field(min_length=1, max_length=50)


class ModelPredictionRun(BaseModel):
    run_id: UUID
    model_version_id: str
    started_at: datetime
    status: str
    total_inputs: int
    processed: int
    skipped: int
    failed: int


ModelPredictionRunPage = Page[ModelPredictionRun]
