"""Batch anomaly prediction for network fragments.

Features are read from the canonical parquet file
(``data/network/telecomts_chunks.parquet``) by the champion version's
``feature_list``; labels are not read. The job writes:

* ``network.fragment_predictions`` — current prediction per fragment;
* ``network.fragment_prediction_history`` — deduplicated prediction history;
* ``network.prediction_runs`` / ``network.prediction_run_items`` — audit and
  retry support.

Reuse rule: skip a fragment when
``(model_version_id, feature_schema_version, preprocessing_version)`` matches
the current successful prediction. ``--force`` recomputes with
``trigger_reason='manual'``; ``--retry-run`` retries only failed items of an
earlier run.
"""

from __future__ import annotations

import argparse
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

from etl.shared.db import get_engine, resolve_database_url
from etl.shared.load import upsert_df
from ml.shared.mlflow import mlflow_tracking_uri
from ml.shared.sync_registry import get_champion, get_latest_version
from .config import (
    ARTIFACT_DIR,
    DEFAULT_INPUT,
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    MLFLOW_MODEL_NAME,
    MODEL_ID,
    WINDOW_KEY,
)

CURRENT_COLUMNS = [
    "fragment_id",
    "model_version_id",
    "anomaly_score",
    "is_anomaly",
    "threshold",
    "trigger_reason",
    "feature_schema_version",
    "preprocessing_version",
    "predicted_at",
]
HISTORY_COLUMNS = [
    "run_id",
    "fragment_id",
    "model_version_id",
    "anomaly_score",
    "is_anomaly",
    "threshold",
    "trigger_reason",
    "feature_schema_version",
    "preprocessing_version",
    "predicted_at",
]


def quantize_score(value: float) -> float:
    """Match NUMERIC(6, 5) storage so decisions agree with SQL checks."""

    return float(np.clip(round(float(value), 5), 0.0, 1.0))


def load_model(
    engine,
    artifact_dir: Path = ARTIFACT_DIR,
    prefer_mlflow: bool = False,
) -> tuple[Any, dict[str, Any], list[str], str, str | None, float, dict[str, Any]]:
    with engine.connect() as conn:
        champion = get_champion(conn, MODEL_ID)
        if champion is None:
            champion = get_latest_version(conn, MODEL_ID)
            if champion is None:
                raise RuntimeError(
                    "No network model versions found. Train and sync a model first: "
                    "python -m ml.network.train"
                )
            logging.warning(
                "no champion alias; using latest version %s",
                champion["model_version_id"],
            )

    feature_list = list(champion.get("feature_list") or FEATURE_COLUMNS)
    if list(feature_list) != list(FEATURE_COLUMNS):
        raise ValueError(
            "Champion feature_list does not match the 187-feature contract "
            f"({len(feature_list)} columns); retrain the model."
        )
    version_id = champion["model_version_id"]
    artifact_dir = Path(artifact_dir)
    versioned_model_path = artifact_dir / "versions" / f"{version_id}.pkl"
    versioned_metadata_path = artifact_dir / "versions" / f"{version_id}.json"
    latest_model_path = artifact_dir / f"{MODEL_ID}.pkl"
    latest_metadata_path = artifact_dir / f"{MODEL_ID}.json"

    metadata: dict[str, Any] = {}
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
                metadata = json.loads(
                    versioned_metadata_path.read_text(encoding="utf-8")
                )
            logging.info("loaded versioned artifact %s", versioned_model_path)
        elif latest_metadata_path.exists():
            metadata = json.loads(latest_metadata_path.read_text(encoding="utf-8"))
            if metadata.get("model_version_id") != version_id:
                raise FileNotFoundError(
                    f"Champion {version_id} has no local artifact. "
                    "Train/promote the champion or run with --from-mlflow."
                )
            if not latest_model_path.exists():
                raise FileNotFoundError(
                    f"Local model artifact not found: {latest_model_path}. "
                    "Run python -m ml.network.train first."
                )
            model = joblib.load(latest_model_path)
            logging.info("loaded local model artifact %s", latest_model_path)
        else:
            raise FileNotFoundError(
                f"No local artifact for champion {version_id}. "
                "Run python -m ml.network.train or use --from-mlflow."
            )

    if not metadata and versioned_metadata_path.exists():
        metadata = json.loads(versioned_metadata_path.read_text(encoding="utf-8"))
    if not metadata and latest_metadata_path.exists():
        candidate_metadata = json.loads(latest_metadata_path.read_text(encoding="utf-8"))
        if candidate_metadata.get("model_version_id") == version_id:
            metadata = candidate_metadata

    if "threshold" not in metadata:
        raise ValueError(
            f"Model metadata for {version_id} has no threshold; retrain the model."
        )
    threshold = float(metadata["threshold"])
    feature_schema_version = str(
        champion.get("feature_version")
        or metadata.get("feature_schema_version")
        or FEATURE_SCHEMA_VERSION
    )
    preprocessing_version = (
        champion.get("preprocessing_version")
        or metadata.get("preprocessing_version")
        or None
    )
    return (
        model,
        champion,
        feature_list,
        feature_schema_version,
        preprocessing_version,
        threshold,
        metadata,
    )


