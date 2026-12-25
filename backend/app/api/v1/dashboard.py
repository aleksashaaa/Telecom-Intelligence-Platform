"""Dashboard summary endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.db.repositories import dashboard
from backend.app.db.session import get_db
from backend.app.schemas.dashboard import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(db: Session = Depends(get_db)) -> DashboardSummary:
    """Return overview counts, current high-risk predictions, recent anomalies and activity."""
    return dashboard.get_summary(db)
