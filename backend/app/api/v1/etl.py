"""Read-only routes for the customer ETL audit."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.api.dependencies import PaginationParams, get_pagination
from backend.app.db.repositories import etl
from backend.app.db.session import get_db
from backend.app.schemas.etl import EtlIssuePage, ImportBatchPage, ImportBatchResponse

router = APIRouter(prefix="/etl", tags=["etl"])


@router.get("/batches", summary="List customer import batches")
def batches(
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    db: Session = Depends(get_db),
) -> ImportBatchPage:
    """Return recent batches with source files, row counts, notes and issue counts."""
    rows, total = etl.list_batches(db, pagination.limit, pagination.offset)
    items = [
        ImportBatchResponse.model_validate(batch).model_copy(update={"issue_count": issue_count})
        for batch, issue_count in rows
    ]
    return ImportBatchPage.create(items, total, pagination.limit, pagination.offset)


@router.get("/issues", summary="List customer data quality issues")
def issues(
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    batch_id: Annotated[str | None, Query(description="Exact import batch ID.")] = None,
    issue_type: Annotated[str | None, Query(description="Exact recorded issue type.")] = None,
    db: Session = Depends(get_db),
) -> EtlIssuePage:
    """Return recorded data quality issues and their diagnostic details."""
    items, total = etl.list_issues(db, pagination.limit, pagination.offset, batch_id, issue_type)
    return EtlIssuePage.create(items, total, pagination.limit, pagination.offset)
