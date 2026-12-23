"""End-to-end customer ETL and incremental change processor.

Examples
--------
Dry run (no database), write CSV previews:
    python -m etl.customers.run --dry-run

Initialise schema and seed, then load everything:
    python -m etl.customers.run --create-db --init-db --full

Process changes registered in core.data_change_log:
    python -m etl.customers.run --incremental

Simulate an application edit and process it:
    python -m etl.customers.run --simulate-change
    python -m etl.customers.run --incremental
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import uuid
from pathlib import Path

from .analytics import build_analytics, check_analytics, rebuild_analytics
from .config import DEFAULT_DATA_DIR, DEFAULT_OUTPUT_DIR, RAW_FILES
from etl.shared.db import (
    create_database_if_missing,
    get_engine,
    init_schema,
    resolve_database_url,
)
from etl.shared.issues import IssueCollector
from .load import (
    create_batch,
    fetch_pending_changes,
    finish_batch,
    load_core,
    load_issues,
    mark_changes,
    record_initial_changes,
    simulate_customer_change,
)
from .pipeline import build_core_frames, read_raw_files, run_checks


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Normalise IBM Telco customer data")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--database-url", help="SQLAlchemy PostgreSQL URL")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build and write CSV previews without touching PostgreSQL",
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
        help="Full load from the three XLSX files",
    )
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Process Pending/Failed rows from core.data_change_log",
    )
    parser.add_argument(
        "--simulate-change",
        nargs="?",
        const="",
        default=None,
        metavar="CUSTOMER_ID",
        help="Simulate a customer update and write a Pending outbox event",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=500,
        help="Maximum number of change-log rows processed per incremental run",
    )
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_file_metadata(raw: dict, data_dir: Path) -> dict:
    return {
        RAW_FILES[key]: {
            "rows": int(len(frame)),
            "sha256": sha256_file(data_dir / RAW_FILES[key]),
        }
        for key, frame in raw.items()
    }


def build_everything(data_dir: Path):
    raw = read_raw_files(data_dir)
    issues = IssueCollector()
    core = build_core_frames(raw, issues)
    run_checks(raw, core, issues)

    analytics = build_analytics(
        customers=core.customers,
        locations=core.locations,
        contract_types=core.contract_types,
        payment_methods=core.payment_methods,
        billing=core.customer_billing,
        status=core.status,
        service_instances=core.service_instances,
    )
    check_analytics(analytics, issues)
    return raw, core, analytics, issues


def write_dry_run(output_dir: Path, raw, core, analytics, issues: IssueCollector) -> None:
    core_dir = output_dir / "core"
    core_dir.mkdir(parents=True, exist_ok=True)

    for name, frame in core.tables().items():
        frame.to_csv(
            core_dir / f"{name.split('.')[-1]}.csv",
            index=False,
            encoding="utf-8-sig",
        )

    analytics.customer_analytics.to_csv(
        output_dir / "customer_analytics.csv", index=False, encoding="utf-8-sig"
    )
    analytics.customer_churn_features.to_csv(
        output_dir / "customer_churn_features.csv", index=False, encoding="utf-8-sig"
    )
    issues.frame().to_csv(
        output_dir / "etl_issues.csv", index=False, encoding="utf-8-sig"
    )

    # target_churn is NULL for customers whose outcome is not observed yet.
    target_churn = analytics.customer_churn_features["target_churn"]
    target_balance = {
        str(int(key)): int(value)
        for key, value in target_churn.dropna().value_counts().items()
    }
    unknown_targets = int(target_churn.isna().sum())
    if unknown_targets:
        target_balance["unknown"] = unknown_targets

    summary = {
        "raw_shapes": {key: list(frame.shape) for key, frame in raw.items()},
        "core_shapes": {name: list(frame.shape) for name, frame in core.tables().items()},
        "analytics_rows": len(analytics.customer_analytics),
        "feature_rows": len(analytics.customer_churn_features),
        "target_balance": target_balance,
        "issue_counts": issues.summary(),
    }
    (output_dir / "etl_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    logging.info("dry-run outputs written to %s", output_dir)


def run_full(engine, args: argparse.Namespace) -> None:
    raw, core, analytics, issues = build_everything(args.data_dir)
    logging.info("raw shapes: %s", {k: v.shape for k, v in raw.items()})
    logging.info("core shapes: %s", {k: v.shape for k, v in core.tables().items()})
    logging.info("issue summary: %s", issues.summary())

    batch_id = str(uuid.uuid4())
    source_files = source_file_metadata(raw, args.data_dir)

    # Commit the batch row first so a failure can still be recorded.
    with engine.begin() as conn:
        create_batch(conn, batch_id, source_files, mode="full")

    try:
        with engine.begin() as conn:
            core_counts = load_core(conn, core)
            issue_count = load_issues(conn, batch_id, issues)
            analytics_counts = rebuild_analytics(conn, None)
            change_count = record_initial_changes(
                conn, core.customers["customer_id"].tolist(), batch_id
            )
            finish_batch(
                conn,
                batch_id,
                "success",
                {
                    "raw": {key: int(len(frame)) for key, frame in raw.items()},
                    "core": core_counts,
                    "analytics": analytics_counts,
                    "issues": issue_count,
                    "change_log": change_count,
                },
                notes=None,
            )
        logging.info("batch_id=%s", batch_id)
        logging.info("core rows: %s", core_counts)
        logging.info("analytics rows: %s", analytics_counts)
        logging.info("issue rows: %s", issue_count)
        logging.info("change-log rows: %s", change_count)
    except Exception as exc:
        logging.exception("full load failed")
        try:
            with engine.begin() as conn:
                finish_batch(conn, batch_id, "failed", {}, notes=str(exc)[:1000])
        except Exception:
            logging.exception("could not mark batch as failed")
        raise


def run_incremental(engine, args: argparse.Namespace) -> None:
    batch_id = str(uuid.uuid4())
    with engine.begin() as conn:
        create_batch(conn, batch_id, {}, mode="incremental")

    pending: list[dict] = []
    with engine.begin() as conn:
        pending = fetch_pending_changes(conn, args.limit)
        if pending:
            mark_changes(
                conn,
                [row["change_id"] for row in pending],
                "Processing",
                batch_id,
            )

    if not pending:
        logging.info("no pending changes")
        with engine.begin() as conn:
            finish_batch(
                conn, batch_id, "success", {"changes": 0},
                notes="no pending changes",
            )
        return

    changes_by_customer: dict[str, list[int]] = {}
    for row in pending:
        changes_by_customer.setdefault(row["customer_id"], []).append(row["change_id"])

    processed = 0
    failed = 0
    for customer_id, change_ids in changes_by_customer.items():
        try:
            with engine.begin() as conn:
                rebuild_analytics(conn, [customer_id])
                mark_changes(conn, change_ids, "Processed", batch_id)
            processed += len(change_ids)
            logging.info("processed %s (%d change rows)", customer_id, len(change_ids))
        except Exception as exc:  # noqa: BLE001 - recorded per customer
            failed += len(change_ids)
            logging.exception("failed to process %s", customer_id)
            try:
                with engine.begin() as conn:
                    mark_changes(
                        conn, change_ids, "Failed", batch_id,
                        notes=str(exc)[:500],
                    )
            except Exception:
                logging.exception("could not mark change as failed")

    status = "success" if failed == 0 else ("failed" if processed == 0 else "partial")
    with engine.begin() as conn:
        finish_batch(
            conn,
            batch_id,
            status,
            {
                "changes": len(pending),
                "processed": processed,
                "failed": failed,
                "customers": len(changes_by_customer),
            },
            notes=None,
        )
    logging.info(
        "incremental batch_id=%s status=%s processed=%d failed=%d",
        batch_id, status, processed, failed,
    )


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")

    if args.dry_run:
        raw, core, analytics, issues = build_everything(args.data_dir)
        write_dry_run(args.output_dir, raw, core, analytics, issues)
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

        if args.simulate_change is not None:
            with engine.begin() as conn:
                customer_id = simulate_customer_change(
                    conn, args.simulate_change or None
                )
            logging.info("simulated update for %s", customer_id)

        if args.incremental:
            run_incremental(engine, args)
        elif args.full:
            run_full(engine, args)
        elif not args.init_db and args.simulate_change is None:
            # No explicit action: behave like a full load.
            run_full(engine, args)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
