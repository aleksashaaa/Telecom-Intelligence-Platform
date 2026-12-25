"""Read registered models, versions and prediction runs."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.models import ml, network
from backend.app.schemas.common import PredictionDomain
from backend.app.schemas.models import PredictionRunSortField, RunSortDirection


def list_models(db: Session):
    return db.scalars(select(ml.Model).order_by(ml.Model.model_id)).all()


def get_model(db: Session, model_id: str) -> ml.Model | None:
    return db.get(ml.Model, model_id)


def list_versions(db: Session, model_id: str):
    return db.scalars(
        select(ml.ModelVersion)
        .where(ml.ModelVersion.model_id == model_id)
        .order_by(ml.ModelVersion.created_when.desc(), ml.ModelVersion.model_version_id)
    ).all()


def list_prediction_runs(
    db: Session,
    domain: PredictionDomain,
    limit: int,
    offset: int,
    *,
    status: str | None = None,
    model_version_id: str | None = None,
    sort_by: PredictionRunSortField | None = None,
    sort_order: RunSortDirection | None = None,
):
    run = ml.PredictionRun if domain == PredictionDomain.CUSTOMERS else network.PredictionRun
    total_inputs = (
        ml.PredictionRun.total_customers
        if domain == PredictionDomain.CUSTOMERS
        else network.PredictionRun.total_fragments
    )
    conditions = []
    if status is not None:
        conditions.append(run.status == status)
    if model_version_id is not None:
        conditions.append(run.model_version_id == model_version_id)

    sort_columns = {
        "started_at": run.started_at,
        "model_version_id": run.model_version_id,
        "status": run.status,
        "total_inputs": total_inputs,
        "processed": run.processed,
        "skipped": run.skipped,
        "failed": run.failed,
    }
    total = db.scalar(
        select(func.count()).select_from(
            select(run.run_id).where(*conditions).subquery()
        )
    ) or 0
    query = (
        select(
            run.run_id, run.model_version_id, run.started_at, run.status,
            total_inputs.label("total_inputs"), run.processed, run.skipped, run.failed,
        )
        .where(*conditions)
    )
    if sort_by is None:
        query = query.order_by(run.started_at.desc(), run.run_id.desc())
    else:
        sort_column = sort_columns[sort_by]
        ordering = (
            sort_column.desc() if sort_order == "desc" else sort_column.asc()
        )
        query = query.order_by(ordering, run.run_id)
    rows = db.execute(query.limit(limit).offset(offset)).mappings().all()
    return rows, total
