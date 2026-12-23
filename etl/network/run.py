"""Network metadata ETL for TelecomTS.

The canonical feature table ``data/network/telecomts_chunks.parquet`` and the
file-grouped splits in ``data/network/splits/`` stay in parquet. PostgreSQL
stores only dataset/source-file/window metadata and the prediction layer.

Examples
--------
Dry run (no database), write CSV previews and ``etl_summary.json``:
    python -m etl.network.run --dry-run

Initialise schema and seed, then load metadata:
    python -m etl.network.run --create-db --init-db --full
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from etl.shared.db import (
    create_database_if_missing,
    get_engine,
    init_schema,
    resolve_database_url,
)
from etl.shared.issues import IssueCollector
from .config import (
    DEFAULT_INPUT,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_SPLITS_DIR,
    FEATURE_COLUMNS,
    FEATURE_SCHEMA_VERSION,
    NON_FEATURE_COLUMNS,
    RAW_SOURCE_ROOT,
    TARGET_COLUMN,
)
from .load import load_metadata
from .pipeline import (
    NetworkFrames,
    assert_no_critical_issues,
    build_network_frames,
    issue_severity,
    read_parquet,
    read_split_assignments,
    run_checks,
    split_summary,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load TelecomTS network metadata")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--splits-dir", type=Path, default=DEFAULT_SPLITS_DIR)
    parser.add_argument("--source-root", type=Path, default=RAW_SOURCE_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--database-url", help="SQLAlchemy PostgreSQL URL")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate parquet/splits and write CSV previews without touching PostgreSQL",
    )
    parser.add_argument(
        "--init-db",
        action="store_true",
        help="Execute sql/01_schema.sql and sql/02_seed.sql",
    )
    parser.add_argument(
        "--create-db",
        action="store_true",
        help="Create the target database if it does not exist (used with --init-db)",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Upsert network metadata (default action when no other action is given)",
    )
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args()


def build_everything(
    input_path: Path,
    splits_dir: Path,
    source_root: Path,
) -> tuple[Any, dict[str, str], NetworkFrames, IssueCollector]:
    frame = read_parquet(input_path)
    splits = read_split_assignments(splits_dir, frame)
    frames = build_network_frames(frame, splits, source_root=source_root)
    issues = run_checks(frame, splits, frames)
    return frame, splits, frames, issues


def write_dry_run(
    output_dir: Path,
    input_path: Path,
    frame: Any,
    splits: dict[str, str],
    frames: NetworkFrames,
    issues: IssueCollector,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    for name, table_frame in frames.tables().items():
        table_name = name.split(".")[-1]
        preview = table_frame
        if "metadata" in preview.columns:
            preview = preview.copy()
            preview["metadata"] = preview["metadata"].map(
                lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True)
            )
        preview.to_csv(
            output_dir / f"{table_name}.csv",
            index=False,
            encoding="utf-8-sig",
        )

    issues.frame().to_csv(
        output_dir / "etl_issues.csv",
        index=False,
        encoding="utf-8-sig",
    )

    target = frame[TARGET_COLUMN].astype(bool)
    summary = {
        "input": str(input_path),
        "parquet_shape": list(frame.shape),
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "non_feature_columns": len(NON_FEATURE_COLUMNS),
        "feature_columns": len(FEATURE_COLUMNS),
        "anomaly_count": int(target.sum()),
        "anomaly_rate": float(target.mean()) if len(target) else 0.0,
        "table_rows": {
            name: int(len(table_frame))
            for name, table_frame in frames.tables().items()
        },
        "split_summary": split_summary(frame, splits),
        "issue_counts": issues.summary(),
        "issue_severity": {
            "error": sum(
                1 for issue in issues.issues if issue_severity(issue) == "error"
            ),
            "warning": sum(
                1 for issue in issues.issues if issue_severity(issue) == "warning"
            ),
        },
    }
    (output_dir / "etl_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    logging.info("dry-run outputs written to %s", output_dir)


def run_full(engine, args: argparse.Namespace) -> None:
    frame, splits, frames, issues = build_everything(
        args.input, args.splits_dir, args.source_root
    )
    assert_no_critical_issues(issues)

    logging.info("parquet shape: %s", frame.shape)
    logging.info(
        "table rows: %s",
        {name: len(table_frame) for name, table_frame in frames.tables().items()},
    )
    logging.info("split summary: %s", split_summary(frame, splits))
    logging.info("issue summary: %s", issues.summary())

    with engine.begin() as conn:
        counts = load_metadata(conn, frames)

    logging.info("loaded network metadata: %s", counts)


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")

    if args.dry_run:
        frame, splits, frames, issues = build_everything(
            args.input, args.splits_dir, args.source_root
        )
        write_dry_run(args.output_dir, args.input, frame, splits, frames, issues)
        assert_no_critical_issues(issues)
        return

    database_url = resolve_database_url(args.database_url)
    if args.init_db and args.create_db:
        create_database_if_missing(database_url)
    elif args.create_db:
        logging.warning("--create-db is only used with --init-db; ignored")

    engine = get_engine(database_url)
    try:
        if args.init_db:
            executed = init_schema(engine)
            logging.info("schema files executed: %s", [path.name for path in executed])

        if args.full or not args.init_db:
            run_full(engine, args)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
