"""Shared constants for the churn ML pipeline."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = PROJECT_ROOT / "ml" / "artifacts"
SPLITS_DIR = PROJECT_ROOT / "data" / "processed" / "splits"
MODEL_PATH = ARTIFACT_DIR / "churn_model.pkl"
METADATA_PATH = ARTIFACT_DIR / "churn_model.json"
COEFFICIENTS_PATH = PROJECT_ROOT / "data" / "processed" / "pricing_coefficients.json"

MODEL_ID = "churn_model"
MODEL_NAME = "Telco Churn Model"
MLFLOW_MODEL_NAME = "telco_churn"
MLFLOW_EXPERIMENT = "telco_churn"


def mlflow_tracking_uri() -> str:
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
    return os.getenv("MLFLOW_TRACKING_URI", (PROJECT_ROOT / "mlruns").as_uri())


TARGET_COLUMN = "target_churn"
ID_COLUMN = "customer_id"
FEATURE_SCHEMA_VERSION = "v2"
PREPROCESSING_VERSION = "sklearn-column-transformer-v1"

CATEGORICAL_FEATURES = [
    "gender",
    "contract_type",
    "payment_method",
    "internet_service_type",
]

# Risk bands for the CSR UI. Documented so the UI and the API agree.
RISK_THRESHOLDS = {"low": 0.30, "medium": 0.60}


def risk_level(probability: float) -> str:
    if probability < RISK_THRESHOLDS["low"]:
        return "Low"
    if probability < RISK_THRESHOLDS["medium"]:
        return "Medium"
    return "High"
