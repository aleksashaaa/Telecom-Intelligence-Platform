"""PostgreSQL-side helpers for the MLflow model metadata mirror.

These functions only access PostgreSQL. Cross-registry alias changes are
orchestrated separately, and the partial unique indexes enforce one alias of
each role per model.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection



def ensure_model(conn: Connection, model_id: str, name: str, mlflow_model_name: str,
    model_type: str = "sklearn",) -> None:
    conn.execute(
        text(
            """
            INSERT INTO ml.models (model_id, name, model_type, mlflow_model_name)
            VALUES (:model_id, :name, :model_type, :mlflow_model_name)
            ON CONFLICT (model_id) DO UPDATE SET
                name = EXCLUDED.name,
                model_type = EXCLUDED.model_type,
                mlflow_model_name = EXCLUDED.mlflow_model_name
            """
        ),
        {
            "model_id": model_id,
            "name": name,
            "model_type": model_type,
            "mlflow_model_name": mlflow_model_name,
        },
    )


def upsert_model_version(conn: Connection, model_id: str, model_version_id: str,
    mlflow_version: str | None, mlflow_run_id: str | None, feature_list: list[str],
    feature_version: str, preprocessing_version: str | None = None,) -> None:
    conn.execute(
        text(
            """
            INSERT INTO ml.model_versions
                (model_version_id, model_id, mlflow_version, mlflow_run_id,
                 feature_version, preprocessing_version, feature_list)
            VALUES
                (:model_version_id, :model_id, :mlflow_version, :mlflow_run_id,
                 :feature_version, :preprocessing_version, CAST(:feature_list AS JSONB))
            ON CONFLICT (model_version_id) DO UPDATE SET
                mlflow_version = COALESCE(
                    EXCLUDED.mlflow_version, ml.model_versions.mlflow_version
                ),
                mlflow_run_id  = EXCLUDED.mlflow_run_id,
                feature_version = EXCLUDED.feature_version,
                preprocessing_version = EXCLUDED.preprocessing_version,
                feature_list   = EXCLUDED.feature_list
            """
        ),
        {
            "model_version_id": model_version_id,
            "model_id": model_id,
            "mlflow_version": mlflow_version,
            "mlflow_run_id": mlflow_run_id,
            "feature_version": feature_version,
            "preprocessing_version": preprocessing_version,
            "feature_list": json.dumps(feature_list),
        },
    )


def lock_model(conn: Connection, model_id: str) -> None:
    """Serialize alias decisions for one model inside the caller's transaction."""
    row = conn.execute(
        text("SELECT model_id FROM ml.models WHERE model_id = :model_id FOR UPDATE"),
        {"model_id": model_id},
    ).first()
    if row is None:
        raise ValueError(f"Unknown model: {model_id}")


def set_alias(
    conn: Connection,
    model_version_id: str,
    alias: str | None,
    model_id: str,
) -> None:
    """Set the PostgreSQL alias; MLflow aliases are managed separately.

    The caller must use a transaction. The model-row lock serializes changes,
    and ``is_active`` remains true exactly for the champion version.
    """

    if alias is not None and alias not in {"candidate", "champion"}:
        raise ValueError(f"Unsupported alias: {alias}")

    lock_model(conn, model_id)

    if alias is not None:
        conn.execute(
            text(
                """
                UPDATE ml.model_versions
                   SET alias = NULL,
                       is_active = FALSE
                 WHERE model_id = :model_id
                   AND alias = :alias
                   AND model_version_id <> :model_version_id
                """
            ),
            {
                "model_id": model_id,
                "alias": alias,
                "model_version_id": model_version_id,
            },
        )

    updated = conn.execute(
        text(
            """
            UPDATE ml.model_versions
               SET alias = :alias,
                   is_active = CASE WHEN :alias = 'champion' THEN TRUE ELSE FALSE END,
                   activated_when = CASE WHEN :alias = 'champion' THEN now() ELSE activated_when END
             WHERE model_version_id = :model_version_id
               AND model_id = :model_id
            """
        ),
        {
            "alias": alias,
            "model_version_id": model_version_id,
            "model_id": model_id,
        },
    )
    if updated.rowcount == 0:
        raise ValueError(
            f"Unknown model version {model_version_id!r} for model {model_id!r}"
        )


def get_champion(conn: Connection, model_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        text(
            """
            SELECT mv.*, m.name AS model_name, m.mlflow_model_name, m.model_type
            FROM ml.model_versions mv
            JOIN ml.models m ON m.model_id = mv.model_id
            WHERE mv.model_id = :model_id
              AND mv.alias = 'champion'
            """
        ),
        {"model_id": model_id},
    ).mappings().first()
    return dict(row) if row else None


def get_prediction_version(
    conn: Connection, model_id: str, model_version_id: str | None
) -> dict[str, Any] | None:
    """Resolve an explicit version or the current champion."""
    if model_version_id is None:
        return get_champion(conn, model_id)
    row = conn.execute(
        text("""
            SELECT mv.*, m.mlflow_model_name
            FROM ml.model_versions mv
            JOIN ml.models m ON m.model_id = mv.model_id
            WHERE mv.model_id = :model_id
              AND mv.model_version_id = :version_id
        """),
        {"model_id": model_id, "version_id": model_version_id},
    ).mappings().one_or_none()
    if row is not None:
        return dict(row)
    raise ValueError(f"Unknown version {model_version_id} for {model_id}")


def get_alias_version(
    conn: Connection,
    alias: str,
    model_id: str,
) -> str | None:
    row = conn.execute(
        text(
            """
            SELECT mlflow_version
            FROM ml.model_versions
            WHERE model_id = :model_id
              AND alias = :alias
            """
        ),
        {"model_id": model_id, "alias": alias},
    ).first()
    return row[0] if row else None


def get_registered_version(
    conn: Connection,
    mlflow_version: str,
    model_id: str,
) -> dict[str, Any] | None:
    row = conn.execute(
        text(
            """
            SELECT model_version_id, mlflow_run_id, alias
            FROM ml.model_versions
            WHERE model_id = :model_id
              AND mlflow_version = :mlflow_version
            """
        ),
        {"model_id": model_id, "mlflow_version": mlflow_version},
    ).mappings().first()
    return dict(row) if row else None


def get_latest_version(conn: Connection, model_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        text(
            """
            SELECT mv.*, m.name AS model_name, m.mlflow_model_name, m.model_type
            FROM ml.model_versions mv
            JOIN ml.models m ON m.model_id = mv.model_id
            WHERE mv.model_id = :model_id
            ORDER BY mv.created_when DESC
            LIMIT 1
            """
        ),
        {"model_id": model_id},
    ).mappings().first()
    return dict(row) if row else None


def list_versions(conn: Connection, model_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        text(
            """
            SELECT model_version_id, mlflow_version, mlflow_run_id, feature_version,
                   alias, is_active, activated_when, created_when
            FROM ml.model_versions
            WHERE model_id = :model_id
            ORDER BY created_when DESC
            """
        ),
        {"model_id": model_id},
    ).mappings().all()
    return [dict(row) for row in rows]
