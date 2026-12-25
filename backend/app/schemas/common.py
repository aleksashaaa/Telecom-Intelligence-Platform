"""Common schemas and types shared across domains."""

from enum import Enum
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """Generic paginated response.

    Usage:
        CustomerPage = Page[CustomerListItem]
        return Page.create(items, total, limit, offset)
    """

    items: list[T] = Field(description="List of items on this page")
    total: int = Field(ge=0, description="Total number of items across all pages")
    limit: int = Field(ge=1, le=200, description="Maximum items per page")
    offset: int = Field(ge=0, description="Number of items skipped")

    @classmethod
    def create(cls, items: list[T], total: int, limit: int, offset: int) -> "Page[T]":
        """Convenience factory method for creating paginated responses.

        Args:
            items: List of items for current page
            total: Total count across all pages
            limit: Max items per page
            offset: Items skipped

        Returns:
            Page instance with provided data
        """
        return cls(items=items, total=total, limit=limit, offset=offset)


class PredictionDomain(str, Enum):
    """Supported prediction domains."""

    CUSTOMERS = "customers"
    NETWORK = "network"


PREDICTION_MODEL_IDS = {
    PredictionDomain.CUSTOMERS: "churn_model",
    PredictionDomain.NETWORK: "network_anomaly",
}


class RiskLevel(str, Enum):
    """Churn risk levels."""

    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class CustomerStatus(str, Enum):
    """Customer lifecycle status."""

    CHURNED = "Churned"
    STAYED = "Stayed"
    JOINED = "Joined"


class JobStatus(str, Enum):
    """Prediction job execution status."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
