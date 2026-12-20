"""Promote a model version to ``champion``.
"""

from __future__ import annotations

import argparse
import logging

from sqlalchemy import text

from etl.db import get_engine, resolve_database_url
from ml.config import MLFLOW_MODEL_NAME, MODEL_ID, mlflow_tracking_uri
from ml.sync_registry import get_champion, lock_model, set_alias


def set_mlflow_alias(model_name: str, alias: str, mlflow_version: str | None,) -> None:
    """Set or remove an MLflow alias"""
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Promote a churn model version to champion")
    parser.add_argument("--version", required=True, help="model_version_id to promote")
    parser.add_argument("--model-id", default=MODEL_ID)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--mlflow-model-name", default=MLFLOW_MODEL_NAME)
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")

    engine = get_engine(resolve_database_url(args.database_url))
    mlflow_alias_changes: list[tuple[str, str | None]] = []
    try:
        try:
            with engine.begin() as conn:
                lock_model(conn, args.model_id)
                row = conn.execute(
                    text(
                        """
                        SELECT model_version_id, mlflow_version, alias
                        FROM ml.model_versions
                        WHERE model_version_id = :version
                          AND model_id = :model_id
                        """
                    ),
                    {"version": args.version, "model_id": args.model_id},
                ).mappings().first()
                if row is None:
                    raise SystemExit(f"Unknown model version: {args.version}")

                previous = get_champion(conn, args.model_id)
                previous_mlflow_version: str | None = (
                    previous["mlflow_version"] if previous else None
                )
                if row["mlflow_version"] is not None or previous_mlflow_version is not None:
                    set_mlflow_alias(
                        args.mlflow_model_name,
                        "champion",
                        row["mlflow_version"],
                    )
                    mlflow_alias_changes.append(
                        ("champion", previous_mlflow_version)
                    )
                else:
                    logging.info(
                        "version is not registered in MLflow; updating PostgreSQL only"
                    )
                if row["alias"] == "candidate" and row["mlflow_version"] is not None:
                    set_mlflow_alias(
                        args.mlflow_model_name, "candidate", None
                    )
                    mlflow_alias_changes.append(
                        ("candidate", row["mlflow_version"])
                    )
                set_alias(conn, args.version, "champion", model_id=args.model_id)

            if previous:
                logging.info(
                    "champion changed: %s -> %s",
                    previous["model_version_id"], args.version,
                )
            else:
                logging.info("champion set: %s", args.version)
        except Exception:
            rollback_error = None
            for alias, mlflow_version in reversed(mlflow_alias_changes):
                try:
                    set_mlflow_alias(
                        args.mlflow_model_name,
                        alias,
                        mlflow_version,
                    )
                except Exception as error:
                    rollback_error = error
            if rollback_error is not None:
                raise RuntimeError(
                    "PostgreSQL promotion failed and an MLflow alias "
                    "could not be restored; reconcile the registry aliases."
                ) from rollback_error
            raise
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
