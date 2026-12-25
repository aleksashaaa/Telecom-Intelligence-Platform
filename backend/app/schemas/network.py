"""Responses for network metadata and predictions."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from backend.app.schemas.common import Page


class NetworkSummary(BaseModel):
    datasets: int
    source_files: int
    fragments: int
    predicted_fragments: int
    anomalies: int
    fragments_by_split: dict[str, int]


class SourceFileListItem(BaseModel):
    file_path: str
    scenario: str | None
    split: str
    n_windows: int
    start_time: datetime | None
    end_time: datetime | None


class KPIPoint(BaseModel):
    timestamp: datetime
    value: float | None


class FragmentSeries(BaseModel):
    fragment_id: str
    kpi: str
    points: list[KPIPoint]


class FragmentSeriesCollection(BaseModel):
    fragment_id: str
    timestamps: list[datetime]
    series: dict[str, list[float | None]]
    ground_truth: "FragmentGroundTruth"


class FragmentGroundTruth(BaseModel):
    anomaly_exists: bool
    anomaly_type: str
    duration_start: int | None
    duration_end: int | None


class FragmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    fragment_id: str
    dataset_id: str
    file_path: str
    chunk_index: int
    start_time: datetime
    end_time: datetime
    sampling_rate_hz: int
    num_timesteps: int
    application: str | None
    zone: str | None
    mobility: str | None
    congestion: str | None
    created_when: datetime


class SourceFileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    file_path: str
    dataset_id: str
    scenario: str | None
    sha256: str
    n_windows: int
    split: str
    split_seed: int
    imported_at: datetime


class FragmentPredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model_version_id: str
    anomaly_score: Decimal
    is_anomaly: bool
    threshold: Decimal
    trigger_reason: str
    feature_schema_version: str
    preprocessing_version: str | None
    predicted_at: datetime


class FragmentHistoryItem(FragmentPredictionResponse):
    prediction_id: int
    run_id: UUID


FragmentHistoryPage = Page[FragmentHistoryItem]


class FragmentListItem(BaseModel):
    fragment: FragmentResponse
    split: str
    prediction: FragmentPredictionResponse | None


FragmentPage = Page[FragmentListItem]


class FragmentDetail(BaseModel):
    fragment: FragmentResponse
    source_file: SourceFileResponse
    prediction: FragmentPredictionResponse | None
    history: FragmentHistoryPage


class PredictionRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: UUID
    model_version_id: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    total_fragments: int
    processed: int
    skipped: int
    failed: int
    triggered_by: str | None
    notes: str | None


class PredictionRunItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    fragment_id: str
    status: str
    trigger_reason: str | None
    error_message: str | None
    processed_at: datetime


PredictionRunPage = Page[PredictionRunResponse]


class PredictionRunDetail(BaseModel):
    run: PredictionRunResponse
    items: list[PredictionRunItemResponse]
    total: int
    limit: int
    offset: int
