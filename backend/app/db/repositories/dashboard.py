"""Aggregated read queries for the dashboard."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.models.core import Customer
from backend.app.db.models.ml import ChurnPrediction, PredictionRun
from backend.app.db.models.network import Fragment, FragmentPrediction
from backend.app.db.models.network import PredictionRun as NetworkPredictionRun
from backend.app.db.models.staging import ImportBatch


def get_summary(db: Session) -> dict:
    total_customers = db.scalar(select(func.count()).select_from(Customer)) or 0
    risk_counts = dict(
        db.execute(
            select(ChurnPrediction.risk_level, func.count()).group_by(
                ChurnPrediction.risk_level
            )
        ).all()
    )
    high_risk_customers = risk_counts.get("High", 0)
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
    high_risk_predictions = db.execute(
        select(ChurnPrediction.customer_id, ChurnPrediction.churn_probability,
               ChurnPrediction.predicted_at)
        .where(ChurnPrediction.risk_level == "High")
        .order_by(ChurnPrediction.churn_probability.desc(), ChurnPrediction.customer_id)
        .limit(5)
    ).mappings().all()
    recent_anomalies = db.execute(
        select(Fragment.fragment_id, Fragment.start_time, FragmentPrediction.anomaly_score,
               FragmentPrediction.predicted_at)
        .join(FragmentPrediction, Fragment.fragment_id == FragmentPrediction.fragment_id)
        .where(FragmentPrediction.is_anomaly.is_(True))
        .order_by(FragmentPrediction.predicted_at.desc(), Fragment.fragment_id)
        .limit(5)
    ).mappings().all()
    last_network_run = db.scalar(
        select(NetworkPredictionRun)
        .order_by(NetworkPredictionRun.started_at.desc(), NetworkPredictionRun.run_id.desc())
        .limit(1)
    )
    return {
        "total_customers": total_customers,
        "high_risk_customers": high_risk_customers,
        "risk_counts": {
            level: risk_counts.get(level, 0) for level in ("Low", "Medium", "High")
        },
        "without_prediction": total_customers - sum(risk_counts.values()),
        "high_risk_share": (
            high_risk_customers / total_customers if total_customers else 0.0
        ),
        "last_prediction_run": last_prediction_run,
        "last_etl_batch": last_etl_batch,
        "high_risk_predictions": high_risk_predictions,
        "recent_anomalies": recent_anomalies,
        "last_network_run": last_network_run,
    }
