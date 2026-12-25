"""Model registry and prediction run endpoints."""

import json
import math
import os
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.api.dependencies import PaginationParams, get_pagination
from backend.app.api.errors import AppError
from backend.app.db.models.ml import Model
from backend.app.db.repositories import models
from backend.app.db.session import get_db
from backend.app.schemas.common import PREDICTION_MODEL_IDS, PredictionDomain
from backend.app.schemas.models import (
    ChampionModelRequest,
    ModelPredictionRunPage,
    ModelResponse,
    PredictionRunSortField,
    RunSortDirection,
    ModelVersionResponse,
)

router = APIRouter(tags=["models"])
DEFAULT_ARTIFACTS_ROOT = Path(__file__).resolve().parents[4] / "ml" / "artifacts"


def read_training_report(directory: Path, version_id: str) -> dict[str, Any]:
    """Read versioned metadata for the selected algorithm."""
    versions_dir = (directory / "versions").resolve()
    report_path = (versions_dir / f"{version_id}.json").resolve()
    if report_path.parent != versions_dir:
        return {}
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(report, dict) or report.get("model_version_id") != version_id:
        return {}
    algorithm = report.get("algorithm")
    grouped_metrics = report.get("validation_metrics")
    if not isinstance(algorithm, str):
        return {}
    metrics = grouped_metrics.get(algorithm) if isinstance(grouped_metrics, dict) else None
    return {
        "algorithm": algorithm,
        "validation_metrics": {
            key: value for key, value in metrics.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value)
        } if isinstance(metrics, dict) else {},
    }


def describe_model(db: Session, model: Model) -> ModelResponse:
    root = Path(os.getenv("MODEL_ARTIFACTS_ROOT", str(DEFAULT_ARTIFACTS_ROOT)))
    domain = next(
        (domain for domain, model_id in PREDICTION_MODEL_IDS.items() if model_id == model.model_id),
        None,
    )
    directory = root / "network" if domain == PredictionDomain.NETWORK else root
    versions = [
        ModelVersionResponse.model_validate(version).model_copy(
            update=read_training_report(directory, version.model_version_id)
            if domain is not None else {}
        )
        for version in models.list_versions(db, model.model_id)
    ]
    return ModelResponse(
        model_id=model.model_id, name=model.name,
        model_type=model.model_type, domain=domain,
        versions=versions,
    )


def require_model(db: Session, model_id: str) -> Model:
    model = models.get_model(db, model_id)
    if model is None:
        raise AppError("Model not found", "model_not_found", 404)
    return model


@router.get("/models", summary="List models, versions and validation metrics")
def model_catalog(db: Session = Depends(get_db)) -> list[ModelResponse]:
    """Return registered model versions and any available local training metrics."""
    return [describe_model(db, model) for model in models.list_models(db)]


@router.get("/models/{model_id}", summary="Get model details")
def model_detail(model_id: str, db: Session = Depends(get_db)) -> ModelResponse:
    return describe_model(db, require_model(db, model_id))


@router.put("/models/{model_id}/champion", summary="Promote a model version to Champion")
def promote_model(
    model_id: str, request: ChampionModelRequest, db: Session = Depends(get_db),
) -> ModelResponse:
    """Promote a version for standard predictions."""
    model = require_model(db, model_id)
    if model.model_id not in PREDICTION_MODEL_IDS.values():
        raise AppError("Model is not used by prediction jobs", "unsupported_model", 422)
    from backend.app.core.model_promotion import promote_champion
    promote_champion(db, model, request.model_version_id)
    return describe_model(db, model)


@router.get("/prediction-runs", summary="List prediction runs by domain")
def prediction_runs(
    domain: PredictionDomain,
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
    status: Annotated[str | None, Query(max_length=10)] = None,
    model_version_id: Annotated[str | None, Query(max_length=50)] = None,
    sort_by: PredictionRunSortField | None = None,
    sort_order: RunSortDirection | None = None,
    db: Session = Depends(get_db),
) -> ModelPredictionRunPage:
    """Return a page of customer or network runs with model and outcome counts."""
    items, total = models.list_prediction_runs(
        db,
        domain,
        pagination.limit,
        pagination.offset,
        status=status,
        model_version_id=model_version_id,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return ModelPredictionRunPage(items=items, total=total, limit=pagination.limit, offset=pagination.offset)
