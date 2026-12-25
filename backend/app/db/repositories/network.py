"""Read queries for network metadata and prediction runs."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.models.network import (
    Dataset, Fragment, FragmentPrediction, FragmentPredictionHistory,
    PredictionRun, PredictionRunItem, SourceFile,
)
from backend.app.db.repositories.query_utils import count_query_rows


def get_summary(db: Session):
    split_rows = db.execute(
        select(SourceFile.split, func.count(Fragment.fragment_id))
        .join(Fragment, Fragment.file_path == SourceFile.file_path)
        .group_by(SourceFile.split)
    ).all()
    return {
        "datasets": db.scalar(select(func.count()).select_from(Dataset)) or 0,
        "source_files": db.scalar(select(func.count()).select_from(SourceFile)) or 0,
        "fragments": db.scalar(select(func.count()).select_from(Fragment)) or 0,
        "predicted_fragments": db.scalar(
            select(func.count()).select_from(FragmentPrediction)
        ) or 0,
        "anomalies": db.scalar(
            select(func.count()).select_from(FragmentPrediction)
            .where(FragmentPrediction.is_anomaly.is_(True))
        ) or 0,
        "fragments_by_split": dict(split_rows),
    }


def list_fragments(db: Session, limit: int, offset: int, split: str | None,
                   is_anomaly: bool | None, file_path: str | None, search: str | None,
                   start_time=None, end_time=None):
    query = (
        select(Fragment, SourceFile.split, FragmentPrediction)
        .join(SourceFile, Fragment.file_path == SourceFile.file_path)
        .outerjoin(FragmentPrediction, Fragment.fragment_id == FragmentPrediction.fragment_id)
    )
    if split is not None:
        query = query.where(SourceFile.split == split)
    if is_anomaly is not None:
        query = query.where(FragmentPrediction.is_anomaly.is_(is_anomaly))
    if file_path is not None:
        query = query.where(Fragment.file_path == file_path)
    if search:
        query = query.where(Fragment.fragment_id.icontains(search, autoescape=True))
    if start_time is not None:
        query = query.where(Fragment.end_time >= start_time)
    if end_time is not None:
        query = query.where(Fragment.start_time < end_time)
    total = count_query_rows(db, query)
    rows = db.execute(query.order_by(Fragment.start_time, Fragment.fragment_id).limit(limit).offset(offset)).all()
    return [{"fragment": f, "split": split_name, "prediction": p}
            for f, split_name, p in rows], total


def list_source_files(db: Session):
    return db.execute(
        select(SourceFile.file_path, SourceFile.scenario, SourceFile.split,
               SourceFile.n_windows, func.min(Fragment.start_time).label("start_time"),
               func.max(Fragment.end_time).label("end_time"))
        .outerjoin(Fragment, Fragment.file_path == SourceFile.file_path)
        .group_by(SourceFile.file_path)
        .order_by(SourceFile.file_path)
    ).mappings().all()


def get_fragment_metadata(db: Session, fragment_id: str):
    return db.get(Fragment, fragment_id)


def get_fragment(db: Session, fragment_id: str, limit: int, offset: int):
    row = db.execute(
        select(Fragment, SourceFile, FragmentPrediction)
        .join(SourceFile, Fragment.file_path == SourceFile.file_path)
        .outerjoin(FragmentPrediction, Fragment.fragment_id == FragmentPrediction.fragment_id)
        .where(Fragment.fragment_id == fragment_id)
    ).one_or_none()
    if row is None:
        return None
    fragment, source_file, prediction = row
    query = select(FragmentPredictionHistory).where(
        FragmentPredictionHistory.fragment_id == fragment_id
    )
    total = count_query_rows(db, query)
    history = db.scalars(
        query.order_by(FragmentPredictionHistory.predicted_at.desc(),
                       FragmentPredictionHistory.prediction_id.desc())
        .limit(limit).offset(offset)
    ).all()
    return {"fragment": fragment, "source_file": source_file, "prediction": prediction,
            "history": {"items": history, "total": total, "limit": limit, "offset": offset}}


def list_prediction_runs(db: Session, limit: int, offset: int):
    total = db.scalar(select(func.count()).select_from(PredictionRun)) or 0
    runs = db.scalars(
        select(PredictionRun)
        .order_by(PredictionRun.started_at.desc(), PredictionRun.run_id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return runs, total


def get_prediction_run(db: Session, run_id: UUID, limit: int, offset: int):
    run = db.get(PredictionRun, run_id)
    if run is None:
        return None
    query = select(PredictionRunItem).where(PredictionRunItem.run_id == run_id)
    total = count_query_rows(db, query)
    items = db.scalars(
        query.order_by(PredictionRunItem.fragment_id).limit(limit).offset(offset)
    ).all()
    return {"run": run, "items": items, "total": total, "limit": limit, "offset": offset}
