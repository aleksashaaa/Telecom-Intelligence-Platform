"""Canonical feature hashing.

The hash is computed over the canonical model input features before
model-specific preprocessing. It is used by the ETL (write side) and the batch
prediction job (compare side) to decide whether a prediction can be reused.

Rules
-----
* only the columns in the model feature schema participate;
* columns are sorted by name, so dict ordering never matters;
* values are normalised to JSON primitives (bool/int/float/str/None);
* floats are rounded to 6 decimals to avoid binary-noise differences;
* encoding is UTF-8, algorithm is SHA-256, output is a 64-char hex string.

The feature schema version and the preprocessing version are tracked next to
the hash, not inside it.
"""

from __future__ import annotations

import hashlib
import json
import math
from decimal import Decimal
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd


def _canonical_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (bool,)):
        return value
    if isinstance(value, Decimal):
        return round(float(value), 6)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (int,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return None if math.isnan(number) else round(number, 6)
    if isinstance(value, str):
        return value
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def canonical_features(row: Mapping[str, Any], columns: Sequence[str],) -> dict[str, Any]:
    """Return a stable, JSON-serialisable representation of one feature row."""
    return {column: _canonical_value(row.get(column)) for column in sorted(columns)}


def serialize_features(row: Mapping[str, Any], columns: Sequence[str]) -> str:
    return json.dumps(
        canonical_features(row, columns),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def compute_feature_hash(row: Mapping[str, Any], columns: Sequence[str],) -> str:
    payload = serialize_features(row, columns)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def add_feature_hash(frame: pd.DataFrame, columns: Sequence[str], output_column: str = "feature_hash",) -> pd.DataFrame:
    frame = frame.copy()
    frame[output_column] = [
        compute_feature_hash(row, columns)
        for row in frame.to_dict(orient="records")
    ]
    return frame
