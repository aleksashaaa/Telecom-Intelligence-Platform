"""Reusable FastAPI dependencies."""

from typing import Annotated

from fastapi import Query
from pydantic import BaseModel


class PaginationParams(BaseModel):
    """Standard pagination parameters."""

    limit: int = 50
    offset: int = 0

    def to_dict(self) -> dict[str, int]:
        return {"limit": self.limit, "offset": self.offset}


def get_pagination(
    limit: Annotated[int, Query(ge=1, le=200, description="Maximum items per page")] = 50,
    offset: Annotated[int, Query(ge=0, description="Number of items to skip")] = 0,
) -> PaginationParams:
    """Dependency for standard pagination parameters.

    Args:
        limit: Maximum number of items to return (1-200)
        offset: Number of items to skip for pagination

    Returns:
        PaginationParams with validated limit and offset
    """
    return PaginationParams(limit=limit, offset=offset)
