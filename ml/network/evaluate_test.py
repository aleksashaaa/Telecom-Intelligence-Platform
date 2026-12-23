"""One-off audit of a trained network model on the held-out test split.

This is the only module that reads ``data/network/splits/test.parquet``.
It loads the chosen ``model_version_id`` artifact (or champion/latest via the
registry), computes ranking and threshold metrics, breaks recall down by
``anomaly_type`` for analysis, writes ``eval_<version>.json`` and never changes
the champion/candidate alias.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from etl.shared.db import get_engine, resolve_database_url
from ml.shared.sync_registry import get_champion, get_latest_version
from .config import (
    ALL_COLUMNS,
    ANOMALY_TYPE_COLUMN,
    ARTIFACT_DIR,
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    MODEL_ID,
    SPLITS_DIR,
    TARGET_COLUMN,
    TARGET_FPR,
    WINDOW_KEY,
)
from .cv import check_time_overlap
from .train import select_threshold, threshold_metrics

ANOMALY_TYPE_NORMAL = "none"


def validate_test_frame(frame: pd.DataFrame) -> None:
    if frame.empty:
        raise ValueError("Test split is empty")
    missing = [column for column in ALL_COLUMNS if column not in frame.columns]
    unexpected = [column for column in frame.columns if column not in set(ALL_COLUMNS)]
    if missing or unexpected:
        raise ValueError(
            "Test columns do not match the network contract: "
            f"missing={missing}, unexpected={unexpected}"
        )
    ids = frame[WINDOW_KEY].astype(str)
    if ids.duplicated().any() or (ids.str.len() == 0).any():
        raise ValueError(f"Test: {WINDOW_KEY} must be unique and non-empty")
    target = frame[TARGET_COLUMN]
    if target.isna().any() or not target.map(lambda value: value in (0, 1, True, False)).all():
        raise ValueError(f"Test: {TARGET_COLUMN} must contain binary labels")
    values = frame[list(FEATURE_COLUMNS)].to_numpy(dtype=np.float64)
    if not np.isfinite(values).all():
        raise ValueError("Test: features contain NaN/inf")
    check_time_overlap(frame.assign(_split="test"), "_split")


def resolve_version_id(
    version_id: str | None,
    database_url: str | None = None,
) -> str | None:
    if version_id:
        return version_id
    try:
        engine = get_engine(resolve_database_url(database_url))
    except Exception:
        logging.warning("database URL unavailable; using latest local artifact", exc_info=True)
        return None
    try:
        with engine.connect() as conn:
            row = get_champion(conn, MODEL_ID) or get_latest_version(conn, MODEL_ID)
            if row is not None:
                return str(row["model_version_id"])
    except Exception:
        logging.warning("could not query model registry; using latest local artifact", exc_info=True)
    finally:
        engine.dispose()
    return None


def load_artifact(
    version_id: str | None,
    output_dir: Path = ARTIFACT_DIR,
    database_url: str | None = None,
) -> tuple[Any, dict[str, Any], Path]:
    output_dir = Path(output_dir)
    resolved = resolve_version_id(version_id, database_url)
    if resolved is None:
        latest_metadata_path = output_dir / f"{MODEL_ID}.json"
        if not latest_metadata_path.exists():
            raise FileNotFoundError(
                f"No model version given and latest metadata not found: {latest_metadata_path}"
            )
        latest_metadata = json.loads(latest_metadata_path.read_text(encoding="utf-8"))
        resolved = str(latest_metadata["model_version_id"])
    else:
        latest_metadata = None

    versioned_metadata = output_dir / "versions" / f"{resolved}.json"
    versioned_model = output_dir / "versions" / f"{resolved}.pkl"
    if versioned_metadata.exists() and versioned_model.exists():
        metadata = json.loads(versioned_metadata.read_text(encoding="utf-8"))
        model = joblib.load(versioned_model)
        return model, metadata, versioned_model

    latest_model = output_dir / f"{MODEL_ID}.pkl"
    if latest_metadata is None:
        latest_metadata_path = output_dir / f"{MODEL_ID}.json"
        if latest_metadata_path.exists():
            latest_metadata = json.loads(latest_metadata_path.read_text(encoding="utf-8"))
        else:
            latest_metadata = {}
    if (
        latest_metadata.get("model_version_id") == resolved
        and latest_model.exists()
    ):
        model = joblib.load(latest_model)
        return model, latest_metadata, latest_model

    raise FileNotFoundError(
        f"No local artifact for version {resolved}. "
        "Train the model first: python -m ml.network.train"
    )


def anomaly_type_breakdown(
    frame: pd.DataFrame,
    probabilities: np.ndarray,
    threshold: float,
) -> dict[str, dict[str, Any]]:
    y = frame[TARGET_COLUMN].astype(bool).to_numpy()
    prediction = probabilities >= threshold
    types = frame[ANOMALY_TYPE_COLUMN].fillna(ANOMALY_TYPE_NORMAL).astype(str)
    breakdown: dict[str, dict[str, Any]] = {}
    for anomaly_type in sorted(types.unique()):
        mask = (types == anomaly_type).to_numpy()
        support = int(mask.sum())
        predicted = int((prediction & mask).sum())
        actual = int((y & mask).sum())
        entry: dict[str, Any] = {
            "support": support,
            "actual_positives": actual,
            "predicted_positives": predicted,
            "mean_score": float(np.mean(probabilities[mask])) if support else 0.0,
        }
        if anomaly_type == ANOMALY_TYPE_NORMAL:
            entry["false_positives"] = int((prediction & ~y & mask).sum())
            entry["false_positive_rate"] = (
                float(predicted / support) if support else 0.0
            )
        else:
            detected = int((prediction & mask).sum())
            entry["detected"] = detected
            entry["recall"] = float(detected / actual) if actual else 0.0
        breakdown[anomaly_type] = entry
    return breakdown


def evaluate_test(
    model: Any,
    metadata: dict[str, Any],
    test_frame: pd.DataFrame,
    target_fpr: float = TARGET_FPR,
) -> dict[str, Any]:
    validate_test_frame(test_frame)
    feature_list = list(metadata.get("feature_list") or FEATURE_COLUMNS)
    missing = [column for column in feature_list if column not in test_frame.columns]
    if missing:
        raise ValueError(f"Test split is missing model features: {missing}")
    if len(feature_list) != len(FEATURE_COLUMNS) or set(feature_list) != set(FEATURE_COLUMNS):
        raise ValueError("Model feature_list does not match the 187-feature contract")
    threshold = float(metadata["threshold"])
    probabilities = np.clip(
        model.predict_proba(test_frame[feature_list])[:, 1], 0.0, 1.0
    )
    y = test_frame[TARGET_COLUMN].astype(int).to_numpy()
    metrics = threshold_metrics(y, probabilities, threshold)
    optimal = select_threshold(y, probabilities, target_fpr)
    if len(set(y.tolist())) > 1:
        from sklearn.metrics import average_precision_score, roc_auc_score

        average_precision = float(average_precision_score(y, probabilities))
        roc_auc = float(roc_auc_score(y, probabilities))
    else:
        average_precision = 0.0
        roc_auc = 0.0

    report = {
        "model_id": metadata.get("model_id", MODEL_ID),
        "model_version_id": metadata.get("model_version_id"),
        "algorithm": metadata.get("algorithm"),
        "feature_schema_version": metadata.get(
            "feature_schema_version", FEATURE_SCHEMA_VERSION
        ),
        "preprocessing_version": metadata.get("preprocessing_version"),
        "split": "test",
        "evaluated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "test_rows": int(len(test_frame)),
        "test_files": int(test_frame["file"].nunique()),
        "test_positives": int(y.sum()),
        "test_positive_rate": float(y.mean()) if len(y) else 0.0,
        "threshold": threshold,
        "threshold_selection": metadata.get("threshold_selection"),
        "target_fpr": float(target_fpr),
        "average_precision": average_precision,
        "roc_auc": roc_auc,
        "recall_at_target_fpr": float(optimal["recall_at_target_fpr"]),
        **metrics,
        "anomaly_type_breakdown": anomaly_type_breakdown(
            test_frame, probabilities, threshold
        ),
    }
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate network model on test split")
    parser.add_argument("--version", default=None, help="model_version_id to evaluate")
    parser.add_argument("--splits-dir", type=Path, default=SPLITS_DIR)
    parser.add_argument("--output-dir", type=Path, default=ARTIFACT_DIR)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--target-fpr", type=float, default=TARGET_FPR)
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")
    model, metadata, artifact_path = load_artifact(
        args.version, args.output_dir, args.database_url
    )
    test_frame = pd.read_parquet(Path(args.splits_dir) / "test.parquet")
    report = evaluate_test(
        model,
        metadata,
        test_frame,
        target_fpr=args.target_fpr,
    )
    report["artifact_path"] = str(artifact_path)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / f"eval_{metadata['model_version_id']}.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    logging.info(
        "test evaluation for %s: PR-AUC=%.4f ROC-AUC=%.4f threshold=%.5f "
        "precision=%.4f recall=%.4f f1=%.4f fpr=%.4f",
        metadata["model_version_id"],
        report["average_precision"],
        report["roc_auc"],
        report["threshold"],
        report["precision"],
        report["recall"],
        report["f1"],
        report["fpr"],
    )
    logging.info("wrote %s", report_path)


if __name__ == "__main__":
    main()
