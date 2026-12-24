"""Batch churn prediction with feature-hash reuse.

The job is triggered by a CSR, not by every data edit. For each customer it
compares the current feature hash and model version with the last successful
prediction:

* no previous prediction            -> recompute (``initial``);
* different model version           -> recompute (``new_model_version``);
* different feature hash/version    -> recompute (``data_changed``);
* everything matches                -> reuse the previous result (``skipped``).

A failed customer never overwrites the last successful prediction. Failed items
are recorded in ``ml.prediction_run_items`` and can be retried with
``--retry-run``.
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
from psycopg2.extras import execute_values
from sqlalchemy import text
from sqlalchemy.engine import Connection

from etl.customers.config import FEATURE_COLUMNS_AFTER_EDA
from etl.shared.db import get_engine, resolve_database_url
from etl.shared.load import upsert_df
from ml.customers.config import (
    ARTIFACT_DIR,
    CATEGORICAL_FEATURES,
    METADATA_PATH,
    MLFLOW_MODEL_NAME,
    MODEL_ID,
    MODEL_PATH,
    risk_level,
)
from ml.shared.mlflow import mlflow_tracking_uri
from ml.shared.sync_registry import get_champion, get_latest_version

HISTORY_COLUMNS = [
    "customer_id", "model_version_id", "feature_hash", "churn_probability",
    "risk_level", "trigger_reason", "feature_schema_version",
    "preprocessing_version", "predicted_at",
]


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def feature_select(feature_list: list[str]) -> str:
    columns = ", ".join(quote_ident(column) for column in feature_list)
    return (
        f"SELECT {quote_ident('customer_id')}, {columns}, "
        f"{quote_ident('feature_hash')}, {quote_ident('feature_schema_version')} "
        f"FROM analytics.customer_churn_features"
    )


def load_model(engine, prefer_mlflow: bool,) -> tuple[Any, dict[str, Any], list[str], str | None]:
    with engine.connect() as conn:
        champion = get_champion(conn, MODEL_ID)
        if champion is None:
            champion = get_latest_version(conn, MODEL_ID)
            if champion is None:
                raise RuntimeError(
                    "No model versions found. Train and sync a model first: python -m ml.customers.train"
                )
            logging.warning(
                "no champion alias; using latest version %s",
                champion["model_version_id"],
            )

    feature_list = list(champion.get("feature_list") or FEATURE_COLUMNS_AFTER_EDA)
    version_id = champion["model_version_id"]
    metadata: dict[str, Any] = {}

    versioned_model_path = ARTIFACT_DIR / "versions" / f"{version_id}.pkl"
    versioned_metadata_path = ARTIFACT_DIR / "versions" / f"{version_id}.json"

    model = None
    if prefer_mlflow:
        try:
            import mlflow
            import mlflow.sklearn

            mlflow.set_tracking_uri(mlflow_tracking_uri())
            model = mlflow.sklearn.load_model(
                f"models:/{champion.get('mlflow_model_name', MLFLOW_MODEL_NAME)}@champion"
            )
            logging.info("loaded champion from MLflow registry")
        except Exception: 
            logging.warning(
                "could not load the model from MLflow; falling back to the local artifact",
                exc_info=True,
            )

    if model is None:
        if versioned_model_path.exists():
            model = joblib.load(versioned_model_path)
            if versioned_metadata_path.exists():
                metadata = json.loads(versioned_metadata_path.read_text(encoding="utf-8"))
            logging.info("loaded versioned artifact %s", versioned_model_path)
        elif METADATA_PATH.exists():
            metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
            if metadata.get("model_version_id") != version_id:
                raise FileNotFoundError(
                    f"Champion {version_id} has no local artifact. "
                    "Retrain/promote the champion or run with --from-mlflow."
                )
            if not MODEL_PATH.exists():
                raise FileNotFoundError(
                    f"Local model artifact not found: {MODEL_PATH}. Run python -m ml.customers.train first."
                )
            model = joblib.load(MODEL_PATH)
            logging.info("loaded local model artifact %s", MODEL_PATH)
        else:
            raise FileNotFoundError(
                f"No local artifact for champion {version_id}. "
                "Run python -m ml.customers.train or use --from-mlflow."
            )

    preprocessing_version = (
        champion.get("preprocessing_version")
        or metadata.get("preprocessing_version")
        or None
    )
    return model, champion, feature_list, preprocessing_version


def coerce_features(frame: pd.DataFrame, feature_list: list[str]) -> pd.DataFrame:
    frame = frame.copy()
    for column in feature_list:
        if column in CATEGORICAL_FEATURES:
            frame[column] = frame[column].astype("object")
        else:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def load_inputs(conn: Connection, feature_list: list[str], customer_ids: list[str] | None,) -> pd.DataFrame:
    sql = feature_select(feature_list)
    params = None
    if customer_ids is not None:
        sql += " WHERE " + quote_ident("customer_id") + " = ANY(:ids)"
        params = {"ids": customer_ids}
    frame = pd.read_sql(text(sql), conn, params=params)
    return coerce_features(frame, feature_list)


def load_current_predictions(conn: Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        text(
            """
            SELECT customer_id, model_version_id, feature_hash,
                   feature_schema_version, churn_probability
            FROM ml.churn_predictions
            """
        )
    ).mappings().all()
    return {row["customer_id"]: dict(row) for row in rows}


def create_run(conn: Connection, model_version_id: str, total_customers: int,
    triggered_by: str, notes: str | None, run_id: uuid.UUID | None = None,) -> uuid.UUID:
    run_id = run_id or uuid.uuid4()
    conn.execute(
        text(
            """
            INSERT INTO ml.prediction_runs
                (run_id, model_version_id, status, total_customers, triggered_by, notes)
            VALUES
                (:run_id, :model_version_id, 'running', :total_customers, :triggered_by, :notes)
            """
        ),
        {
            "run_id": run_id,
            "model_version_id": model_version_id,
            "total_customers": total_customers,
            "triggered_by": triggered_by,
            "notes": notes,
        },
    )
    return run_id


def insert_history(conn: Connection, rows: list[tuple[Any, ...]]) -> None:
    if not rows:
        return
    with conn.connection.cursor() as cursor:
        execute_values(
            cursor,
            f"""
            INSERT INTO ml.churn_prediction_history ({", ".join(HISTORY_COLUMNS)})
            VALUES %s
            ON CONFLICT (customer_id, model_version_id, feature_hash) DO NOTHING
            """,
            rows,
            page_size=1000,
        )


def insert_run_items(conn: Connection, rows: list[tuple[Any, ...]]) -> None:
    if not rows:
        return
    with conn.connection.cursor() as cursor:
        execute_values(
            cursor,
            """
            INSERT INTO ml.prediction_run_items
                (run_id, customer_id, status, trigger_reason, error_message, processed_at)
            VALUES %s
            """,
            rows,
            page_size=1000,
        )


def trigger_for(
    current: dict[str, Any] | None,
    model_version_id: str,
    feature_hash: str,
    feature_schema_version: str,
    force: bool,
) -> str | None:
    if force:
        return "manual"
    if current is None:
        return "initial"
    if current["model_version_id"] != model_version_id:
        return "new_model_version"
    if (
        current["feature_hash"] != feature_hash
        or current["feature_schema_version"] != feature_schema_version
    ):
        return "data_changed"
    return None


def process_chunk(
    conn: Connection,
    run_id: uuid.UUID,
    model,
    champion: dict[str, Any],
    feature_list: list[str],
    preprocessing_version: str | None,
    chunk: pd.DataFrame,
    current: dict[str, dict[str, Any]],
    force: bool,
) -> tuple[int, int, int]:
    now = pd.Timestamp.now(tz="UTC")
    model_version_id = champion["model_version_id"]

    try:
        probabilities = model.predict_proba(chunk[feature_list])[:, 1]
    except Exception as exc:  # noqa: BLE001 - recorded per customer
        logging.exception("chunk inference failed")
        rows = [
            (run_id, customer_id, "failed", None, str(exc)[:1000], now)
            for customer_id in chunk["customer_id"]
        ]
        insert_run_items(conn, rows)
        return 0, 0, len(rows)

    current_rows: list[dict[str, Any]] = []
    history_rows: list[tuple[Any, ...]] = []
    item_rows: list[tuple[Any, ...]] = []
    skipped = 0

    for record, probability in zip(chunk.to_dict(orient="records"), probabilities):
        customer_id = record["customer_id"]
        feature_hash = record["feature_hash"]
        schema_version = record["feature_schema_version"]
        reason = trigger_for(
            current.get(customer_id),
            model_version_id,
            feature_hash,
            schema_version,
            force,
        )
        if reason is None:
            skipped += 1
            item_rows.append((run_id, customer_id, "skipped", None, None, now))
            continue

        probability = float(probability)
        level = risk_level(probability)
        current_rows.append(
            {
                "customer_id": customer_id,
                "model_version_id": model_version_id,
                "feature_hash": feature_hash,
                "churn_probability": probability,
                "risk_level": level,
                "trigger_reason": reason,
                "feature_schema_version": schema_version,
                "preprocessing_version": preprocessing_version,
                "predicted_at": now,
            }
        )
        history_rows.append(
            (
                customer_id, model_version_id, feature_hash, probability, level,
                reason, schema_version, preprocessing_version, now,
            )
        )
        item_rows.append((run_id, customer_id, "success", reason, None, now))

    if current_rows:
        frame = pd.DataFrame(current_rows)
        upsert_df(conn, "ml.churn_predictions", frame, ["customer_id"])
    insert_history(conn, history_rows)
    insert_run_items(conn, item_rows)

    return len(current_rows), skipped, 0


def finish_run(conn: Connection, run_id: uuid.UUID, processed: int,
    skipped: int, failed: int, notes: str | None = None,) -> str:
    if failed == 0:
        status = "success"
    elif processed + skipped == 0:
        status = "failed"
    else:
        status = "partial"
    conn.execute(
        text(
            """
            UPDATE ml.prediction_runs
               SET finished_at = now(),
                   status = :status,
                   processed = :processed,
                   skipped = :skipped,
                   failed = :failed,
                   notes = :notes
             WHERE run_id = :run_id
            """
        ),
        {
            "run_id": run_id,
            "status": status,
            "processed": processed,
            "skipped": skipped,
            "failed": failed,
            "notes": notes,
        },
    )
    return status


def failed_customers(conn: Connection, run_id: uuid.UUID) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT customer_id
            FROM ml.prediction_run_items
            WHERE run_id = :run_id AND status = 'failed'
            """
        ),
        {"run_id": run_id},
    ).scalars().all()
    return list(rows)


