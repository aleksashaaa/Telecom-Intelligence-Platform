"""Promote model versions while keeping MLflow aliases in sync."""

import json
import logging
import os
from urllib.request import Request, urlopen

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.app.api.errors import AppError
from backend.app.db.models.ml import Model, ModelVersion

logger = logging.getLogger(__name__)


def _set_alias(model_name: str, alias: str, version: str | None) -> None:
    uri = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000").rstrip("/")
    payload = {"name": model_name, "alias": alias}
    if version is not None:
        payload["version"] = version
    request = Request(
        f"{uri}/api/2.0/mlflow/registered-models/alias",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST" if version is not None else "DELETE",
    )
    with urlopen(request, timeout=5):
        pass


def promote_champion(db: Session, model: Model, version_id: str) -> None:
    """Serialize promotions per family and restore aliases if the transaction fails."""
    db.execute(select(Model.model_id).where(Model.model_id == model.model_id).with_for_update())
    selected = db.get(ModelVersion, version_id, populate_existing=True)
    if selected is None or selected.model_id != model.model_id:
        raise AppError("Model version not found", "model_version_not_found", 404)
    if selected.alias == "champion" and selected.is_active:
        return
    previous = db.scalars(select(ModelVersion).where(
        ModelVersion.model_id == model.model_id, ModelVersion.alias == "champion"
    )).first()
    old_version = previous.mlflow_version if previous else None
    changes: list[tuple[str, str | None]] = []
    try:
        if selected.mlflow_version is not None or old_version is not None:
            _set_alias(model.mlflow_model_name, "champion", selected.mlflow_version)
            changes.append(("champion", old_version))
        if selected.alias == "candidate" and selected.mlflow_version is not None:
            _set_alias(model.mlflow_model_name, "candidate", None)
            changes.append(("candidate", selected.mlflow_version))
        db.execute(update(ModelVersion).where(
            ModelVersion.model_id == model.model_id, ModelVersion.alias == "champion",
            ModelVersion.model_version_id != version_id,
        ).values(alias=None, is_active=False))
        db.execute(update(ModelVersion).where(ModelVersion.model_version_id == version_id).values(
            alias="champion", is_active=True, activated_when=func.now(),
        ))
        db.commit()
    except Exception as exc:
        db.rollback()
        try:
            for alias, old in reversed(changes):
                _set_alias(model.mlflow_model_name, alias, old)
        except Exception as restore_exc:
            logger.exception("Could not restore MLflow aliases")
            raise AppError("MLflow aliases require reconciliation", "registry_reconciliation_required", 502) from restore_exc
        logger.exception("Model promotion failed")
        raise AppError("Model promotion failed", "promotion_failed", 502) from exc
