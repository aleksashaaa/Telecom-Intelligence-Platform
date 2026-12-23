"""Create the stratified 70/15/15 train/validation/test split.

Input is ``analytics.customer_churn_features`` by default. A local
Parquet/CSV file can be supplied with ``--input``

Output is Parquet so dtypes (including nullable booleans and the exact
categorical strings) survive the round trip.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from etl.customers.config import MODEL_FEATURE_COLUMNS
from etl.shared.db import get_engine, resolve_database_url
from ml.customers.config import (
    FEATURE_SCHEMA_VERSION,
    ID_COLUMN,
    SPLITS_DIR,
    TARGET_COLUMN,
)

# Keep every candidate feature in the split so train-only EDA remains
# reproducible. ml.train selects the final model inputs (FEATURE_COLUMNS_AFTER_EDA).
KEEP_COLUMNS = [
    ID_COLUMN,
    *MODEL_FEATURE_COLUMNS,
    TARGET_COLUMN,
    "feature_schema_version",
    "feature_hash",
]


def load_features(input_path: Path | None, database_url: str | None) -> pd.DataFrame:
    if input_path is not None:
        if input_path.suffix.lower() == ".parquet":
            frame = pd.read_parquet(input_path)
        else:
            frame = pd.read_csv(input_path)
    else:
        engine = get_engine(resolve_database_url(database_url))
        try:
            with engine.connect() as conn:
                frame = pd.read_sql(
                    "SELECT * FROM analytics.customer_churn_features", conn
                )
        finally:
            engine.dispose()

    missing = [column for column in KEEP_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"Feature table is missing columns: {missing}")

    frame = frame[KEEP_COLUMNS].copy()
    # Customers without an observed outcome have target_churn IS NULL. They are
    # kept in the feature table for batch prediction but cannot be used for
    # supervised train/validation/test, so they are excluded from the split.
    target = pd.to_numeric(frame[TARGET_COLUMN], errors="coerce")
    unlabeled = int(target.isna().sum())
    if unlabeled:
        logging.info("excluded %d unlabeled rows (target_churn IS NULL)", unlabeled)
    frame = frame[target.notna()].copy()
    if frame.empty:
        raise ValueError(
            "No labeled rows: target_churn is NULL for every customer in "
            "analytics.customer_churn_features"
        )
    frame[TARGET_COLUMN] = frame[TARGET_COLUMN].astype(int)
    if not frame[TARGET_COLUMN].isin([0, 1]).all():
        raise ValueError("target_churn must contain only 0 or 1")
    frame["feature_schema_version"] = frame["feature_schema_version"].fillna(
        FEATURE_SCHEMA_VERSION
    )
    return frame.reset_index(drop=True)


def split(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    train, remainder = train_test_split(
        frame,
        test_size=0.30,
        stratify=frame[TARGET_COLUMN],
        random_state=42,
    )
    validation, test = train_test_split(
        remainder,
        test_size=0.50,
        stratify=remainder[TARGET_COLUMN],
        random_state=42,
    )
    return (
        train.reset_index(drop=True),
        validation.reset_index(drop=True),
        test.reset_index(drop=True),
    )


def describe(name: str, frame: pd.DataFrame) -> None:
    counts = frame[TARGET_COLUMN].value_counts().sort_index().to_dict()
    share = frame[TARGET_COLUMN].mean()
    logging.info(
        "%s: rows=%d, target=%s, churn_share=%.4f",
        name, len(frame), {int(k): int(v) for k, v in counts.items()}, share,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Split churn features 70/15/15")
    parser.add_argument("--input", type=Path, default=None,
                        help="Optional Parquet/CSV instead of the database table")
    parser.add_argument("--output-dir", type=Path, default=SPLITS_DIR)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    logging.basicConfig(level=args.log_level, format="%(levelname)s %(message)s")

    frame = load_features(args.input, args.database_url)
    logging.info("loaded rows=%d columns=%d", len(frame), len(frame.columns))

    train, validation, test = split(frame)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, part in [("train", train), ("validation", validation), ("test", test)]:
        path = args.output_dir / f"{name}.parquet"
        part.to_parquet(path, index=False)
        describe(name, part)
        logging.info("wrote %s", path)


if __name__ == "__main__":
    main()
