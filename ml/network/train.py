"""Train, evaluate on validation, and register the network anomaly model.

Flow
----
1. Read only ``train.parquet`` and ``validation.parquet`` (never test).
2. Validate the 204-column parquet contract, uniqueness, finite features and
   file-disjointness between train and validation.
3. Tune LogisticRegression, RandomForestClassifier and
   HistGradientBoostingClassifier with whole-file grouped CV; PR-AUC is the
   primary metric because anomalies are rare.
4. Compare candidates on validation PR-AUC and select the best one.
5. Select the decision threshold on validation: maximize recall subject to
   FPR <= ``TARGET_FPR``; fall back to max F1 if no positive-recall threshold
   fits the FPR budget (recorded in metadata).
6. Refit the winner on train + validation and keep the validation threshold.
7. Save latest and versioned artifacts, optionally log to MLflow, and mirror
   the version in ``ml.models`` / ``ml.model_versions`` with an alias.

The test split is intentionally not touched here; use
``python -m ml.network.evaluate_test`` for a one-off test audit.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import uuid
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE
from imblearn.pipeline import Pipeline as ImbPipeline
from imblearn.under_sampling import RandomUnderSampler
from sklearn.base import clone
from sklearn.ensemble import (
    ExtraTreesClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import RandomizedSearchCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text

from etl.shared.db import get_engine, resolve_database_url
from .config import (
    ALL_COLUMNS,
    ARTIFACT_DIR,
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    MLFLOW_EXPERIMENT,
    MLFLOW_MODEL_NAME,
    MODEL_ID,
    MODEL_NAME,
    N_FOLDS,
    NON_FEATURE_COLUMNS,
    PREPROCESSING_VERSION,
    RANDOM_STATE,
    SEARCH_ITERATIONS,
    SELECTION_METRIC,
    SPLIT_SEED,
    SPLITS_DIR,
    TARGET_COLUMN,
    TARGET_FPR,
    THRESHOLD_METRIC,
    WINDOW_KEY,
)
from .cv import build_grouped_folds, check_time_overlap
from ml.shared.mlflow import mlflow_tracking_uri, set_mlflow_alias
from ml.shared.sync_registry import (
    ensure_model,
    get_alias_version,
    get_champion,
    get_registered_version,
    lock_model,
    set_alias,
    upsert_model_version,
)

CANDIDATE_NAMES = (
    "logistic_regression",
    "random_forest",
    #"extra_trees",
    "hist_gradient_boosting",
    #"undersampled_logistic_regression",
    #"smote_hist_gradient_boosting",
)


# ---------------------------------------------------------------------------
# Data contract
# ---------------------------------------------------------------------------

def validate_training_frames(
    train: pd.DataFrame,
    validation: pd.DataFrame,
) -> None:
    """Validate the train/validation parquet contract before training."""

    if train.empty or validation.empty:
        raise ValueError("Train and validation splits must both be non-empty")
    if list(train.columns) != list(validation.columns):
        raise ValueError("Train and validation columns differ")
    missing = [column for column in ALL_COLUMNS if column not in train.columns]
    unexpected = [column for column in train.columns if column not in set(ALL_COLUMNS)]
    if missing or unexpected:
        raise ValueError(
            "Split columns do not match the network contract: "
            f"missing={missing}, unexpected={unexpected}"
        )
    if len(train.columns) != 204 or len(FEATURE_COLUMNS) != 187:
        raise ValueError(
            f"Expected 204 columns / 187 features; got {len(train.columns)} / "
            f"{len(FEATURE_COLUMNS)}"
        )

    for name, frame in (("train", train), ("validation", validation)):
        ids = frame[WINDOW_KEY].astype(str)
        if ids.isna().any() or (ids.str.len() == 0).any():
            raise ValueError(f"{name}: {WINDOW_KEY} contains null/empty values")
        if ids.duplicated().any():
            raise ValueError(f"{name}: {WINDOW_KEY} is not unique")
        target = frame[TARGET_COLUMN]
        if target.isna().any() or not target.map(lambda v: v in (0, 1, True, False)).all():
            raise ValueError(f"{name}: {TARGET_COLUMN} must contain binary labels")
        values = frame[list(FEATURE_COLUMNS)].to_numpy(dtype=np.float64)
        if not np.isfinite(values).all():
            bad_rows = int((~np.isfinite(values)).any(axis=1).sum())
            raise ValueError(f"{name}: features contain NaN/inf in {bad_rows} rows")

    train_ids = set(train[WINDOW_KEY].astype(str))
    validation_ids = set(validation[WINDOW_KEY].astype(str))
    overlap_ids = sorted(train_ids & validation_ids)
    if overlap_ids:
        raise ValueError(
            f"Train/validation share {len(overlap_ids)} fragment_id values; "
            f"examples: {overlap_ids[:5]}"
        )

    train_files = set(train["file"].astype(str))
    validation_files = set(validation["file"].astype(str))
    overlap_files = sorted(train_files & validation_files)
    if overlap_files:
        raise ValueError(
            f"Train/validation share {len(overlap_files)} source files: {overlap_files[:5]}"
        )

    combined = pd.concat(
        [
            train.assign(_split="train"),
            validation.assign(_split="validation"),
        ],
        ignore_index=True,
    )
    check_time_overlap(combined, "_split")


def load_training_splits(
    splits_dir: Path = SPLITS_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    directory = Path(splits_dir)
    train = pd.read_parquet(directory / "train.parquet")
    validation = pd.read_parquet(directory / "validation.parquet")
    validate_training_frames(train, validation)
    return train, validation


# ---------------------------------------------------------------------------
# Candidate models
# ---------------------------------------------------------------------------

def candidate_estimators() -> dict[str, object]:
    return {
        "logistic_regression": LogisticRegression(
            max_iter=3000,
            random_state=RANDOM_STATE,
            class_weight="balanced",
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=200,
            max_features="sqrt",
            min_samples_leaf=2,
            n_jobs=-1,
            random_state=RANDOM_STATE,
            class_weight="balanced_subsample",
        ),
        # "extra_trees": ExtraTreesClassifier(
        #     n_estimators=300,
        #     max_features="sqrt",
        #     min_samples_leaf=2,
        #     n_jobs=-1,
        #     random_state=RANDOM_STATE,
        #     class_weight="balanced",
        # ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            learning_rate=0.05,
            max_iter=300,
            max_leaf_nodes=31,
            l2_regularization=1.0,
            class_weight="balanced",
            random_state=RANDOM_STATE,
            early_stopping=True,
            validation_fraction=0.1,
        ),
        # "undersampled_logistic_regression": LogisticRegression(
        #     max_iter=3000,
        #     random_state=RANDOM_STATE,
        #     class_weight=None,
        # ),
        # "smote_hist_gradient_boosting": HistGradientBoostingClassifier(
        #     learning_rate=0.05,
        #     max_iter=300,
        #     max_leaf_nodes=31,
        #     l2_regularization=1.0,
        #     random_state=RANDOM_STATE,
        #     early_stopping=True,
        #     validation_fraction=0.1,
        # ),
    }


def candidate_search_spaces() -> dict[str, dict[str, list[object]]]:
    return {
        "logistic_regression": {
            "model__C": [0.01, 0.1, 1.0, 10.0, 100.0],
            "model__class_weight": [None, "balanced"],
        },
        "random_forest": {
            "model__n_estimators": [200, 300, 400],
            "model__max_features": ["sqrt", 0.5],
            "model__max_depth": [None, 8, 12, 20],
            "model__min_samples_leaf": [1, 2, 5],
            "model__class_weight": ["balanced_subsample", None],
        },
        
        # "extra_trees": {
        #     "model__n_estimators": [300, 500],
        #     "model__max_features": ["sqrt", 0.5],
        #     "model__max_depth": [None, 12, 20],
        #     "model__min_samples_leaf": [1, 2, 5],
        #     "model__class_weight": ["balanced", "balanced_subsample", None],
        # },
        
        "hist_gradient_boosting": {
            "model__learning_rate": [0.03, 0.05, 0.1],
            "model__max_iter": [150, 250, 350],
            "model__max_leaf_nodes": [15, 31, 63],
            "model__min_samples_leaf": [10, 20, 30],
            "model__l2_regularization": [0.0, 0.1, 1.0, 10.0],
            "model__class_weight": ["balanced", None],
        },
        
        # "undersampled_logistic_regression": {
        #     "model__C": [0.01, 0.1, 1.0, 10.0],
        #     "sampler__sampling_strategy": [0.5, 0.75, 1.0],
        # },
        # "smote_hist_gradient_boosting": {
        #     "sampler__sampling_strategy": [0.25, 0.5, 0.75],
        #     "model__learning_rate": [0.03, 0.05, 0.1],
        #     "model__max_iter": [150, 250, 350],
        #     "model__max_leaf_nodes": [15, 31, 63],
        #     "model__min_samples_leaf": [10, 20, 30],
        #     "model__l2_regularization": [0.0, 0.1, 1.0],
        # },
        
    }


def build_pipeline(name: str) -> Pipeline:
    if name not in CANDIDATE_NAMES:
        raise ValueError(f"Unknown candidate: {name}")
    if name == "undersampled_logistic_regression":
        return ImbPipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                (
                    "sampler",
                    RandomUnderSampler(
                        sampling_strategy=1.0,
                        random_state=RANDOM_STATE,
                    ),
                ),
                ("model", candidate_estimators()[name]),
            ]
        )
    if name == "smote_hist_gradient_boosting":
        return ImbPipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "sampler",
                    SMOTE(
                        sampling_strategy=0.5,
                        random_state=RANDOM_STATE,
                        k_neighbors=5,
                    ),
                ),
                ("model", candidate_estimators()[name]),
            ]
        )
    if name == "logistic_regression":
        steps = [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("model", candidate_estimators()[name]),
        ]
    else:
        steps = [
            ("imputer", SimpleImputer(strategy="median")),
            ("model", candidate_estimators()[name]),
        ]
    return Pipeline(steps=steps)


# ---------------------------------------------------------------------------
# Metrics and threshold selection
# ---------------------------------------------------------------------------

def threshold_metrics(
    target: pd.Series | np.ndarray,
    probabilities: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    y = np.asarray(target).astype(int)
    p = np.asarray(probabilities, dtype=float)
    prediction = (p >= float(threshold)).astype(int)
    tp = int(((y == 1) & (prediction == 1)).sum())
    fp = int(((y == 0) & (prediction == 1)).sum())
    fn = int(((y == 1) & (prediction == 0)).sum())
    tn = int(((y == 0) & (prediction == 0)).sum())
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (
        2.0 * precision * recall / (precision + recall)
        if (precision + recall)
        else 0.0
    )
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    return {
        "threshold": float(threshold),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "fpr": float(fpr),
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "predicted_positives": int(tp + fp),
        "actual_positives": int(tp + fn),
    }


def select_threshold(
    target: pd.Series | np.ndarray,
    probabilities: np.ndarray,
    target_fpr: float = TARGET_FPR,
) -> dict[str, Any]:
    """Choose threshold on validation.

    Primary rule: maximize recall subject to FPR <= ``target_fpr``. Ties are
    resolved by the higher (more conservative) threshold. If no threshold
    yields recall > 0 within the FPR budget, fall back deterministically to the
    threshold maximizing F1 (ties: precision, then higher threshold).
    """

    y = np.asarray(target).astype(int)
    p = np.asarray(probabilities, dtype=float)
    if len(y) != len(p):
        raise ValueError("target and probabilities length mismatch")
    if len(y) == 0:
        raise ValueError("Cannot select threshold on empty arrays")
    if not np.isfinite(p).all():
        raise ValueError("probabilities contain NaN/inf")
    p = np.clip(p, 0.0, 1.0)

    total_positives = int(y.sum())
    total_negatives = int(len(y) - total_positives)

    order = np.argsort(p, kind="mergesort")
    p_sorted = p[order]
    y_sorted = y[order]
    thresholds = np.unique(np.concatenate([p_sorted, np.array([1.0])]))
    start = np.searchsorted(p_sorted, thresholds, side="left")
    suffix_positives = np.concatenate(
        [np.cumsum(y_sorted[::-1])[::-1], np.array([0], dtype=int)]
    )
    predicted_positives = len(p) - start
    tp = suffix_positives[start]
    fp = predicted_positives - tp
    fn = total_positives - tp
    tn = total_negatives - fp
    recall = tp / total_positives if total_positives else np.zeros_like(tp, dtype=float)
    fpr = fp / total_negatives if total_negatives else np.zeros_like(tp, dtype=float)
    precision = np.divide(
        tp,
        predicted_positives,
        out=np.zeros(len(thresholds), dtype=float),
        where=predicted_positives > 0,
    )
    f1 = np.divide(
        2.0 * precision * recall,
        precision + recall,
        out=np.zeros(len(thresholds), dtype=float),
        where=(precision + recall) > 0,
    )

    eligible = fpr <= float(target_fpr) + 1e-12
    max_recall_eligible = float(recall[eligible].max()) if eligible.any() else 0.0
    if eligible.any() and max_recall_eligible > 0.0:
        near_best = eligible & np.isclose(recall, max_recall_eligible, rtol=0.0, atol=1e-12)
        # thresholds are sorted ascending; prefer the highest conservative one
        eligible_indices = np.flatnonzero(near_best)
        index = int(eligible_indices[-1])
        method = "max_recall_at_target_fpr"
        reason = (
            "Maximized validation recall among thresholds with "
            f"FPR <= {target_fpr}; ties resolved by higher threshold."
        )
    else:
        order_f1 = np.lexsort((thresholds, precision, f1))
        index = int(order_f1[-1])
        method = "max_f1_fallback"
        reason = (
            "No threshold achieved recall > 0 with "
            f"FPR <= {target_fpr}; fell back to maximum F1."
        )

    return {
        "threshold": float(np.clip(thresholds[index], 0.0, 1.0)),
        "selection_method": method,
        "target_fpr": float(target_fpr),
        "achieved_fpr": float(fpr[index]),
        "achieved_recall": float(recall[index]),
        "recall_at_target_fpr": float(max_recall_eligible),
        "reason": reason,
    }


def evaluate_model(
    model: Any,
    features: pd.DataFrame,
    target: pd.Series,
    target_fpr: float = TARGET_FPR,
) -> dict[str, Any]:
    probabilities = model.predict_proba(features)[:, 1]
    y = np.asarray(target).astype(int)
    average_precision = float(average_precision_score(y, probabilities))
    roc_auc = float(roc_auc_score(y, probabilities)) if len(set(y.tolist())) > 1 else 0.0
    threshold_info = select_threshold(y, probabilities, target_fpr)
    at_threshold = threshold_metrics(y, probabilities, threshold_info["threshold"])
    return {
        "average_precision": average_precision,
        "roc_auc": roc_auc,
        "threshold": threshold_info["threshold"],
        "threshold_selection": threshold_info,
        "recall_at_target_fpr": threshold_info["recall_at_target_fpr"],
        **at_threshold,
    }


# ---------------------------------------------------------------------------
# Tuning
# ---------------------------------------------------------------------------

def tune_candidates(
    features: pd.DataFrame,
    target: pd.Series,
    folds: list[tuple[np.ndarray, np.ndarray]],
    search_iterations: int = SEARCH_ITERATIONS,
    candidate_names: tuple[str, ...] = CANDIDATE_NAMES,
) -> tuple[
    dict[str, Pipeline],
    dict[str, dict[str, float]],
    dict[str, dict[str, object]],
]:
    spaces = candidate_search_spaces()
    tuned: dict[str, Pipeline] = {}
    cv_metrics: dict[str, dict[str, float]] = {}
    best_params: dict[str, dict[str, object]] = {}

    for name in candidate_names:
        search = RandomizedSearchCV(
            estimator=build_pipeline(name),
            param_distributions=spaces[name],
            n_iter=max(1, int(search_iterations)),
            scoring={
                "average_precision": "average_precision",
                "roc_auc": "roc_auc",
            },
            cv=folds,
            refit="average_precision",
            random_state=RANDOM_STATE,
            n_jobs=1,
            error_score="raise",
        )
        search.fit(features, target)
        best_index = int(search.best_index_)
        best_model = search.best_estimator_
        tuned[name] = best_model
        cv_metrics[name] = {
            "average_precision": float(
                search.cv_results_["mean_test_average_precision"][best_index]
            ),
            "roc_auc": float(search.cv_results_["mean_test_roc_auc"][best_index]),
        }
        best_params[name] = {
            key: (value.item() if hasattr(value, "item") else value)
            for key, value in dict(search.best_params_).items()
        }
        logging.info(
            "%s best CV PR-AUC: %.4f; ROC-AUC: %.4f; params: %s",
            name,
            cv_metrics[name]["average_precision"],
            cv_metrics[name]["roc_auc"],
            best_params[name],
        )
    return tuned, cv_metrics, best_params


# ---------------------------------------------------------------------------
# MLflow and PostgreSQL registry
# ---------------------------------------------------------------------------

def log_to_mlflow(
    pipeline: Pipeline,
    best_name: str,
    validation_metrics: dict[str, dict[str, Any]],
    cv_metrics: dict[str, dict[str, float]],
    best_params: dict[str, dict[str, object]],
    threshold: float,
    threshold_selection: dict[str, Any],
    train_rows: int,
    validation_rows: int,
    refit_rows: int,
    version_id: str,
    feature_list: list[str],
    fold_metadata: dict[str, Any],
    search_iterations: int,
    n_folds: int,
) -> tuple[str | None, str | None]:
    try:
        import mlflow
        import mlflow.sklearn
    except ImportError:
        logging.warning("mlflow is not installed; skipping MLflow logging")
        return None, None

    tracking_uri = mlflow_tracking_uri()
    try:
        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment(MLFLOW_EXPERIMENT)
        with mlflow.start_run(run_name=f"{MODEL_ID}-{version_id}") as run:
            mlflow.log_params(
                {
                    "algorithm": best_name,
                    "model_version_id": version_id,
                    "feature_schema_version": FEATURE_SCHEMA_VERSION,
                    "preprocessing_version": PREPROCESSING_VERSION,
                    "selection_metric": SELECTION_METRIC,
                    "threshold_metric": THRESHOLD_METRIC,
                    "target_fpr": TARGET_FPR,
                    "threshold": threshold,
                    "threshold_selection_method": threshold_selection[
                        "selection_method"
                    ],
                    "split_seed": SPLIT_SEED,
                    "random_state": RANDOM_STATE,
                    "n_folds": n_folds,
                    "search_iterations": search_iterations,
                    "train_rows": train_rows,
                    "validation_rows": validation_rows,
                    "refit_rows": refit_rows,
                    "trained_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                }
            )
            mlflow.log_params(
                {
                    f"selected_{key.removeprefix('model__')}": str(value)
                    for key, value in best_params[best_name].items()
                }
            )
            for name, metrics in cv_metrics.items():
                for metric, value in metrics.items():
                    mlflow.log_metric(f"cv_{name}_{metric}", float(value))
            for name, metrics in validation_metrics.items():
                for metric in (
                    "average_precision",
                    "roc_auc",
                    "threshold",
                    "precision",
                    "recall",
                    "f1",
                    "fpr",
                    "recall_at_target_fpr",
                ):
                    if metric in metrics:
                        mlflow.log_metric(f"validation_{name}_{metric}", float(metrics[metric]))
            mlflow.log_dict(
                {
                    "model_id": MODEL_ID,
                    "feature_list": feature_list,
                    "feature_schema_version": FEATURE_SCHEMA_VERSION,
                    "preprocessing_version": PREPROCESSING_VERSION,
                    "non_feature_columns": list(NON_FEATURE_COLUMNS),
                    "train_rows": train_rows,
                    "validation_rows": validation_rows,
                    "refit_rows": refit_rows,
                    "selection_metric": SELECTION_METRIC,
                    "threshold_metric": THRESHOLD_METRIC,
                    "target_fpr": TARGET_FPR,
                    "grouped_folds": fold_metadata,
                },
                "feature_schema.json",
            )
            mlflow.log_dict(
                {
                    "cv_metrics": cv_metrics,
                    "validation_metrics": validation_metrics,
                    "best_params": best_params,
                    "threshold_selection": threshold_selection,
                },
                "tuning_results.json",
            )
            mlflow.sklearn.log_model(
                pipeline,
                artifact_path="model",
                serialization_format="cloudpickle",
            )
            run_id = run.info.run_id

        registered_version: str | None = None
        try:
            registered = mlflow.register_model(
                f"runs:/{run_id}/model", MLFLOW_MODEL_NAME
            )
            registered_version = str(registered.version)
            logging.info(
                "registered MLflow model %s version %s",
                MLFLOW_MODEL_NAME,
                registered_version,
            )
        except Exception:
            logging.warning(
                "MLflow model registry is unavailable; run logged without registration",
                exc_info=True,
            )
        return run_id, registered_version
    except Exception:
        logging.warning("MLflow logging skipped", exc_info=True)
        return None, None


def sync_database(
    version_id: str,
    feature_list: list[str],
    mlflow_version: str | None,
    mlflow_run_id: str | None,
    database_url: str | None,
) -> None:
    try:
        engine = get_engine(resolve_database_url(database_url))
    except Exception:
        logging.warning("DATABASE_URL is not configured; skipping registry mirror")
        return

    mlflow_alias_changed = False
    alias_to_set = "candidate"
    previous_mlflow_version: str | None = None
    try:
        with engine.begin() as conn:
            ensure_model(conn, MODEL_ID, MODEL_NAME, MLFLOW_MODEL_NAME)
            lock_model(conn, MODEL_ID)
            database_version_id = version_id
            existing_registry_version = (
                get_registered_version(conn, mlflow_version, MODEL_ID)
                if mlflow_version is not None
                else None
            )
            replayed_alias = None
            if existing_registry_version is not None:
                if existing_registry_version["mlflow_run_id"] == mlflow_run_id:
                    database_version_id = existing_registry_version["model_version_id"]
                    replayed_alias = existing_registry_version["alias"]
                else:
                    detached = conn.execute(
                        text(
                            """
                            UPDATE ml.model_versions
                               SET mlflow_version = NULL
                             WHERE model_version_id = :model_version_id
                               AND mlflow_run_id IS DISTINCT FROM :mlflow_run_id
                            """
                        ),
                        {
                            "model_version_id": existing_registry_version[
                                "model_version_id"
                            ],
                            "mlflow_run_id": mlflow_run_id,
                        },
                    )
                    if detached.rowcount != 1:
                        raise RuntimeError(
                            "The stale MLflow version mapping changed during sync."
                        )
                    logging.warning(
                        "detached stale PostgreSQL mapping for MLflow version %s; "
                        "the registry now points to a different run",
                        mlflow_version,
                    )

            alias_to_set = (
                replayed_alias
                if replayed_alias in {"candidate", "champion"}
                else ("champion" if get_champion(conn, MODEL_ID) is None else "candidate")
            )
            previous_mlflow_version = get_alias_version(conn, alias_to_set, MODEL_ID)
            upsert_model_version(
                conn=conn,
                model_id=MODEL_ID,
                model_version_id=database_version_id,
                mlflow_version=mlflow_version,
                mlflow_run_id=mlflow_run_id,
                feature_list=feature_list,
                feature_version=FEATURE_SCHEMA_VERSION,
                preprocessing_version=PREPROCESSING_VERSION,
            )
            set_alias(conn, database_version_id, alias_to_set, MODEL_ID)
            if mlflow_version is not None or previous_mlflow_version is not None:
                set_mlflow_alias(MLFLOW_MODEL_NAME, alias_to_set, mlflow_version)
                mlflow_alias_changed = True
            if alias_to_set == "champion":
                logging.info("no champion existed; %s promoted to champion", version_id)
            else:
                logging.info("%s registered as candidate", version_id)
    except Exception:
        if mlflow_alias_changed:
            try:
                set_mlflow_alias(
                    MLFLOW_MODEL_NAME,
                    alias_to_set or "champion",
                    previous_mlflow_version,
                )
            except Exception as rollback_error:
                raise RuntimeError(
                    "PostgreSQL registry sync failed and the MLflow alias "
                    "could not be restored; reconcile the champion aliases."
                ) from rollback_error
        logging.warning("could not sync the PostgreSQL registry mirror", exc_info=True)
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train the network anomaly model")
    parser.add_argument("--splits-dir", type=Path, default=SPLITS_DIR)
    parser.add_argument("--output-dir", type=Path, default=ARTIFACT_DIR)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--no-mlflow", action="store_true")
    parser.add_argument("--no-db", action="store_true")
    parser.add_argument("--search-iterations", type=int, default=SEARCH_ITERATIONS)
    parser.add_argument("--cv-folds", type=int, default=N_FOLDS)
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args()


def train(args: argparse.Namespace) -> dict[str, Any]:
    train_frame, validation_frame = load_training_splits(args.splits_dir)
    feature_list = list(FEATURE_COLUMNS)
    X_train = train_frame[feature_list]
    y_train = train_frame[TARGET_COLUMN].astype(int)
    X_validation = validation_frame[feature_list]
    y_validation = validation_frame[TARGET_COLUMN].astype(int)

    folds, fold_metadata = build_grouped_folds(
        train_frame,
        n_splits=args.cv_folds,
        seed=RANDOM_STATE,
    )
    check_time_overlap(
        pd.concat(
            [
                train_frame.assign(_fold_split="train"),
                validation_frame.assign(_fold_split="validation"),
            ],
            ignore_index=True,
        ),
        "_fold_split",
    )

    tuned, cv_metrics, best_params = tune_candidates(
        X_train,
        y_train,
        folds,
        search_iterations=args.search_iterations,
    )

    validation_metrics: dict[str, dict[str, Any]] = {}
    for name, model in tuned.items():
        metrics = evaluate_model(model, X_validation, y_validation)
        validation_metrics[name] = metrics
        logging.info(
            "%s validation: PR-AUC=%.4f ROC-AUC=%.4f recall@FPR<=%.2f=%.4f "
            "threshold=%.5f (%s) precision=%.4f recall=%.4f f1=%.4f",
            name,
            metrics["average_precision"],
            metrics["roc_auc"],
            TARGET_FPR,
            metrics["recall_at_target_fpr"],
            metrics["threshold"],
            metrics["threshold_selection"]["selection_method"],
            metrics["precision"],
            metrics["recall"],
            metrics["f1"],
        )

    best_name = max(
        CANDIDATE_NAMES,
        key=lambda name: (
            validation_metrics[name]["average_precision"],
            validation_metrics[name]["roc_auc"],
        ),
    )
    logging.info("selected model by validation PR-AUC: %s", best_name)
    best_validation = validation_metrics[best_name]
    threshold = float(best_validation["threshold"])
    threshold_selection = dict(best_validation["threshold_selection"])

    # Refit the winner on train + validation; keep the validation threshold.
    final_model = clone(tuned[best_name])
    X_fit = pd.concat([X_train, X_validation], ignore_index=True)
    y_fit = pd.concat([y_train, y_validation], ignore_index=True)
    final_model.fit(X_fit, y_fit)

    version_id = (
        f"{MODEL_ID}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d%H%M%S')}"
        f"-{uuid.uuid4().hex[:6]}"
    )
    trained_at = dt.datetime.now(dt.timezone.utc).isoformat()
    mlflow_run_id = None
    mlflow_version = None
    if not args.no_mlflow:
        mlflow_run_id, mlflow_version = log_to_mlflow(
            final_model,
            best_name,
            validation_metrics,
            cv_metrics,
            best_params,
            threshold,
            threshold_selection,
            len(train_frame),
            len(validation_frame),
            len(X_fit),
            version_id,
            feature_list,
            fold_metadata,
            args.search_iterations,
            args.cv_folds,
        )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    versions_dir = output_dir / "versions"
    versions_dir.mkdir(parents=True, exist_ok=True)
    latest_model_path = output_dir / f"{MODEL_ID}.pkl"
    latest_metadata_path = output_dir / f"{MODEL_ID}.json"
    versioned_model_path = versions_dir / f"{version_id}.pkl"
    versioned_metadata_path = versions_dir / f"{version_id}.json"

    joblib.dump(final_model, latest_model_path)
    joblib.dump(final_model, versioned_model_path)

    metadata: dict[str, Any] = {
        "model_id": MODEL_ID,
        "model_version_id": version_id,
        "algorithm": best_name,
        "feature_list": feature_list,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "preprocessing_version": PREPROCESSING_VERSION,
        "target_column": TARGET_COLUMN,
        "threshold": threshold,
        "threshold_selection": threshold_selection,
        "target_fpr": TARGET_FPR,
        "selection_metric": SELECTION_METRIC,
        "threshold_metric": THRESHOLD_METRIC,
        "random_state": RANDOM_STATE,
        "n_folds": int(args.cv_folds),
        "search_iterations": int(args.search_iterations),
        "best_params": best_params,
        "selected_best_params": best_params[best_name],
        "cv_metrics": cv_metrics,
        "grouped_cv": fold_metadata,
        "validation_metrics": validation_metrics,
        "validation_confusion_matrix": best_validation["confusion_matrix"],
        "train_rows": int(len(train_frame)),
        "validation_rows": int(len(validation_frame)),
        "refit_rows": int(len(X_fit)),
        "threshold_note": (
            "Threshold selected on validation before refit on train+validation; "
            "not re-tuned after refit."
        ),
        "trained_at": trained_at,
        "mlflow_run_id": mlflow_run_id,
        "mlflow_version": mlflow_version,
        "artifact_path": str(versioned_model_path),
        "latest_artifact_path": str(latest_model_path),
    }
    serialized = json.dumps(metadata, ensure_ascii=False, indent=2, default=str)
    latest_metadata_path.write_text(serialized, encoding="utf-8")
    versioned_metadata_path.write_text(serialized, encoding="utf-8")
    logging.info("saved model to %s", latest_model_path)
    logging.info("saved versioned model to %s", versioned_model_path)
    logging.info("saved metadata to %s", latest_metadata_path)

    if not args.no_db:
        sync_database(
            version_id=version_id,
            feature_list=feature_list,
            mlflow_version=mlflow_version,
            mlflow_run_id=mlflow_run_id,
            database_url=args.database_url,
        )
    elif mlflow_version is not None:
        set_mlflow_alias(MLFLOW_MODEL_NAME, "candidate", mlflow_version)

    return metadata


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")
    metadata = train(args)
    logging.info(
        "model %s trained: algorithm=%s threshold=%.5f validation_pr_auc=%.4f",
        metadata["model_version_id"],
        metadata["algorithm"],
        metadata["threshold"],
        metadata["validation_metrics"][metadata["algorithm"]]["average_precision"],
    )


if __name__ == "__main__":
    main()
