"""Read, validate, and build metadata frames for the network domain.

No feature or label table is built here: features, labels, and splits stay in
parquet. This module builds only ``network.datasets``, ``network.source_files``,
and ``network.fragments`` frames plus data-quality issues.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from etl.shared.issues import IssueCollector
from .config import (
    ALL_COLUMNS,
    ALL_KPI_NAMES,
    DEFAULT_INPUT,
    DEFAULT_SPLITS_DIR,
    DATASET_ID,
    DATASET_NAME,
    DATASET_SOURCE_URL,
    DATASET_VERSION,
    EXPECTED_ANOMALIES,
    EXPECTED_FRAGMENTS,
    EXPECTED_SOURCE_FILES,
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    NON_FEATURE_COLUMNS,
    NORMAL_ANOMALY_TYPE,
    NUM_TIMESTEPS,
    RAW_SOURCE_ROOT,
    SAMPLING_RATE_HZ,
    SPLIT_NAMES,
    SPLIT_SEED,
    TARGET_COLUMN,
    VALID_ANOMALY_TYPES,
    WINDOW_KEY,
)

DATASET_COLUMNS = [
    "dataset_id",
    "name",
    "dataset_version",
    "source_url",
    "metadata",
    "imported_at",
]
SOURCE_FILE_COLUMNS = [
    "file_path",
    "dataset_id",
    "scenario",
    "sha256",
    "n_windows",
    "split",
    "split_seed",
    "imported_at",
]
FRAGMENT_COLUMNS = [
    "fragment_id",
    "dataset_id",
    "file_path",
    "chunk_index",
    "start_time",
    "end_time",
    "sampling_rate_hz",
    "num_timesteps",
    "application",
    "zone",
    "mobility",
    "congestion",
    "created_when",
]


@dataclass
class NetworkFrames:
    """Metadata-only frames loaded into PostgreSQL by ``etl.network.load``."""

    datasets: pd.DataFrame
    source_files: pd.DataFrame
    fragments: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        return {
            "network.datasets": self.datasets,
            "network.source_files": self.source_files,
            "network.fragments": self.fragments,
        }


def _plain_string(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def parse_affected_kpis(value: Any) -> list[str]:
    """Parse the ``affected_kpis`` parquet field into a list of KPI names.

    The parquet stores a semicolon-separated string (empty for normal windows).
    Lists/tuples are accepted too, which makes validation helpers convenient.
    """
    if value is None:
        return []
    try:
        if pd.isna(value):
            return []
    except (TypeError, ValueError):
        pass
    if isinstance(value, (list, tuple, set, np.ndarray)):
        raw_items = [str(item).strip() for item in value]
    else:
        text = str(value).strip()
        if not text:
            return []
        raw_items = [item.strip() for item in text.split(";")]
    return [item for item in raw_items if item]


def _parse_datetime_series(series: pd.Series, field: str) -> pd.Series:
    parsed = pd.to_datetime(series, errors="coerce")
    invalid = int(parsed.isna().sum())
    if invalid:
        raise ValueError(f"{field}: {invalid} rows are missing or not valid timestamps")
    return parsed


def _numeric_column(series: pd.Series, field: str) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    if values.isna().any():
        raise ValueError(f"{field}: contains null or non-numeric values")
    return values


def validate_frame_contract(frame: pd.DataFrame) -> None:
    """Validate the parquet contract and data-quality gate.

    Raises ``ValueError`` on any structural or label inconsistency. This gate
    runs before metadata are written to PostgreSQL.
    """

    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("Parquet is empty")

    duplicate_columns = frame.columns[frame.columns.duplicated()].tolist()
    if duplicate_columns:
        raise ValueError(f"Duplicate parquet columns: {duplicate_columns}")

    missing_columns = [column for column in ALL_COLUMNS if column not in frame.columns]
    unexpected_columns = [
        column for column in frame.columns if column not in set(ALL_COLUMNS)
    ]
    if missing_columns or unexpected_columns:
        raise ValueError(
            "Parquet columns do not match the network contract: "
            f"missing={missing_columns}, unexpected={unexpected_columns}"
        )

    for required in ("fragment_id", "file", "scenario"):
        values = frame[required].map(_plain_string)
        if values.isna().any() or (values == "").any():
            raise ValueError(f"{required}: contains null or empty values")

    duplicate_ids = frame.loc[frame[WINDOW_KEY].duplicated(keep=False), WINDOW_KEY]
    if not duplicate_ids.empty:
        samples = duplicate_ids.astype(str).drop_duplicates().head(5).tolist()
        raise ValueError(f"fragment_id is not unique; examples: {samples}")

    feature_columns = list(FEATURE_COLUMNS)
    non_numeric = [
        column
        for column in feature_columns
        if not pd.api.types.is_numeric_dtype(frame[column])
        or pd.api.types.is_bool_dtype(frame[column])
    ]
    if non_numeric:
        raise ValueError(
            f"Feature columns must be numeric; non-numeric: {non_numeric[:10]}"
        )
    feature_values = frame[feature_columns].to_numpy(dtype=np.float64)
    non_finite = ~np.isfinite(feature_values)
    if non_finite.any():
        bad_columns = [
            column
            for column, has_bad in zip(feature_columns, non_finite.any(axis=0))
            if has_bad
        ]
        bad_rows = int(non_finite.any(axis=1).sum())
        raise ValueError(
            "Feature values contain NaN or infinity: "
            f"{bad_rows} rows; columns={bad_columns[:10]}"
        )

    start = _parse_datetime_series(frame["start_time"], "start_time")
    end = _parse_datetime_series(frame["end_time"], "end_time")
    elapsed_seconds = (end - start).dt.total_seconds()
    if (elapsed_seconds < 0).any():
        raise ValueError("end_time is earlier than start_time")
    expected_steps = np.rint(elapsed_seconds.to_numpy() * SAMPLING_RATE_HZ).astype(
        int
    ) + 1
    bad_duration = expected_steps != NUM_TIMESTEPS
    if bad_duration.any():
        raise ValueError(
            "Window duration does not match "
            f"{NUM_TIMESTEPS} steps at {SAMPLING_RATE_HZ} Hz: "
            f"{int(bad_duration.sum())} rows"
        )

    target = frame[TARGET_COLUMN]
    if target.isna().any():
        raise ValueError(f"{TARGET_COLUMN}: contains null values")
    valid_targets = target.map(lambda value: value in (True, False, 0, 1))
    if not valid_targets.all():
        values = sorted({str(value) for value in target[~valid_targets].head(10)})
        raise ValueError(f"{TARGET_COLUMN} must contain only 0/1 or bool: {values}")
    target_bool = target.astype(bool)

    anomaly_type = frame["anomaly_type"].map(_plain_string)
    if anomaly_type.isna().any():
        raise ValueError("anomaly_type: contains null values")
    unknown_types = sorted(
        set(anomaly_type) - VALID_ANOMALY_TYPES
    )
    if unknown_types:
        raise ValueError(f"Unknown anomaly_type values: {unknown_types}")
    if (anomaly_type[~target_bool] != NORMAL_ANOMALY_TYPE).any():
        raise ValueError("Normal windows must have anomaly_type='none'")
    if (anomaly_type[target_bool] == NORMAL_ANOMALY_TYPE).any():
        raise ValueError("Anomalous windows cannot have anomaly_type='none'")

    affected_lists = [
        parse_affected_kpis(value) for value in frame["affected_kpis"].tolist()
    ]
    affected_counts = np.asarray([len(items) for items in affected_lists], dtype=int)
    unknown_kpis = sorted(
        {kpi for items in affected_lists for kpi in items} - ALL_KPI_NAMES
    )
    if unknown_kpis:
        raise ValueError(f"Unknown KPI names in affected_kpis: {unknown_kpis}")
    if (affected_counts[~target_bool.to_numpy()] != 0).any():
        raise ValueError("Normal windows must have empty affected_kpis")
    if (affected_counts[target_bool.to_numpy()] == 0).any():
        raise ValueError("Anomalous windows must have at least one affected KPI")
    duplicated_kpis = [
        sorted({kpi for kpi in items if items.count(kpi) > 1})
        for items in affected_lists
    ]
    if any(duplicated_kpis):
        raise ValueError("affected_kpis contains duplicate KPI names")

    n_affected = _numeric_column(frame["n_affected_kpis"], "n_affected_kpis")
    if (n_affected < 0).any() or not np.equal(n_affected, np.floor(n_affected)).all():
        raise ValueError("n_affected_kpis must contain non-negative integers")
    if not np.array_equal(n_affected.astype(int).to_numpy(), affected_counts):
        raise ValueError("n_affected_kpis does not match affected_kpis count")

    duration_len = _numeric_column(frame["duration_len"], "duration_len")
    if (duration_len < 0).any() or not np.equal(
        duration_len, np.floor(duration_len)
    ).all():
        raise ValueError("duration_len must contain non-negative integers")

    duration_start = pd.to_numeric(frame["duration_start"], errors="coerce")
    duration_end = pd.to_numeric(frame["duration_end"], errors="coerce")

    normal_mask = ~target_bool
    anomalous_mask = target_bool
    if duration_start[normal_mask].notna().any() or duration_end[normal_mask].notna().any():
        raise ValueError("Normal windows must have null duration_start/duration_end")
    if (duration_len[normal_mask] != 0).any():
        raise ValueError("Normal windows must have duration_len=0")

    if duration_start[anomalous_mask].isna().any() or duration_end[
        anomalous_mask
    ].isna().any():
        raise ValueError("Anomalous windows must have numeric duration_start/duration_end")
    if not np.isfinite(duration_start[anomalous_mask].to_numpy(dtype=float)).all() or not (
        np.isfinite(duration_end[anomalous_mask].to_numpy(dtype=float)).all()
    ):
        raise ValueError("Anomalous windows have non-finite duration_start/duration_end")
    if (duration_start[anomalous_mask] < 0).any():
        raise ValueError("duration_start must be >= 0")
    if (duration_end[anomalous_mask] > NUM_TIMESTEPS - 1).any():
        raise ValueError(f"duration_end must be <= {NUM_TIMESTEPS - 1}")
    if (duration_start[anomalous_mask] > duration_end[anomalous_mask]).any():
        raise ValueError("duration_start must be <= duration_end")
    expected_len = (
        duration_end[anomalous_mask] - duration_start[anomalous_mask] + 1
    )
    if not np.array_equal(
        duration_len[anomalous_mask].astype(int).to_numpy(),
        expected_len.astype(int).to_numpy(),
    ):
        raise ValueError("duration_len does not match duration_end - duration_start + 1")

    chunk = _numeric_column(frame["chunk"], "chunk")
    if (chunk < 0).any() or not np.equal(chunk, np.floor(chunk)).all():
        raise ValueError("chunk must contain non-negative integers")
    if frame.duplicated(subset=["file", "chunk"]).any():
        raise ValueError("Duplicate (file, chunk) pairs in parquet")

    scenario_per_file = frame.groupby("file")["scenario"].nunique()
    mixed_scenarios = scenario_per_file[scenario_per_file > 1].index.tolist()
    if mixed_scenarios:
        raise ValueError(f"Files with multiple scenarios: {mixed_scenarios[:5]}")

    # Cross-check the non-feature column count so the contract cannot drift.
    if len(NON_FEATURE_COLUMNS) + len(FEATURE_COLUMNS) != len(ALL_COLUMNS):
        raise ValueError("Internal column contract mismatch")


def read_parquet(input_path: Path = DEFAULT_INPUT) -> pd.DataFrame:
    """Read and validate the flat TelecomTS parquet table.

    Returns a copy with ``start_time``/``end_time`` parsed to timestamps.
    """

    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f"Network parquet not found: {path}")
    frame = pd.read_parquet(path)
    validate_frame_contract(frame)
    result = frame.copy()
    result["start_time"] = _parse_datetime_series(result["start_time"], "start_time")
    result["end_time"] = _parse_datetime_series(result["end_time"], "end_time")
    return result


def read_split_assignments(
    splits_dir: Path = DEFAULT_SPLITS_DIR,
    fragments: pd.DataFrame | None = None,
) -> dict[str, str]:
    """Read train/validation/test splits and return the ``file -> split`` map.

    The split parquet files must cover every ``fragment_id`` exactly once, and
    a source file may appear in only one split.
    """

    directory = Path(splits_dir)
    if not directory.exists():
        raise FileNotFoundError(f"Network splits directory not found: {directory}")

    fragment_ids: set[str] | None = None
    fragment_file_by_id: dict[str, str] | None = None
    if fragments is not None:
        if WINDOW_KEY not in fragments.columns or "file" not in fragments.columns:
            raise ValueError("fragments frame must contain fragment_id and file columns")
        fragment_ids = set(fragments[WINDOW_KEY].astype(str))
        fragment_file_by_id = dict(
            zip(fragments[WINDOW_KEY].astype(str), fragments["file"].astype(str))
        )

    assignment: dict[str, str] = {}
    seen_ids: dict[str, str] = {}

    for split in SPLIT_NAMES:
        path = directory / f"{split}.parquet"
        if not path.exists():
            raise FileNotFoundError(f"Missing split parquet: {path}")
        part = pd.read_parquet(path)
        required = [WINDOW_KEY, "file", TARGET_COLUMN]
        missing = [column for column in required if column not in part.columns]
        if missing:
            raise ValueError(f"{path.name} is missing columns: {missing}")
        if part.empty:
            raise ValueError(f"{path.name} contains no rows")

        part_ids = part[WINDOW_KEY].astype(str)
        if part_ids.isna().any():
            raise ValueError(f"{path.name} contains null fragment_id values")
        duplicates = part_ids[part_ids.duplicated(keep=False)]
        if not duplicates.empty:
            samples = sorted(duplicates.unique())[:5]
            raise ValueError(f"{path.name} has duplicate fragment_id rows: {samples}")
        if part["file"].isna().any() or (part["file"].astype(str).str.len() == 0).any():
            raise ValueError(f"{path.name} contains null or empty file values")

        file_values = part["file"].astype(str)
        file_values_distinct = file_values.drop_duplicates().tolist()
        for file_path in file_values_distinct:
            previous = assignment.get(file_path)
            if previous is not None and previous != split:
                raise ValueError(
                    f"Source file {file_path!r} appears in both {previous} and {split}"
                )
            assignment[file_path] = split

        for fragment_id in part_ids:
            previous = seen_ids.get(fragment_id)
            if previous is not None:
                raise ValueError(
                    f"fragment_id {fragment_id!r} appears in both {previous} and {split}"
                )
            seen_ids[fragment_id] = split

        if fragment_file_by_id is not None:
            for fragment_id, file_path in zip(part_ids, file_values):
                expected_file = fragment_file_by_id.get(fragment_id)
                if expected_file is None:
                    raise ValueError(
                        f"{path.name} contains fragment_id not in parquet: {fragment_id!r}"
                    )
                if expected_file != file_path:
                    raise ValueError(
                        f"{path.name}: fragment {fragment_id!r} file {file_path!r} "
                        f"does not match parquet file {expected_file!r}"
                    )

    if fragment_ids is not None:
        missing_ids = sorted(fragment_ids - set(seen_ids))
        extra_ids = sorted(set(seen_ids) - fragment_ids)
        if missing_ids:
            raise ValueError(
                f"Split files miss {len(missing_ids)} fragment_id values; "
                f"examples: {missing_ids[:5]}"
            )
        if extra_ids:
            raise ValueError(
                f"Split files contain {len(extra_ids)} unknown fragment_id values; "
                f"examples: {extra_ids[:5]}"
            )
        missing_files = sorted(set(fragment_file_by_id.values()) - set(assignment))
        if missing_files:
            raise ValueError(
                f"Files missing from split assignments: {missing_files[:5]}"
            )

    invalid_splits = {
        file_path: split
        for file_path, split in assignment.items()
        if split not in SPLIT_NAMES
    }
    if invalid_splits:
        raise ValueError(f"Invalid split assignments: {invalid_splits}")

    return dict(sorted(assignment.items()))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_source_path(source_root: Path, file_path: str) -> Path:
    """Resolve a parquet ``file`` path under ``source_root`` on any platform."""

    relative = Path(str(file_path).replace("\\", "/"))
    if relative.is_absolute():
        return relative
    return Path(source_root).joinpath(relative)


def _normalise_imported_at(imported_at: Any) -> pd.Timestamp:
    if imported_at is None:
        return pd.Timestamp.now(tz="UTC")
    timestamp = pd.Timestamp(imported_at)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize("UTC")
    return timestamp


def build_network_frames(
    frame: pd.DataFrame,
    splits: dict[str, str],
    source_root: Path = RAW_SOURCE_ROOT,
    imported_at: Any = None,
) -> NetworkFrames:
    """Build the three metadata frames; never includes feature/label columns."""

    if frame.empty:
        raise ValueError("Cannot build network metadata frames from an empty frame")

    frame_files = set(frame["file"].astype(str))
    missing_splits = sorted(frame_files - set(splits))
    if missing_splits:
        raise ValueError(f"Files missing split assignment: {missing_splits[:5]}")
    invalid = {
        file_path: splits[file_path]
        for file_path in frame_files
        if splits[file_path] not in SPLIT_NAMES
    }
    if invalid:
        raise ValueError(f"Invalid split assignments: {invalid}")

    timestamp_now = _normalise_imported_at(imported_at)
    source_root = Path(source_root)

    target = frame[TARGET_COLUMN].astype(bool)
    assigned = frame["file"].astype(str).map(splits)
    split_counts = {
        split: int((assigned == split).sum()) for split in SPLIT_NAMES
    }
    metadata = {
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "row_count": int(len(frame)),
        "column_count": int(len(frame.columns)),
        "feature_count": len(FEATURE_COLUMNS),
        "source_file_count": int(frame["file"].nunique()),
        "anomaly_count": int(target.sum()),
        "positive_rate": float(target.mean()) if len(frame) else 0.0,
        "sampling_rate_hz": SAMPLING_RATE_HZ,
        "num_timesteps": NUM_TIMESTEPS,
        "split_seed": SPLIT_SEED,
        "split_rows": split_counts,
    }
    datasets = pd.DataFrame(
        [
            {
                "dataset_id": DATASET_ID,
                "name": DATASET_NAME,
                "dataset_version": DATASET_VERSION,
                "source_url": DATASET_SOURCE_URL,
                "metadata": metadata,
                "imported_at": timestamp_now,
            }
        ],
        columns=DATASET_COLUMNS,
    )

    source_rows: list[dict[str, Any]] = []
    for file_path in sorted(frame_files):
        group = frame[frame["file"].astype(str) == file_path]
        scenarios = group["scenario"].dropna().astype(str).unique()
        if len(scenarios) != 1:
            raise ValueError(
                f"File {file_path!r} must have one scenario; got {sorted(scenarios)}"
            )
        raw_path = resolve_source_path(source_root, file_path)
        if not raw_path.exists():
            raise FileNotFoundError(f"Raw source file not found: {raw_path}")
        source_rows.append(
            {
                "file_path": file_path,
                "dataset_id": DATASET_ID,
                "scenario": scenarios[0],
                "sha256": sha256_file(raw_path),
                "n_windows": int(len(group)),
                "split": splits[file_path],
                "split_seed": SPLIT_SEED,
                "imported_at": timestamp_now,
            }
        )
    source_files = pd.DataFrame(source_rows, columns=SOURCE_FILE_COLUMNS)

    start_times = pd.to_datetime(frame["start_time"], errors="coerce")
    end_times = pd.to_datetime(frame["end_time"], errors="coerce")
    if start_times.isna().any() or end_times.isna().any():
        raise ValueError("start_time/end_time cannot be parsed")

    fragments = pd.DataFrame(
        {
            "fragment_id": frame["fragment_id"].astype(str),
            "dataset_id": DATASET_ID,
            "file_path": frame["file"].astype(str),
            "chunk_index": pd.to_numeric(frame["chunk"]).astype(int),
            "start_time": start_times,
            "end_time": end_times,
            "sampling_rate_hz": np.int16(SAMPLING_RATE_HZ),
            "num_timesteps": np.int16(NUM_TIMESTEPS),
            "application": frame["application"],
            "zone": frame["zone"],
            "mobility": frame["mobility"],
            "congestion": frame["congestion"],
            "created_when": timestamp_now,
        },
        columns=FRAGMENT_COLUMNS,
    )

    return NetworkFrames(
        datasets=datasets,
        source_files=source_files,
        fragments=fragments,
    )


def issue_severity(issue: dict[str, Any]) -> str:
    details = issue.get("details") or {}
    return str(details.get("severity", "error"))


def critical_issues(issues: IssueCollector) -> list[dict[str, Any]]:
    return [issue for issue in issues.issues if issue_severity(issue) == "error"]


def assert_no_critical_issues(issues: IssueCollector) -> None:
    critical = critical_issues(issues)
    if critical:
        summary: dict[str, int] = {}
        for issue in critical:
            issue_type = str(issue.get("issue_type"))
            summary[issue_type] = summary.get(issue_type, 0) + 1
        raise ValueError(f"Critical network data-quality issues: {summary}")


def split_summary(frame: pd.DataFrame, splits: dict[str, str]) -> dict[str, dict[str, Any]]:
    assigned = frame["file"].astype(str).map(splits)
    summary: dict[str, dict[str, Any]] = {}
    for split in SPLIT_NAMES:
        part = frame.loc[assigned == split]
        positives = int(part[TARGET_COLUMN].astype(bool).sum())
        rows = int(len(part))
        summary[split] = {
            "rows": rows,
            "files": int(part["file"].nunique()),
            "positive_rate": float(positives / rows) if rows else 0.0,
            "positives": positives,
        }
    return summary


def run_checks(
    frame: pd.DataFrame,
    splits: dict[str, str],
    frames: NetworkFrames | None = None,
) -> IssueCollector:
    """Collect cross-table data-quality findings.

    Structural contract violations raise in ``read_parquet``; this function
    turns cross-frame inconsistencies into issues with a severity in
    ``details``. Warnings are informational; errors block a database load.
    """

    issues = IssueCollector()

    def add(
        issue_type: str,
        severity: str,
        *,
        field_name: str | None = None,
        source_value: Any = None,
        other_value: Any = None,
        **details: Any,
    ) -> None:
        issues.add(
            issue_type,
            field_name=field_name,
            source_value=source_value,
            other_value=other_value,
            severity=severity,
            **details,
        )

    try:
        validate_frame_contract(frame)
    except ValueError as exc:
        add(
            "contract_error",
            "error",
            field_name="parquet",
            message=str(exc),
        )
        return issues

    file_values = frame["file"].astype(str)
    fragment_files = set(file_values)
    assigned = file_values.map(splits)
    if assigned.isna().any():
        missing = sorted(fragment_files - set(splits))
        add(
            "missing_split_assignment",
            "error",
            field_name="file",
            source_value=", ".join(missing[:10]),
            missing_count=len(missing),
        )
    extra_files = sorted(set(splits) - fragment_files)
    if extra_files:
        add(
            "unknown_split_file",
            "error",
            field_name="file",
            source_value=", ".join(extra_files[:10]),
            extra_count=len(extra_files),
        )

    if len(frame) != EXPECTED_FRAGMENTS:
        add(
            "unexpected_fragment_count",
            "warning",
            field_name="rows",
            source_value=len(frame),
            other_value=EXPECTED_FRAGMENTS,
        )
    if frame["file"].nunique() != EXPECTED_SOURCE_FILES:
        add(
            "unexpected_source_file_count",
            "warning",
            field_name="file",
            source_value=int(frame["file"].nunique()),
            other_value=EXPECTED_SOURCE_FILES,
        )
    anomaly_count = int(frame[TARGET_COLUMN].astype(bool).sum())
    if anomaly_count != EXPECTED_ANOMALIES:
        add(
            "unexpected_anomaly_count",
            "warning",
            field_name=TARGET_COLUMN,
            source_value=anomaly_count,
            other_value=EXPECTED_ANOMALIES,
        )

    for split in SPLIT_NAMES:
        part = frame.loc[assigned == split]
        if len(part) and not part[TARGET_COLUMN].astype(bool).any():
            add(
                "split_without_positives",
                "warning",
                field_name="split",
                source_value=split,
            )

    start = pd.to_datetime(frame["start_time"], errors="coerce")
    end = pd.to_datetime(frame["end_time"], errors="coerce")
    if start.isna().any() or end.isna().any() or (end < start).any():
        add(
            "invalid_time_window",
            "error",
            field_name="start_time",
            invalid_rows=int((start.isna() | end.isna() | (end < start)).sum()),
        )

    if frames is not None:
        table_frames = frames.tables()
        feature_set = set(FEATURE_COLUMNS)
        for table_name, table_frame in table_frames.items():
            leaked = sorted(feature_set & set(table_frame.columns))
            if leaked:
                add(
                    "metadata_contains_feature_columns",
                    "error",
                    field_name=table_name,
                    source_value=", ".join(leaked[:10]),
                )

        source_file_windows = frames.source_files.set_index("file_path")["n_windows"]
        counts = frame.groupby("file").size()
        for file_path, expected in counts.items():
            actual = source_file_windows.get(file_path)
            if actual is None:
                add(
                    "source_file_missing",
                    "error",
                    field_name="file_path",
                    source_value=file_path,
                )
            elif int(actual) != int(expected):
                add(
                    "source_file_count_mismatch",
                    "error",
                    field_name="n_windows",
                    source_value=file_path,
                    other_value=int(actual),
                    expected=int(expected),
                )
        unknown_source_files = sorted(
            set(frames.source_files["file_path"].astype(str)) - fragment_files
        )
        for file_path in unknown_source_files:
            add(
                "source_file_without_fragments",
                "error",
                field_name="file_path",
                source_value=file_path,
            )

        if len(frames.fragments) != len(frame):
            add(
                "fragment_count_mismatch",
                "error",
                field_name="fragments",
                source_value=int(len(frames.fragments)),
                other_value=int(len(frame)),
            )
        if not frames.fragments["fragment_id"].is_unique:
            add(
                "duplicate_fragment_id",
                "error",
                field_name="fragments.fragment_id",
            )
        if len(frames.datasets) != 1:
            add(
                "dataset_count_mismatch",
                "error",
                field_name="datasets",
                source_value=int(len(frames.datasets)),
                other_value=1,
            )

    return issues
