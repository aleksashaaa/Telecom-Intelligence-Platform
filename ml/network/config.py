"""Shared constants for the network anomaly ML pipeline.

The parquet feature contract lives in ``etl.network.config`` and is re-exported
here so ETL validation and ML use exactly the same 187 feature names.
"""

from __future__ import annotations

from pathlib import Path

from etl.network.config import (
    ALL_COLUMNS,
    DATASET_ID,
    DEFAULT_INPUT,
    DEFAULT_SPLITS_DIR,
    EXPECTED_ANOMALIES,
    EXPECTED_FRAGMENTS,
    EXPECTED_SOURCE_FILES,
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    METADATA_COLUMNS,
    NON_FEATURE_COLUMNS,
    NUM_TIMESTEPS,
    RAW_SOURCE_ROOT,
    SAMPLING_RATE_HZ,
    SPLIT_NAMES,
    SPLIT_SEED,
    TARGET_COLUMN,
    WINDOW_KEY,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ARTIFACT_DIR = PROJECT_ROOT / "ml" / "artifacts" / "network"
SPLITS_DIR = DEFAULT_SPLITS_DIR
MODEL_PATH = ARTIFACT_DIR / "network_anomaly.pkl"
METADATA_PATH = ARTIFACT_DIR / "network_anomaly.json"

MODEL_ID = "network_anomaly"
MODEL_NAME = "TelecomTS Network Anomaly Model"
MLFLOW_MODEL_NAME = "network_anomaly"
MLFLOW_EXPERIMENT = "network_anomaly"
PREPROCESSING_VERSION = "sklearn-pipeline-v2"

RANDOM_STATE = 42
N_FOLDS = 5
MIN_FOLD_POSITIVES = 1
TARGET_FPR = 0.01
SEARCH_ITERATIONS = 8
SELECTION_METRIC = "average_precision"
THRESHOLD_METRIC = "recall_at_target_fpr"

# Reported but not used as a label; keeps evaluation notebooks explicit.
ANOMALY_TYPE_COLUMN = "anomaly_type"