def load_parquet_features(input_path: Path, feature_list: list[str]) -> pd.DataFrame:
    columns = [WINDOW_KEY] + list(feature_list)
    frame = pd.read_parquet(input_path, columns=columns)
    ids = frame[WINDOW_KEY].astype(str)
    if ids.duplicated().any():
        raise ValueError("Parquet contains duplicate fragment_id values")
    frame[WINDOW_KEY] = ids
    return frame


def load_fragment_ids(conn: Connection, fragment_ids: list[str] | None = None) -> set[str]:
    if fragment_ids is None:
        rows = conn.execute(text("SELECT fragment_id FROM network.fragments")).scalars().all()
    else:
        rows = conn.execute(
            text("SELECT fragment_id FROM network.fragments WHERE fragment_id = ANY(:ids)"),
            {"ids": list(fragment_ids)},
        ).scalars().all()
    return set(rows)


def load_current_predictions(conn: Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        text(
            """
            SELECT fragment_id, model_version_id, feature_schema_version,
                   preprocessing_version, anomaly_score, threshold
            FROM network.fragment_predictions
            """
        )
    ).mappings().all()
    return {row["fragment_id"]: dict(row) for row in rows}


def create_run(
    conn: Connection,
    model_version_id: str,
    total_fragments: int,
    triggered_by: str,
    notes: str | None,
    run_id: uuid.UUID | None = None,
) -> uuid.UUID:
    run_id = run_id or uuid.uuid4()
    conn.execute(
        text(
            """
            INSERT INTO network.prediction_runs
                (run_id, model_version_id, status, total_fragments, triggered_by, notes)
            VALUES
                (:run_id, :model_version_id, 'running', :total_fragments,
                 :triggered_by, :notes)
            """
        ),
        {
            "run_id": run_id,
            "model_version_id": model_version_id,
            "total_fragments": total_fragments,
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
            INSERT INTO network.fragment_prediction_history ({", ".join(HISTORY_COLUMNS)})
            VALUES %s
            ON CONFLICT (fragment_id, model_version_id, feature_schema_version) DO NOTHING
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
            INSERT INTO network.prediction_run_items
                (run_id, fragment_id, status, trigger_reason, error_message, processed_at)
            VALUES %s
            """,
            rows,
            page_size=1000,
        )


def trigger_for(
    current: dict[str, Any] | None,
    model_version_id: str,
    feature_schema_version: str,
    preprocessing_version: str | None,
    force: bool,
) -> str | None:
    if force:
        return "manual"
    if current is None:
        return "initial"
    if current["model_version_id"] != model_version_id:
        return "new_model_version"
    if (
        current["feature_schema_version"] != feature_schema_version
        or current.get("preprocessing_version") != preprocessing_version
    ):
        return "feature_schema_changed"
    return None


def process_chunk(
    conn: Connection,
    run_id: uuid.UUID,
    model,
    champion: dict[str, Any],
    feature_list: list[str],
    feature_schema_version: str,
    preprocessing_version: str | None,
    threshold: float,
    chunk: pd.DataFrame,
    current: dict[str, dict[str, Any]],
    force: bool,
) -> tuple[int, int, int]:
    now = pd.Timestamp.now(tz="UTC")
    model_version_id = champion["model_version_id"]
    stored_threshold = quantize_score(threshold)

    try:
        probabilities = model.predict_proba(chunk[list(feature_list)])[:, 1]
    except Exception as exc:  # noqa: BLE001 - recorded per fragment
        logging.exception("chunk inference failed")
        rows = [
            (run_id, fragment_id, "failed", None, str(exc)[:1000], now)
            for fragment_id in chunk[WINDOW_KEY]
        ]
        insert_run_items(conn, rows)
        return 0, 0, len(rows)

    current_rows: list[dict[str, Any]] = []
    history_rows: list[tuple[Any, ...]] = []
    item_rows: list[tuple[Any, ...]] = []
    skipped = 0

    for record, probability in zip(chunk.to_dict(orient="records"), probabilities):
        fragment_id = record[WINDOW_KEY]
        reason = trigger_for(
            current.get(fragment_id),
            model_version_id,
            feature_schema_version,
            preprocessing_version,
            force,
        )
        if reason is None:
            skipped += 1
            item_rows.append((run_id, fragment_id, "skipped", None, None, now))
            continue

        score = quantize_score(float(probability))
        is_anomaly = bool(score >= stored_threshold)
        current_rows.append(
            {
                "fragment_id": fragment_id,
                "model_version_id": model_version_id,
                "anomaly_score": score,
                "is_anomaly": is_anomaly,
                "threshold": stored_threshold,
                "trigger_reason": reason,
                "feature_schema_version": feature_schema_version,
                "preprocessing_version": preprocessing_version,
                "predicted_at": now,
            }
        )
        history_rows.append(
            (
                run_id,
                fragment_id,
                model_version_id,
                score,
                is_anomaly,
                stored_threshold,
                reason,
                feature_schema_version,
                preprocessing_version,
                now,
            )
        )
        item_rows.append((run_id, fragment_id, "success", reason, None, now))

    if current_rows:
        frame = pd.DataFrame(current_rows, columns=CURRENT_COLUMNS)
        upsert_df(
            conn,
            "network.fragment_predictions",
            frame,
            ["fragment_id"],
        )
    insert_history(conn, history_rows)
    insert_run_items(conn, item_rows)
    return len(current_rows), skipped, 0


def finish_run(
    conn: Connection,
    run_id: uuid.UUID,
    processed: int,
    skipped: int,
    failed: int,
    notes: str | None = None,
) -> str:
    if failed == 0:
        status = "success"
    elif processed + skipped == 0:
        status = "failed"
    else:
        status = "partial"
    conn.execute(
        text(
            """
            UPDATE network.prediction_runs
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


def failed_fragments(conn: Connection, run_id: uuid.UUID) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT fragment_id
            FROM network.prediction_run_items
            WHERE run_id = :run_id AND status = 'failed'
            """
        ),
        {"run_id": run_id},
    ).scalars().all()
    return list(rows)


def run(args: argparse.Namespace, *, job_id: uuid.UUID | None = None) -> None:
    engine = get_engine(resolve_database_url(args.database_url))
    try:
        (
            model,
            champion,
            feature_list,
            feature_schema_version,
            preprocessing_version,
            threshold,
            _metadata,
        ) = load_model(engine, args.artifact_dir, args.from_mlflow)
        model_version_id = champion["model_version_id"]

        with engine.connect() as conn:
            filter_ids: list[str] | None = None
            notes = None
            if args.retry_run:
                filter_ids = failed_fragments(conn, args.retry_run)
                if not filter_ids:
                    logging.info("run %s has no failed items", args.retry_run)
                    return
                notes = f"retry of failed items from {args.retry_run}"
            elif args.fragment_id:
                filter_ids = [args.fragment_id]

            if filter_ids is not None:
                known_ids = load_fragment_ids(conn, filter_ids)
                missing_db = sorted(set(filter_ids) - known_ids)
                if missing_db:
                    raise RuntimeError(
                        "Fragments are not loaded into network.fragments: "
                        f"{missing_db[:5]}"
                    )
            else:
                known_ids = load_fragment_ids(conn)
                if not known_ids:
                    raise RuntimeError(
                        "network.fragments is empty. Run "
                        "python -m etl.network.run --init-db --full first."
                    )
            current = load_current_predictions(conn)

        features = load_parquet_features(args.input, feature_list)
        parquet_ids = set(features[WINDOW_KEY])

        if filter_ids is not None:
            features = features.loc[features[WINDOW_KEY].isin(filter_ids)].reset_index(drop=True)
            missing_parquet = sorted(set(filter_ids) - set(features[WINDOW_KEY]))
            if missing_parquet:
                raise RuntimeError(
                    "Requested fragments are missing from parquet: "
                    f"{missing_parquet[:5]}"
                )
        else:
            missing_db = sorted(parquet_ids - known_ids)
            if missing_db:
                raise RuntimeError(
                    f"{len(missing_db)} parquet fragments are missing from "
                    f"network.fragments; examples: {missing_db[:5]}. "
                    "Reload metadata with python -m etl.network.run --full."
                )

        if args.limit:
            features = features.head(args.limit).reset_index(drop=True)
        if features.empty:
            logging.info("no fragments to predict")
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
            "prediction run %s: %d fragments, model %s, schema %s",
            run_id,
            len(features),
            model_version_id,
            feature_schema_version,
        )

        processed = skipped = failed = 0
        chunk_size = args.chunk_size
        for start in range(0, len(features), chunk_size):
            chunk = features.iloc[start:start + chunk_size].reset_index(drop=True)
            try:
                with engine.begin() as conn:
                    p, s, f = process_chunk(
                        conn,
                        run_id,
                        model,
                        champion,
                        feature_list,
                        feature_schema_version,
                        preprocessing_version,
                        threshold,
                        chunk,
                        current,
                        args.force,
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
                            (
                                run_id,
                                fragment_id,
                                "failed",
                                None,
                                "chunk transaction failed",
                                now,
                            )
                            for fragment_id in chunk[WINDOW_KEY]
                        ],
                    )

        with engine.begin() as conn:
            status = finish_run(conn, run_id, processed, skipped, failed, notes)

        logging.info(
            "run %s finished: status=%s processed=%d skipped=%d failed=%d",
            run_id,
            status,
            processed,
            skipped,
            failed,
        )
    finally:
        engine.dispose()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Batch network anomaly prediction")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--artifact-dir", type=Path, default=ARTIFACT_DIR)
    parser.add_argument("--chunk-size", type=int, default=1000)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--fragment-id", default=None)
    parser.add_argument(
        "--retry-run",
        type=uuid.UUID,
        default=None,
        help="Retry failed items from this run id",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Recompute even when model/schema/preprocessing versions match",
    )
    parser.add_argument(
        "--from-mlflow",
        action="store_true",
        help="Load the champion from MLflow registry instead of the local artifact",
    )
    parser.add_argument("--triggered-by", default="batch")
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")
    run(args)
