"""Aggregated read queries for the dashboard."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.models.core import Customer
from backend.app.db.models.ml import ChurnPrediction, PredictionRun
from backend.app.db.models.staging import ImportBatch


def get_summary(db: Session) -> dict:
    total_customers = db.scalar(select(func.count()).select_from(Customer)) or 0
    high_risk_customers = (
        db.scalar(
            select(func.count())
            .select_from(ChurnPrediction)
            .where(ChurnPrediction.risk_level == "High")
        )
        or 0
    )
    last_prediction_run = db.scalar(
        select(PredictionRun)
        .order_by(PredictionRun.started_at.desc(), PredictionRun.run_id.desc())
        .limit(1)
    )
    last_etl_batch = db.scalar(
        select(ImportBatch)
        .order_by(ImportBatch.started_at.desc(), ImportBatch.batch_id.desc())
        .limit(1)
    )
    return {
        "total_customers": total_customers,
        "high_risk_customers": high_risk_customers,
        "high_risk_share": (
            high_risk_customers / total_customers if total_customers else 0.0
        ),
        "last_prediction_run": last_prediction_run,
        "last_etl_batch": last_etl_batch,
    }
