"""Train, evaluate, log and register the churn model.

Flow
----
1. read the 70/15/15 Parquet splits;
2. tune each preprocessing + model pipeline with stratified cross-validation;
3. select by validation ROC-AUC and report PR-AUC alongside it;
4. refit the winner on train+validation and evaluate on test;
5. save the pipeline and a metadata JSON;
6. log to MLflow and mirror the version in PostgreSQL;
7. set ``champion`` if the model has no champion yet, otherwise ``candidate``.

MLflow is optional: without a reachable tracking server the run still produces
local artifacts and the PostgreSQL mirror.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import uuid
from pathlib import Path

import joblib
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import RandomizedSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC
from sqlalchemy import text

from etl.customers.config import FEATURE_COLUMNS_AFTER_EDA
from etl.shared.db import get_engine, resolve_database_url
from ml.customers.config import (
    ARTIFACT_DIR,
    CATEGORICAL_FEATURES,
    FEATURE_SCHEMA_VERSION,
    ID_COLUMN,
    METADATA_PATH,
    MLFLOW_EXPERIMENT,
    MLFLOW_MODEL_NAME,
    MODEL_ID,
    MODEL_NAME,
    MODEL_PATH,
    PREPROCESSING_VERSION,
    RISK_THRESHOLDS,
    SPLITS_DIR,
    TARGET_COLUMN,
)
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

NUMERIC_FEATURES = [
    column for column in FEATURE_COLUMNS_AFTER_EDA if column not in CATEGORICAL_FEATURES
]
SEARCH_CV_SPLITS = 3
SEARCH_N_ITER = 10


def build_preprocessor() -> ColumnTransformer:
    numeric = Pipeline(
        steps=[("imputer", SimpleImputer(strategy="median")),
               ("scaler", StandardScaler()),])
    categorical = Pipeline(
        steps=[("imputer", SimpleImputer(strategy="most_frequent")),
               ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),])
    return ColumnTransformer(
        transformers=[
            ("numeric", numeric, NUMERIC_FEATURES),
            ("categorical", categorical, CATEGORICAL_FEATURES),
        ],
        remainder="drop",
    )


def candidate_estimators() -> dict[str, object]:
    return {
        "logistic_regression": LogisticRegression(
            max_iter=3000,
            random_state=42,
        ),
        "support_vector_machine": SVC(
            C=1.0,
            kernel="rbf",
            probability=True,
            random_state=42,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=300,
            max_features="sqrt",
            min_samples_leaf=2,
            n_jobs=-1,
            random_state=42,
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            learning_rate=0.05,
            max_iter=300,
            max_leaf_nodes=31,
            l2_regularization=1.0,
            random_state=42,
            early_stopping=True,
            validation_fraction=0.1,
        ),
    }


def candidate_search_spaces() -> dict[str, dict[str, list[object]]]:
    return {
        "logistic_regression": {
            "model__C": [0.01, 0.1, 1.0, 10.0, 100.0],
            "model__class_weight": [None, "balanced"],
        },
        "support_vector_machine": {
            "model__C": [0.1, 1.0, 10.0, 100.0],
            "model__gamma": ["scale", "auto", 0.01, 0.1],
            "model__class_weight": [None, "balanced"],
        },
        "random_forest": {
            "model__n_estimators": [200, 300, 500],
            "model__max_features": ["sqrt", 0.5, 1.0],
            "model__max_depth": [None, 8, 12, 20],
            "model__min_samples_leaf": [1, 2, 5, 10],
            "model__class_weight": [None, "balanced_subsample"],
        },
        "hist_gradient_boosting": {
            "model__learning_rate": [0.03, 0.05, 0.1],
            "model__max_iter": [100, 200, 300, 500],
            "model__max_leaf_nodes": [15, 31, 63],
            "model__min_samples_leaf": [10, 20, 30],
            "model__l2_regularization": [0.0, 0.1, 1.0, 10.0],
        },
    }


def tune_candidates(
    features: pd.DataFrame,
    target: pd.Series,
) -> tuple[
    dict[str, Pipeline],
    dict[str, dict[str, float]],
    dict[str, dict[str, object]],
]:
    cross_validation = StratifiedKFold(
        n_splits=SEARCH_CV_SPLITS,
        shuffle=True,
        random_state=42,
    )
    estimators = candidate_estimators()
    search_spaces = candidate_search_spaces()
    tuned: dict[str, Pipeline] = {}
    cv_metrics: dict[str, dict[str, float]] = {}
    best_params: dict[str, dict[str, object]] = {}

    for name, estimator in estimators.items():
        search_pipeline = Pipeline(
            steps=[("preprocess", build_preprocessor()), ("model", estimator)]
        )
        if isinstance(estimator, SVC):
            search_pipeline.set_params(model__probability=False)
        if isinstance(estimator, RandomForestClassifier):
            search_pipeline.set_params(model__n_jobs=1)

        search = RandomizedSearchCV(
            estimator=search_pipeline,
            param_distributions=search_spaces[name],
            n_iter=SEARCH_N_ITER,
            scoring={
                "roc_auc": "roc_auc",
                "average_precision": "average_precision",
            },
            cv=cross_validation,
            random_state=42,
            n_jobs=-1,
            pre_dispatch="n_jobs",
            refit="roc_auc",
            error_score="raise",
        )
        search.fit(features, target)

        best_pipeline = clone(search_pipeline).set_params(**search.best_params_)
        if isinstance(estimator, SVC):
            best_pipeline.set_params(model__probability=True)
        if isinstance(estimator, RandomForestClassifier):
            best_pipeline.set_params(model__n_jobs=-1)
        best_pipeline.fit(features, target)

        tuned[name] = best_pipeline
        cv_metrics[name] = {
            "roc_auc": float(search.best_score_),
            "average_precision": float(
                search.cv_results_["mean_test_average_precision"][search.best_index_]
            ),
        }
        best_params[name] = dict(search.best_params_)
        logging.info(
            "%s best CV ROC-AUC: %.4f; PR-AUC: %.4f; parameters: %s",
            name,
            cv_metrics[name]["roc_auc"],
            cv_metrics[name]["average_precision"],
            best_params[name],
        )

    return tuned, cv_metrics, best_params


def evaluate(estimator, features: pd.DataFrame, target: pd.Series) -> dict[str, float]:
    probability = estimator.predict_proba(features)[:, 1]
    prediction = (probability >= 0.5).astype(int)
    return {
        "roc_auc": float(roc_auc_score(target, probability)),
        "average_precision": float(average_precision_score(target, probability)),
        "log_loss": float(log_loss(target, probability)),
        "accuracy": float(accuracy_score(target, prediction)),
        "precision": float(precision_score(target, prediction, zero_division=0)),
        "recall": float(recall_score(target, prediction, zero_division=0)),
        "f1": float(f1_score(target, prediction, zero_division=0)),
    }


def confusion(estimator, features: pd.DataFrame, target: pd.Series) -> list[list[int]]:
    prediction = (estimator.predict_proba(features)[:, 1] >= 0.5).astype(int)
    return confusion_matrix(target, prediction).tolist()


def log_to_mlflow(
    pipeline: Pipeline,
    best_name: str,
    validation_metrics: dict[str, dict[str, float]],
    cv_metrics: dict[str, dict[str, float]],
    best_params: dict[str, dict[str, object]],
    test_metrics: dict[str, float],
    train_rows: int,
    validation_rows: int,
    test_rows: int,
    version_id: str,
    feature_list: list[str],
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
                    "feature_schema_version": FEATURE_SCHEMA_VERSION,
                    "preprocessing_version": PREPROCESSING_VERSION,
                    "test_size": 0.15,
                    "validation_size": 0.15,
                    "split_seed": 42,
                    "selection_metric": "roc_auc",
                    "search_metrics": "roc_auc,average_precision",
                    "search_iterations": SEARCH_N_ITER,
                    "search_cv_splits": SEARCH_CV_SPLITS,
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
                    mlflow.log_metric(f"cv_{name}_{metric}", value)
            for name, metrics in validation_metrics.items():
                for metric, value in metrics.items():
                    mlflow.log_metric(f"validation_{name}_{metric}", value)
            for metric, value in test_metrics.items():
                mlflow.log_metric(f"test_{metric}", value)
            mlflow.log_dict(
                {
                    "feature_list": feature_list,
                    "feature_schema_version": FEATURE_SCHEMA_VERSION,
                    "preprocessing_version": PREPROCESSING_VERSION,
                    "train_rows": train_rows,
                    "validation_rows": validation_rows,
                    "test_rows": test_rows,
                    "selection_metric": "roc_auc",
                    "search_metrics": ["roc_auc", "average_precision"],
                    "search_iterations": SEARCH_N_ITER,
                    "search_cv_splits": SEARCH_CV_SPLITS,
                },
                "feature_schema.json",
            )
            mlflow.log_dict(
                {
                    "cv_metrics": cv_metrics,
                    "best_params": best_params,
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
            logging.info("registered MLflow model %s version %s",
                         MLFLOW_MODEL_NAME, registered_version)
        except Exception: 
            logging.warning(
                "MLflow model registry is unavailable; run logged without registration",
                exc_info=True,
            )
        return run_id, registered_version
    except Exception: 
        logging.warning("MLflow logging skipped", exc_info=True)
        return None, None


def sync_database(version_id: str, feature_list: list[str], mlflow_version: str | None,
    mlflow_run_id: str | None, database_url: str | None,) -> None:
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
            if (mlflow_version is not None or previous_mlflow_version is not None):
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the churn model")
    parser.add_argument("--splits-dir", type=Path, default=SPLITS_DIR)
    parser.add_argument("--output-dir", type=Path, default=ARTIFACT_DIR)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--no-mlflow", action="store_true")
    parser.add_argument("--no-db", action="store_true")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")

    train = pd.read_parquet(args.splits_dir / "train.parquet")
    validation = pd.read_parquet(args.splits_dir / "validation.parquet")
    test = pd.read_parquet(args.splits_dir / "test.parquet")

    feature_list = [
        column for column in FEATURE_COLUMNS_AFTER_EDA if column in train.columns
    ]
    missing = [column for column in FEATURE_COLUMNS_AFTER_EDA if column not in train.columns]
    if missing:
        raise ValueError(f"Split is missing feature columns: {missing}")

    X_train, y_train = train[feature_list], train[TARGET_COLUMN].astype(int)
    X_validation, y_validation = validation[feature_list], validation[TARGET_COLUMN].astype(int)
    X_test, y_test = test[feature_list], test[TARGET_COLUMN].astype(int)

    fitted, cv_metrics, best_params = tune_candidates(X_train, y_train)
    validation_metrics: dict[str, dict[str, float]] = {}
    for name, pipeline in fitted.items():
        metrics = evaluate(pipeline, X_validation, y_validation)
        validation_metrics[name] = metrics
        logging.info("%s validation: %s", name, metrics)

    best_name = max(
        validation_metrics,
        key=lambda key: validation_metrics[key]["roc_auc"],
    )
    logging.info("selected model: %s", best_name)

    # Refit the winner on train + validation, then evaluate once on test.
    best_pipeline = clone(fitted[best_name])
    X_fit = pd.concat([X_train, X_validation], ignore_index=True)
    y_fit = pd.concat([y_train, y_validation], ignore_index=True)
    best_pipeline.fit(X_fit, y_fit)
    test_metrics = evaluate(best_pipeline, X_test, y_test)
    test_confusion = confusion(best_pipeline, X_test, y_test)
    logging.info("test metrics: %s", test_metrics)
    logging.info("test confusion matrix: %s", test_confusion)

    version_id = (
        f"{MODEL_ID}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d%H%M%S')}"
        f"-{uuid.uuid4().hex[:6]}"
    )
    mlflow_run_id = None
    mlflow_version = None
    if not args.no_mlflow:
        mlflow_run_id, mlflow_version = log_to_mlflow(
            best_pipeline,
            best_name,
            validation_metrics,
            cv_metrics,
            best_params,
            test_metrics,
            len(train),
            len(validation),
            len(test),
            version_id,
            feature_list,
        )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    versions_dir = args.output_dir / "versions"
    versions_dir.mkdir(parents=True, exist_ok=True)
    versioned_model_path = versions_dir / f"{version_id}.pkl"
    versioned_metadata_path = versions_dir / f"{version_id}.json"
    joblib.dump(best_pipeline, MODEL_PATH)
    joblib.dump(best_pipeline, versioned_model_path)

    metadata = {
        "model_id": MODEL_ID,
        "model_version_id": version_id,
        "algorithm": best_name,
        "feature_list": feature_list,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "preprocessing_version": PREPROCESSING_VERSION,
        "risk_thresholds": RISK_THRESHOLDS,
        "trained_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "mlflow_run_id": mlflow_run_id,
        "train_rows": int(len(train)),
        "validation_rows": int(len(validation)),
        "test_rows": int(len(test)),
        "selection_metric": "roc_auc",
        "search_metrics": ["roc_auc", "average_precision"],
        "search_iterations": SEARCH_N_ITER,
        "search_cv_splits": SEARCH_CV_SPLITS,
        "cv_metrics": cv_metrics,
        "best_params": best_params,
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "test_confusion_matrix": test_confusion,
        "artifact_path": str(versioned_model_path),
        "latest_artifact_path": str(MODEL_PATH),
    }
    serialized = json.dumps(metadata, ensure_ascii=False, indent=2)
    METADATA_PATH.write_text(serialized, encoding="utf-8")
    versioned_metadata_path.write_text(serialized, encoding="utf-8")
    logging.info("saved model to %s", MODEL_PATH)
    logging.info("saved versioned model to %s", versioned_model_path)
    logging.info("saved metadata to %s", METADATA_PATH)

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


if __name__ == "__main__":
    main()
