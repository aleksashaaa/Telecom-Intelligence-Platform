"""Responses for the customer ETL audit."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.app.schemas.common import Page


class ImportBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    batch_id: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    mode: str
    source_files: dict[str, Any]
    row_counts: dict[str, Any]
    notes: str | None
    issue_count: int = 0


class EtlIssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    issue_id: int
    batch_id: str
    issue_type: str
    customer_id: str | None
    field_name: str | None
    source_value: str | None
    other_value: str | None
    details: dict[str, Any]
    created_at: datetime


ImportBatchPage = Page[ImportBatchResponse]
EtlIssuePage = Page[EtlIssueResponse]