def run(args: argparse.Namespace, *, job_id: uuid.UUID | None = None) -> None:
    engine = get_engine(resolve_database_url(args.database_url))
    try:
        model, champion, feature_list, preprocessing_version = load_model(
            engine, args.from_mlflow
        )
        model_version_id = champion["model_version_id"]

        with engine.connect() as conn:
            filter_ids = None
            notes = None
            if args.retry_run:
                filter_ids = failed_customers(conn, args.retry_run)
                if not filter_ids:
                    logging.info("run %s has no failed items", args.retry_run)
                    return
                notes = f"retry of failed items from {args.retry_run}"
            elif args.customer_id:
                filter_ids = [args.customer_id]

            features = load_inputs(conn, feature_list, filter_ids)
            if args.limit:
                features = features.head(args.limit)
            current = load_current_predictions(conn)

        if features.empty:
            logging.info("no customers to predict")
            return

        with engine.begin() as conn:
            run_id = create_run(
                conn,
                model_version_id,
                len(features),
                args.triggered_by,
                notes,
                run_id=job_id,
            )

        logging.info(
            "prediction run %s: %d customers, model %s",
            run_id, len(features), model_version_id,
        )

        processed = skipped = failed = 0
        chunk_size = args.chunk_size
        for start in range(0, len(features), chunk_size):
            chunk = features.iloc[start:start + chunk_size]
            try:
                with engine.begin() as conn:
                    p, s, f = process_chunk(
                        conn, run_id, model, champion, feature_list,
                        preprocessing_version, chunk, current, args.force,
                    )
                processed += p
                skipped += s
                failed += f
            except Exception: 
                logging.exception("failed chunk starting at %d", start)
                failed += len(chunk)
                with engine.begin() as conn:
                    now = pd.Timestamp.now(tz="UTC")
                    insert_run_items(
                        conn,
                        [
                            (run_id, cid, "failed", None, "chunk transaction failed", now)
                            for cid in chunk["customer_id"]
                        ],
                    )

        with engine.begin() as conn:
            status = finish_run(conn, run_id, processed, skipped, failed, notes)

        logging.info(
            "run %s finished: status=%s processed=%d skipped=%d failed=%d",
            run_id, status, processed, skipped, failed,
        )
    finally:
        engine.dispose()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Batch churn prediction")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--chunk-size", type=int, default=1000)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--customer-id", default=None)
    parser.add_argument("--retry-run", type=uuid.UUID, default=None,
                        help="Retry failed items from this run id")
    parser.add_argument("--force", action="store_true",
                        help="Recompute even when hash and model version match")
    parser.add_argument("--from-mlflow", action="store_true",
                        help="Load the champion from the MLflow registry instead of the local artifact")
    parser.add_argument("--triggered-by", default="csr")
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")
    run(args)
