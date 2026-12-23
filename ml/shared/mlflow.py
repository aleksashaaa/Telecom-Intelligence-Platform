"""Shared MLflow tracking and alias helpers."""

from __future__ import annotations

import logging
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def mlflow_tracking_uri() -> str:
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
    return os.getenv("MLFLOW_TRACKING_URI", (PROJECT_ROOT / "mlruns").as_uri())


def set_mlflow_alias(model_name: str, alias: str, mlflow_version: str | None,) -> None:
    """Set or remove an MLflow alias."""
    import mlflow
    from mlflow import MlflowClient

    mlflow.set_tracking_uri(mlflow_tracking_uri())
    client = MlflowClient()
    if mlflow_version is None:
        client.delete_registered_model_alias(model_name, alias)
        logging.info("removed MLflow alias %s for %s", alias, model_name)
    else:
        client.set_registered_model_alias(model_name, alias, mlflow_version)
        logging.info("MLflow alias %s -> %s", alias, mlflow_version)
