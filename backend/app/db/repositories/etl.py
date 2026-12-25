"""Read import batches and data quality issues."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.models.staging import EtlIssue, ImportBatch
from backend.app.db.repositories.query_utils import count_query_rows


def list_batches(db: Session, limit: int, offset: int):
    issue_count = (
        select(func.count())
        .select_from(EtlIssue)
        .where(EtlIssue.batch_id == ImportBatch.batch_id)
        .scalar_subquery()
    )
    total = db.scalar(select(func.count()).select_from(ImportBatch)) or 0
    rows = db.execute(
        select(ImportBatch, issue_count)
        .order_by(ImportBatch.started_at.desc(), ImportBatch.batch_id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return rows, total


def list_issues(
    db: Session, limit: int, offset: int, batch_id: str | None, issue_type: str | None,
):
    query = select(EtlIssue)
    if batch_id is not None:
        query = query.where(EtlIssue.batch_id == batch_id)
    if issue_type is not None:
        query = query.where(EtlIssue.issue_type == issue_type)
    total = count_query_rows(db, query)
    items = db.scalars(
        query.order_by(EtlIssue.created_at.desc(), EtlIssue.issue_id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return items, total
