"""Write file-grouped TelecomTS splits and optionally verify DB assignments.

The split keeps all windows of one source file in exactly one split because
windows overlap. Anomalous and normal files are shuffled separately so every
split has both classes.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from etl.shared.db import get_engine, resolve_database_url
from .config import DEFAULT_INPUT, DEFAULT_SPLITS_DIR, SPLIT_NAMES, SPLIT_SEED, TARGET_COLUMN

SPLIT_SIZES_WITH_ANOMALIES = (8, 2, 2)
SPLIT_SIZES_WITHOUT_ANOMALIES = (15, 3, 3)


def assign_splits(frame: pd.DataFrame, seed: int = SPLIT_SEED) -> dict[str, str]:
    """Return a deterministic ``file -> split`` mapping for the dataset."""

    missing = ["file", TARGET_COLUMN]
    missing = [column for column in missing if column not in frame.columns]
    if missing:
        raise ValueError(f"Dataset is missing columns for split: {missing}")
    if frame.empty:
        raise ValueError("Cannot split an empty dataset")

    files = frame.groupby("file").agg(
        rows=("file", "size"),
        positives=(TARGET_COLUMN, "sum"),
    )
    rng = np.random.default_rng(seed)
    assignment: dict[str, str] = {}

    # Same RNG order and sizes as the original split script so existing
    # splits stay reproducible.
    for is_anomaly, group in files.groupby(files["positives"] > 0):
        sizes = SPLIT_SIZES_WITH_ANOMALIES if is_anomaly else SPLIT_SIZES_WITHOUT_ANOMALIES
        names = group.index.to_numpy().copy()
        if len(names) != sum(sizes):
            raise ValueError(
                "Unexpected number of "
                f"{'anomalous' if is_anomaly else 'normal'} files: "
                f"expected {sum(sizes)}, got {len(names)}"
            )
        rng.shuffle(names)
        labels = (
            ["train"] * sizes[0]
            + ["validation"] * sizes[1]
            + ["test"] * sizes[2]
        )
        assignment.update(dict(zip(names, labels)))

    if set(assignment.values()) - set(SPLIT_NAMES):
        raise ValueError(f"Invalid splits produced: {sorted(set(assignment.values()))}")

    file_sets = {
        split: {name for name, value in assignment.items() if value == split}
        for split in SPLIT_NAMES
    }
    for index, left in enumerate(SPLIT_NAMES):
        for right in SPLIT_NAMES[index + 1:]:
            if file_sets[left] & file_sets[right]:
                raise ValueError(f"Files appear in both {left} and {right}")
    return dict(sorted(assignment.items()))


def write_splits(
    frame: pd.DataFrame,
    output_dir: Path = DEFAULT_SPLITS_DIR,
    seed: int = SPLIT_SEED,
) -> dict[str, dict[str, int]]:
    assignment = assign_splits(frame, seed=seed)
    assigned = frame["file"].astype(str).map(assignment)
    if assigned.isna().any():
        raise ValueError("Some rows have no split assignment")

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    summary: dict[str, dict[str, int]] = {}
    for split in SPLIT_NAMES:
        part = frame.loc[assigned == split].drop(columns=["_split"], errors="ignore")
        part.to_parquet(directory / f"{split}.parquet", index=False)
        positives = int(part[TARGET_COLUMN].astype(bool).sum())
        summary[split] = {
            "rows": int(len(part)),
            "files": int(part["file"].nunique()),
            "positives": positives,
        }
        logging.info(
            "%s: %d rows, %d files, %d anomalies (%.2f%%)",
            split,
            len(part),
            summary[split]["files"],
            positives,
            (positives / len(part) * 100.0) if len(part) else 0.0,
        )
    return summary


def verify_database_splits(assignment: dict[str, str], database_url: str | None = None) -> None:
    """Compare generated split assignments with ``network.source_files.split``."""

    from sqlalchemy import text

    engine = get_engine(resolve_database_url(database_url))
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text("SELECT file_path, split FROM network.source_files")
            ).mappings().all()
    finally:
        engine.dispose()
    if not rows:
        raise ValueError("network.source_files is empty; run python -m etl.network.run first")
    database_assignment = {row["file_path"]: row["split"] for row in rows}
    missing = sorted(set(assignment) - set(database_assignment))
    extra = sorted(set(database_assignment) - set(assignment))
    mismatched = sorted(
        file_path
        for file_path in set(assignment) & set(database_assignment)
        if assignment[file_path] != database_assignment[file_path]
    )
    if missing or extra or mismatched:
        raise ValueError(
            "Database split assignments differ from parquet splits: "
            f"missing={missing[:5]}, extra={extra[:5]}, mismatched={mismatched[:5]}"
        )
    logging.info("database splits match parquet assignments (%d files)", len(rows))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create TelecomTS file-grouped splits")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_SPLITS_DIR)
    parser.add_argument("--seed", type=int, default=SPLIT_SEED)
    parser.add_argument("--verify-db", action="store_true")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")
    frame = pd.read_parquet(args.input)
    assignment = assign_splits(frame, seed=args.seed)
    write_splits(frame, args.output_dir, seed=args.seed)
    if args.verify_db:
        verify_database_splits(assignment, args.database_url)


if __name__ == "__main__":
    main()
