"""Network endpoints."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from backend.app.api.dependencies import PaginationParams, get_pagination
from backend.app.api.errors import AppError
from backend.app.core.network_series import (
    read_fragment_series,
    read_fragment_series_collection,
)
from backend.app.db.repositories import network
from backend.app.db.session import get_db
from backend.app.schemas.common import Page
from backend.app.schemas.network import (
    FragmentDetail, FragmentPage, FragmentSeries, FragmentSeriesCollection,
    NetworkSummary, PredictionRunDetail, PredictionRunPage, SourceFileListItem,
)

router = APIRouter(prefix="/network", tags=["network"])


@router.get("/source-files", response_model=list[SourceFileListItem])
def source_files(db: Session = Depends(get_db)):
    """List catalogued files and their observed fragment time range."""
    return network.list_source_files(db)


@router.get("/fragment-series", response_model=FragmentSeries)
def fragment_series(fragment_id: str, kpi: str, db: Session = Depends(get_db)):
    """Read a numeric KPI for one fragment identified by its complete ID."""
    fragment = network.get_fragment_metadata(db, fragment_id)
    if fragment is None:
        raise AppError("Fragment not found", code="not_found", status_code=404)
    return read_fragment_series(fragment, kpi)


@router.get(
    "/fragment-series/all",
    response_model=FragmentSeriesCollection,
    summary="Read all numeric KPI series for a network fragment",
)
def fragment_series_all(fragment_id: str, db: Session = Depends(get_db)):
    """Read all numeric KPI series in one source-file pass."""
    fragment = network.get_fragment_metadata(db, fragment_id)
    if fragment is None:
        raise AppError("Fragment not found", code="not_found", status_code=404)
    return read_fragment_series_collection(fragment)


@router.get("/summary", response_model=NetworkSummary, summary="Get network summary")
def summary(db: Session = Depends(get_db)):
    """Return counts of datasets, source files, fragments, and predicted
    anomalies and fragments with predictions, plus the fragment count by dataset split.
    """
    return network.get_summary(db)


@router.get("/fragments", response_model=FragmentPage, summary="List network fragments")
def fragments(
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    split: Annotated[
        str | None, Query(description="Dataset split (train, validation, or test).")
    ] = None,
    is_anomaly: Annotated[
        bool | None,
        Query(description="Filter by the latest prediction, excluding fragments without a prediction."),
    ] = None,
    file_path: Annotated[str | None, Query(description="Exact source file path.")] = None,
    search: Annotated[
        str | None, Query(description="Case-insensitive substring of the fragment ID.")
    ] = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    db: Session = Depends(get_db),
) -> FragmentPage:
    """Return a page of fragments, their split, and the latest prediction
    when available. The total counts all fragments matching the filters.
    """
    if any(value is not None and (value.tzinfo is None or value.utcoffset() is None)
           for value in (start_time, end_time)):
        raise AppError("Time bounds must include a timezone", "invalid_time", 422)
    if start_time is not None and end_time is not None and start_time >= end_time:
        raise AppError("start_time must precede end_time", "invalid_time", 422)
    items, total = network.list_fragments(
        db, pagination.limit, pagination.offset, split, is_anomaly, file_path, search,
        start_time, end_time,
    )
    return Page.create(items, total, pagination.limit, pagination.offset)


@router.get(
    "/fragments/{fragment_id:path}",
    response_model=FragmentDetail,
    summary="Get a network fragment",
    responses={404: {"description": "The fragment ID does not exist."}},
)
def fragment_detail(
    fragment_id: Annotated[str, Path(description="Full fragment ID, which may contain slashes.")],
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    db: Session = Depends(get_db),
):
    """Return fragment metadata, its source file, its latest prediction if
    available, and a page of prediction history ordered newest first.
    """
    result = network.get_fragment(db, fragment_id, pagination.limit, pagination.offset)
    if result is None:
        raise AppError("Fragment not found", code="not_found", status_code=404)
    return result


@router.get(
    "/prediction-runs",
    response_model=PredictionRunPage,
    summary="List network prediction runs",
)
def prediction_runs(
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    db: Session = Depends(get_db),
) -> PredictionRunPage:
    """Return a page of network prediction runs ordered newest first,
    including each run's status and outcome counts.
    """
    items, total = network.list_prediction_runs(db, pagination.limit, pagination.offset)
    return Page.create(items, total, pagination.limit, pagination.offset)


@router.get(
    "/prediction-runs/{run_id}",
    response_model=PredictionRunDetail,
    summary="Get a network prediction run",
    responses={404: {"description": "The run ID does not exist."}},
)
def prediction_run(
    run_id: Annotated[UUID, Path(description="UUID of the network prediction run.")],
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    db: Session = Depends(get_db),
):
    """Return run details and a page of per-fragment outcomes, including
    error messages when available.
    """
    result = network.get_prediction_run(db, run_id, pagination.limit, pagination.offset)
    if result is None:
        raise AppError("Prediction run not found", code="not_found", status_code=404)
    return result
