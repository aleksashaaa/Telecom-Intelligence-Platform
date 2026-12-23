"""Load staging, core and issue data into PostgreSQL."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pandas as pd
from psycopg2.extras import Json
from sqlalchemy import text
from sqlalchemy.engine import Connection

from etl.shared.issues import IssueCollector
from etl.shared.load import insert_df, upsert_df
from .pipeline import CoreFrames


# ---------------------------------------------------------------------------
# Batch audit
# ---------------------------------------------------------------------------

def create_batch(conn: Connection, batch_id: str, source_files: dict[str, Any], mode: str = "full",) -> None:
    conn.execute(
        text(
            """
            INSERT INTO staging.import_batches (batch_id, mode, source_files)
            VALUES (:batch_id, :mode, :source_files)
            """
        ),
        {"batch_id": batch_id, "mode": mode, "source_files": Json(source_files)},
    )


def finish_batch(conn: Connection, batch_id: str, status: str, row_counts: dict[str, Any], notes: str | None = None,) -> None:
    conn.execute(
        text(
            """
            UPDATE staging.import_batches
               SET finished_at = now(),
                   status = :status,
                   row_counts = :row_counts,
                   notes = :notes
             WHERE batch_id = :batch_id
            """
        ),
        {
            "status": status,
            "row_counts": Json(row_counts),
            "notes": notes,
            "batch_id": batch_id,
        },
    )


# ---------------------------------------------------------------------------
# Core load
# ---------------------------------------------------------------------------

def load_core(conn: Connection, core: CoreFrames) -> dict[str, int]:
    counts: dict[str, int] = {}
    counts["core.locations"] = upsert_df(conn, "core.locations", core.locations, ["zip_code"])
    counts["core.contract_types"] = upsert_df(conn, "core.contract_types", core.contract_types, ["contract_type_id"])
    counts["core.payment_methods"] = upsert_df(conn, "core.payment_methods", core.payment_methods, ["payment_method_id"])
    counts["core.product_catalog"] = upsert_df(
        conn, "core.product_catalog", core.product_catalog, ["product_id"]
    )
    counts["core.customers"] = upsert_df(
        conn, "core.customers", core.customers, ["customer_id"], exclude_from_update=("created_when",),
    )

    customer_ids = core.customers["customer_id"].tolist()
    if customer_ids:
        conn.execute(
            text("DELETE FROM core.service_instances WHERE customer_id = ANY(:ids)"),
            {"ids": customer_ids},
        )
    counts["core.service_instances"] = insert_df(conn, "core.service_instances", core.service_instances)
    counts["core.customer_billing"] = upsert_df(conn, "core.customer_billing", core.customer_billing, ["customer_id"])
    counts["core.status"] = upsert_df(conn, "core.status", core.status, ["customer_id"])
    return counts


def load_issues(conn: Connection, batch_id: str, issues: IssueCollector,) -> int:
    frame = issues.frame()
    if frame.empty:
        return 0
    frame = frame.copy()
    frame.insert(0, "batch_id", batch_id)
    frame = frame[
        [
            "batch_id", "issue_type", "customer_id", "field_name",
            "source_value", "other_value", "details",
        ]
    ]
    return insert_df(conn, "staging.etl_issues", frame, json_columns=("details",))


# ---------------------------------------------------------------------------
# Change log helpers
# ---------------------------------------------------------------------------

def record_initial_changes(conn: Connection, customer_ids: list[str], batch_id: str,) -> int:
    if not customer_ids:
        return 0
    frame = pd.DataFrame(
        {
            "customer_id": customer_ids,
            "change_type": "INSERT",
            "status": "Processed",
            "etl_batch_id": batch_id,
            "notes": "initial full load",
            "processed_at": dt.datetime.now(dt.timezone.utc),
        }
    )
    return insert_df(conn, "core.data_change_log", frame)


def simulate_customer_change(conn: Connection, customer_id: str | None = None) -> str:
    """Simulate an application edit and write the outbox event."""

    if customer_id is None:
        customer_id = conn.execute(
            text("SELECT customer_id FROM core.customers ORDER BY customer_id LIMIT 1")
        ).scalar()
        if customer_id is None:
            raise RuntimeError("No customers loaded; run --full first")

    updated = conn.execute(
        text(
            """
            UPDATE core.customers
               SET tenure_months = tenure_months + 1,
                   modified_when = now()
             WHERE customer_id = :customer_id
            """
        ),
        {"customer_id": customer_id},
    ).rowcount
    if not updated:
        raise ValueError(f"Unknown customer_id: {customer_id}")

    conn.execute(
        text(
            """
            INSERT INTO core.data_change_log
                (customer_id, change_type, status, notes)
            VALUES (:customer_id, 'UPDATE', 'Pending',
                    'simulated tenure +1 month (static Kaggle snapshot)')
            """
        ),
        {"customer_id": customer_id},
    )
    return customer_id


def fetch_pending_changes(conn: Connection, limit: int = 500) -> list[dict[str, Any]]:
    rows = conn.execute(
        text(
            """
            SELECT change_id, customer_id, change_type
            FROM core.data_change_log
            WHERE status IN ('Pending', 'Failed')
            ORDER BY changed_at, change_id
            LIMIT :limit
            FOR UPDATE SKIP LOCKED
            """
        ),
        {"limit": limit},
    ).mappings().all()
    return [dict(row) for row in rows]


def mark_changes(conn: Connection, change_ids: list[int], status: str, batch_id: str | None = None,
    notes: str | None = None,) -> None:
    if not change_ids:
        return
    conn.execute(
        text(
            """
            UPDATE core.data_change_log
               SET status = :status,
                   processed_at = CASE WHEN :status = 'Processed' THEN now() ELSE processed_at END,
                   etl_batch_id = COALESCE(CAST(:batch_id AS TEXT), etl_batch_id),
                   notes = COALESCE(CAST(:notes AS TEXT), notes)
             WHERE change_id = ANY(:ids)
            """
        ),
        {"status": status, "batch_id": batch_id, "notes": notes, "ids": change_ids},
    )
