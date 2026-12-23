"""Load network metadata frames into PostgreSQL.

Only the three metadata tables are written by the ETL:

* ``network.datasets``
* ``network.source_files``
* ``network.fragments``

Features, labels, and splits stay in parquet. Prediction tables are populated
later by ``ml/network/batch_predict.py``.
"""

from __future__ import annotations

from sqlalchemy.engine import Connection

from etl.shared.load import upsert_df
from .pipeline import NetworkFrames


def load_metadata(conn: Connection, frames: NetworkFrames) -> dict[str, int]:
    """Idempotently upsert metadata in FK order inside the caller's transaction."""

    counts: dict[str, int] = {}
    counts["network.datasets"] = upsert_df(conn, "network.datasets", frames.datasets, ["dataset_id"], json_columns=("metadata",),)
    counts["network.source_files"] = upsert_df(conn, "network.source_files", frames.source_files, ["file_path"],)
    counts["network.fragments"] = upsert_df(conn, "network.fragments", frames.fragments, ["fragment_id"],)
    return counts
