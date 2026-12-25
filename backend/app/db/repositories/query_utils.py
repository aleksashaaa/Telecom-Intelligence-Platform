"""Shared query helpers for repositories."""

from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def count_query_rows(db: Session, query: Select[Any]) -> int:
    """Count all rows matching a query, ignoring ordering and pagination."""
    unpaged_query = query.order_by(None).limit(None).offset(None)
    count_query = select(func.count()).select_from(unpaged_query.subquery())
    return db.scalar(count_query) or 0
